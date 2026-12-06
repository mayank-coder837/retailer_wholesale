// @ts-check
"use strict";

// The manager's data-protection steps with a fake runner and host: no PostgreSQL, no Windows services.
const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const fs = require("node:fs");
const http = require("node:http");
const os = require("node:os");
const path = require("node:path");
const test = require("node:test");

const { writeConfig, defaults } = require("../src/runtime/config.cjs");
const { layout } = require("../src/runtime/layout.cjs");
const sealing = require("../src/runtime/backup-crypto.cjs");
const manager = require("../src/runtime/manager.cjs");
const cli = require("../src/runtime/cli.cjs");

/** A tiny "API": answers the health check the manager waits for. */
async function healthyApi() {
  const server = http.createServer((_req, res) => res.end("{}"));
  await new Promise((resolve) => server.listen(0, "127.0.0.1", () => resolve(undefined)));
  return {
    port: /** @type {import("node:net").AddressInfo} */ (server.address()).port,
    close: () => server.close(),
  };
}

/** @param {Record<string, string>} secrets */
async function setup(secrets) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "protect-"));
  const l = layout(root);
  const api = await healthyApi();
  writeConfig(l.configFile, {
    ...defaults(),
    mode: "main",
    runtimeVersion: "1.0.0",
    apiPort: api.port,
    dbPort: 5999,
  });
  fs.mkdirSync(l.secrets, { recursive: true });
  fs.writeFileSync(l.secretsFile, "x"); // readSecrets only checks that the file exists
  fs.mkdirSync(l.backups, { recursive: true });
  /** @type {{ secrets: Record<string, string> }} */
  const state = {
    secrets: { jwt_secret: "j", db_password: "p", owner_password: "o", backup_password: "b", ...secrets },
  };
  /** @type {{ command: string, args: string[], env?: Record<string, string> }[]} */
  const calls = [];
  /** @type {string[]} */
  const events = [];
  /** @type {import("../src/runtime/runner.cjs").Runner} */
  const runner = async (command, args, options = {}) => {
    calls.push({ command, args, env: options.env });
    if (command === "powershell.exe") {
      if (options.input !== undefined) {
        state.secrets = JSON.parse(options.input);
        return { code: 0, stdout: "", stderr: "" };
      }
      return { code: 0, stdout: JSON.stringify(state.secrets), stderr: "" };
    }
    if (args.includes("app.scripts.protect_data")) return { code: 0, stdout: "7 rows changed\n", stderr: "" };
    if (command.endsWith("pg_restore.exe")) {
      const dump = args[args.length - 1];
      events.push(`restored:${fs.readFileSync(dump, "utf8")}`);
      return { code: 0, stdout: "", stderr: "" };
    }
    return { code: 0, stdout: "", stderr: "" };
  };
  /** @type {any} */
  const host = {
    kind: "dev",
    stopApi: async () => events.push("stop"),
    startApi: async () => events.push("start"),
    installApi: async () => {},
  };
  return { ctx: { runner, host, layout: l, healthTimeoutMs: 3000 }, l, state, calls, events, api };
}

test("turning protection on makes a key, seals the database and the old backups, and gives the recovery key", async () => {
  const t = await setup({});
  const plain = path.join(t.l.backups, "smartbiz-20261201-020000.dump");
  fs.writeFileSync(plain, "PGDMP plain backup");
  try {
    const done = await manager.protect(t.ctx);

    const key = sealing.decodeKey(/** @type {string} */ (t.state.secrets.data_key));
    assert.equal(done.recoveryKey, sealing.recoveryKey(key));
    assert.deepEqual([done.sealedRows, done.sealedBackups], [7, 1]);
    assert.equal(sealing.isSealed(plain), true);
    sealing.openFile(plain, plain + ".open", key);
    assert.equal(fs.readFileSync(plain + ".open", "utf8"), "PGDMP plain backup");

    const script = t.calls.find((c) => c.args.includes("app.scripts.protect_data"));
    assert.deepEqual(script?.args.slice(-1), ["seal"]);
    assert.equal(script?.env?.SMARTBIZ_DATA_KEY, t.state.secrets.data_key); // by environment, not command line
    assert.ok(!script?.args.join(" ").includes(String(t.state.secrets.data_key)));
    assert.deepEqual(t.events.slice(0, 2), ["stop", "start"]);

    const again = await manager.protect(t.ctx); // asking again shows the same key and changes nothing
    assert.equal(again.recoveryKey, done.recoveryKey);
    assert.equal(again.sealedBackups, 0);
  } finally {
    t.api.close();
  }
});

