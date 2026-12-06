// @ts-check
"use strict";

const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const test = require("node:test");

const sealing = require("../src/runtime/backup-crypto.cjs");

const fixture = (/** @type {string} */ name) => path.join(__dirname, "fixtures", name);
const sample = JSON.parse(fs.readFileSync(fixture("sealed-by-python.json"), "utf8"));
const KEY = Buffer.from(Array.from({ length: 32 }, (_, i) => i));

function tmp() {
  return fs.mkdtempSync(path.join(os.tmpdir(), "sealing-"));
}

test("a file sealed by the Python API opens here, and the recovery key text is the same", () => {
  assert.equal(sealing.recoveryKey(KEY), sample.key);
  assert.ok(sealing.keyFromRecovery(sample.key).equals(KEY));
  const dir = tmp();
  const out = path.join(dir, "plain");
  sealing.openFile(fixture("sealed-by-python.bin"), out, KEY);
  const plain = fs.readFileSync(out);
  assert.equal(plain.length, sample.plain_length);
  assert.match(plain.toString(), /^SmartBiz backup line 0000\n/);
  assert.equal(sealing.isSealed(fixture("sealed-by-python.bin")), true);
});

test("a file sealed here round-trips, whatever its size, and is not readable without the key", () => {
  const dir = tmp();
  for (const size of [0, 1, 63, 64, 65, 128, 1000]) {
    const data = crypto.randomBytes(size);
    const plain = path.join(dir, `p${size}`);
    const sealed = path.join(dir, `s${size}`);
    const back = path.join(dir, `b${size}`);
    fs.writeFileSync(plain, data);
    sealing.sealFile(plain, sealed, KEY, 64);
    assert.equal(sealing.isSealed(sealed), true);
    sealing.openFile(sealed, back, KEY);
    assert.ok(fs.readFileSync(back).equals(data), `size ${size}`);
  }
  const data = crypto.randomBytes(500);
  fs.writeFileSync(path.join(dir, "x"), data);
  sealing.sealFile(path.join(dir, "x"), path.join(dir, "x.s"), KEY, 64);
  assert.throws(
    () => sealing.openFile(path.join(dir, "x.s"), path.join(dir, "x.o"), sealing.newKey()),
    /wrong key/,
  );
});

test("damage is caught: a changed byte, a cut file, a plain file", () => {
  const dir = tmp();
  fs.writeFileSync(path.join(dir, "p"), crypto.randomBytes(300));
  sealing.sealFile(path.join(dir, "p"), path.join(dir, "s"), KEY, 64);
  const sealed = fs.readFileSync(path.join(dir, "s"));
  const flipped = Buffer.from(sealed);
  flipped[Math.floor(sealed.length / 2)] ^= 1;
  fs.writeFileSync(path.join(dir, "flipped"), flipped);
  assert.throws(
    () => sealing.openFile(path.join(dir, "flipped"), path.join(dir, "o"), KEY),
    sealing.SealError,
  );
  fs.writeFileSync(path.join(dir, "cut"), sealed.subarray(0, sealed.length - 10));
  assert.throws(() => sealing.openFile(path.join(dir, "cut"), path.join(dir, "o"), KEY), sealing.SealError);
  fs.writeFileSync(path.join(dir, "plain.dump"), "PGDMP and so on");
  assert.equal(sealing.isSealed(path.join(dir, "plain.dump")), false);
  assert.throws(
    () => sealing.openFile(path.join(dir, "plain.dump"), path.join(dir, "o"), KEY),
    /not an encrypted/,
  );
});

test("the recovery key can be typed back loosely, and a mistake is caught", () => {
  const key = sealing.newKey();
  const written = sealing.recoveryKey(key);
  assert.ok(sealing.keyFromRecovery(written.toLowerCase().replace(/-/g, " ")).equals(key));
  const wrong = written.slice(0, 5) + (written[5] === "A" ? "B" : "A") + written.slice(6);
  assert.throws(() => sealing.keyFromRecovery(wrong), /mistake/);
  assert.throws(() => sealing.keyFromRecovery("nonsense!"), sealing.SealError);
});