test("restoring a sealed backup needs the key; a recovery key on a new PC is kept so the data opens", async () => {
  const t = await setup({});
  const key = sealing.newKey();
  const plain = path.join(t.l.backups, "plain.tmp");
  const sealed = path.join(t.l.backups, "smartbiz-20261202-020000.dump");
  fs.writeFileSync(plain, "DATABASE CONTENTS");
  sealing.sealFile(plain, sealed, key);
  fs.rmSync(plain);
  try {
    await assert.rejects(manager.restore(t.ctx, sealed), /recovery key is needed/);
    assert.deepEqual(t.events.at(-1), "start"); // the API is started again after a failed restore
    await assert.rejects(
      manager.restore(t.ctx, sealed, { recoveryKey: sealing.recoveryKey(sealing.newKey()) }),
      /wrong key/,
    );

    await manager.restore(t.ctx, sealed, { recoveryKey: sealing.recoveryKey(key) });
    assert.ok(t.events.includes("restored:DATABASE CONTENTS"));
    assert.equal(t.state.secrets.data_key, sealing.encodeKey(key)); // kept for next time
    assert.deepEqual(
      fs.readdirSync(t.l.secrets).filter((f) => f.startsWith("restore-")),
      [],
    ); // no plain copy left

    t.events.length = 0;
    await manager.restore(t.ctx, sealed); // now this PC has the key itself
    assert.ok(t.events.includes("restored:DATABASE CONTENTS"));
  } finally {
    t.api.close();
  }
});

test("a plain backup restores as before, and the recovery-key file name is checked", async () => {
  const t = await setup({});
  const plain = path.join(t.l.backups, "smartbiz-20261203-020000.dump");
  fs.writeFileSync(plain, "OLD PLAIN");
  try {
    await manager.restore(t.ctx, plain);
    assert.ok(t.events.includes("restored:OLD PLAIN"));
  } finally {
    t.api.close();
  }
  const good = path.join(os.tmpdir(), "smartbiz-key-0b6f7e0e-2c1d-4e57-9a3b-8f1d2c3e4a5b.txt");
  assert.equal(cli.keyOutPath(good), good);
  assert.throws(() => cli.keyOutPath("C:\Windows\System32\drivers\etc\hosts"), /not a recovery key/);
  assert.throws(
    () => cli.keyOutPath("smartbiz-key-0b6f7e0e-2c1d-4e57-9a3b-8f1d2c3e4a5b.txt"),
    /not a recovery key/,
  );
});

test("with an escrow public key, the wrapped data key goes to the script, and only the private key opens it", async () => {
  const { publicKey, privateKey } = crypto.generateKeyPairSync("rsa", { modulusLength: 2048 });
  const pem = publicKey.export({ type: "spki", format: "pem" }).toString();
  const t = await setup({});
  try {
    await manager.protect({ ...t.ctx, escrowPublicKey: pem });
    const script = t.calls.find((c) => c.args.includes("app.scripts.protect_data"));
    const key = sealing.decodeKey(/** @type {string} */ (t.state.secrets.data_key));
    const wrapped = Buffer.from(String(script?.env?.SMARTBIZ_ESCROW_WRAPPED), "base64");
    const opened = crypto.privateDecrypt(
      { key: privateKey, padding: crypto.constants.RSA_PKCS1_OAEP_PADDING, oaepHash: "sha256" },
      wrapped,
    );
    assert.ok(opened.equals(key));
    assert.equal(script?.env?.SMARTBIZ_ESCROW_FINGERPRINT, sealing.escrowFingerprint(pem));
    assert.ok(!String(script?.env?.SMARTBIZ_ESCROW_WRAPPED).includes(sealing.encodeKey(key)));
  } finally {
    t.api.close();
  }
  const without = await setup({});
  try {
    await manager.protect({ ...without.ctx, escrowPublicKey: null }); // no key configured: protection still works
    const script = without.calls.find((c) => c.args.includes("app.scripts.protect_data"));
    assert.equal(script?.env?.SMARTBIZ_ESCROW_WRAPPED, undefined);
  } finally {
    without.api.close();
  }
});
