// @ts-check
"use strict";

// Sealed backup files and the recovery key (docs/data-protection.md). The same format as apps/api/app/core/crypto.py:
// AES-256-GCM in 1 MiB chunks. Header: "SBBK1\n", an 8-byte random nonce prefix, the chunk size (u32, big endian).
// Each chunk: u32 length, then the ciphertext and its 16-byte tag. A chunk's nonce is the prefix plus its number; the
// header, the number and a "last chunk" flag are bound in, so a file cut short, reordered or edited fails to open.
const crypto = require("node:crypto");
const fs = require("node:fs");

const MAGIC = Buffer.from("SBBK1\n", "latin1");
const HEADER_BYTES = 18;
const CHUNK_BYTES = 1024 * 1024;
const TAG_BYTES = 16;
const KEY_BYTES = 32;
const B32 = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";

class SealError extends Error {}

function newKey() {
  return crypto.randomBytes(KEY_BYTES);
}

/** @param {Buffer} key */
const encodeKey = (key) => key.toString("base64url");

/** @param {string} text */
function decodeKey(text) {
  const key = Buffer.from(text, "base64url");
  if (key.length !== KEY_BYTES) throw new SealError("a key is 32 bytes");
  return key;
}

// --- the recovery key: the key and a 5-byte check, base32, in groups of 8 ---------------------------------------

/** @param {Buffer} key */
function check(key) {
  return crypto
    .createHash("sha256")
    .update(Buffer.concat([Buffer.from("smartbiz-recovery-check"), key]))
    .digest()
    .subarray(0, 5);
}

/** @param {Buffer} bytes */
function base32(bytes) {
  let bits = 0;
  let value = 0;
  let out = "";
  for (const byte of bytes) {
    value = (value << 8) | byte;
    bits += 8;
    while (bits >= 5) {
      out += B32[(value >>> (bits - 5)) & 31];
      bits -= 5;
    }
  }
  if (bits > 0) out += B32[(value << (5 - bits)) & 31];
  return out;
}

/** @param {string} text */
function unbase32(text) {
  let bits = 0;
  let value = 0;
  /** @type {number[]} */
  const out = [];
  for (const ch of text) {
    const index = B32.indexOf(ch);
    if (index < 0) throw new SealError("That is not a recovery key.");
    value = (value << 5) | index;
    bits += 5;
    if (bits >= 8) {
      out.push((value >>> (bits - 8)) & 255);
      bits -= 8;
    }
  }
  return Buffer.from(out);
}

/** @param {Buffer} key */
function recoveryKey(key) {
  const text = base32(Buffer.concat([key, check(key)]));
  return (text.match(/.{1,8}/g) ?? []).join("-");
}

/** @param {string} text */
function keyFromRecovery(text) {
  const cleaned = text
    .toUpperCase()
    .replace(/[^A-Z0-9]/g, "")
    .replace(/0/g, "O")
    .replace(/1/g, "I");
  const raw = unbase32(cleaned);
  const key = raw.subarray(0, KEY_BYTES);
  if (key.length !== KEY_BYTES || !check(key).equals(raw.subarray(KEY_BYTES, KEY_BYTES + 5))) {
    throw new SealError("That recovery key has a mistake in it: check it against the printed copy.");
  }
  return Buffer.from(key);
}

// --- files ----------------------------------------------------------------------------------------------------------

/** @param {Buffer} prefix @param {number} index */
function nonce(prefix, index) {
  const n = Buffer.alloc(12);
  prefix.copy(n);
  n.writeUInt32BE(index, 8);
  return n;
}

/** @param {Buffer} header @param {number} index @param {boolean} final */
function aad(header, index, final) {
  const tail = Buffer.alloc(5);
  tail.writeUInt32BE(index, 0);
  tail.writeUInt8(final ? 1 : 0, 4);
  return Buffer.concat([header, tail]);
}

/** @param {number} fd @param {number} size @param {number} position */
function readAt(fd, size, position) {
  const buffer = Buffer.alloc(size);
  let got = 0;
  while (got < size) {
    const n = fs.readSync(fd, buffer, got, size - got, position + got);
    if (n === 0) break;
    got += n;
  }
  return buffer.subarray(0, got);
}

/** @param {string} file */
function isSealed(file) {
  try {
    const fd = fs.openSync(file, "r");
    try {
      return readAt(fd, MAGIC.length, 0).equals(MAGIC);
    } finally {
      fs.closeSync(fd);
    }
  } catch {
    return false;
  }
}

/** @param {string} source @param {string} target @param {Buffer} key @param {number} [chunkBytes] */
function sealFile(source, target, key, chunkBytes = CHUNK_BYTES) {
  const prefix = crypto.randomBytes(8);
  const header = Buffer.alloc(HEADER_BYTES);
  MAGIC.copy(header);
  prefix.copy(header, 6);
  header.writeUInt32BE(chunkBytes, 14);
  const input = fs.openSync(source, "r");
  const output = fs.openSync(target, "w");
  try {
    fs.writeSync(output, header);
    let position = 0;
    let chunk = readAt(input, chunkBytes, position);
    position += chunk.length;
    for (let index = 0; ; index++) {
      const following = chunk.length === chunkBytes ? readAt(input, chunkBytes, position) : Buffer.alloc(0);
      position += following.length;
      const final = following.length === 0;
      const cipher = crypto.createCipheriv("aes-256-gcm", key, nonce(prefix, index));
      cipher.setAAD(aad(header, index, final));
      const sealed = Buffer.concat([cipher.update(chunk), cipher.final(), cipher.getAuthTag()]);
      const size = Buffer.alloc(4);
      size.writeUInt32BE(sealed.length);
      fs.writeSync(output, Buffer.concat([size, sealed]));
      if (final) return;
      chunk = following;
    }
  } finally {
    fs.closeSync(input);
    fs.closeSync(output);
  }
}

/** @param {string} source @param {string} target @param {Buffer} key */
function openFile(source, target, key) {
  const input = fs.openSync(source, "r");
  const output = fs.openSync(target, "w");
  try {
    const header = readAt(input, HEADER_BYTES, 0);
    if (header.length !== HEADER_BYTES || !header.subarray(0, 6).equals(MAGIC)) {
      throw new SealError("This is not an encrypted backup.");
    }
    const chunkBytes = header.readUInt32BE(14);
    if (chunkBytes === 0 || chunkBytes > 64 * CHUNK_BYTES)
      throw new SealError("This is not an encrypted backup.");
    const prefix = header.subarray(6, 14);
    const total = fs.fstatSync(input).size;
    let position = HEADER_BYTES;
    for (let index = 0; ; index++) {
      const sizeRaw = readAt(input, 4, position);
      if (sizeRaw.length !== 4) throw new SealError("The backup is cut short.");
      const size = sizeRaw.readUInt32BE(0);
      if (size < TAG_BYTES || size > chunkBytes + TAG_BYTES) throw new SealError("The backup is damaged.");
      const sealed = readAt(input, size, position + 4);
      if (sealed.length !== size) throw new SealError("The backup is cut short.");
      position += 4 + size;
      const final = position >= total;
      const decipher = crypto.createDecipheriv("aes-256-gcm", key, nonce(prefix, index));
      decipher.setAAD(aad(header, index, final));
      decipher.setAuthTag(sealed.subarray(size - TAG_BYTES));
      let plain;
      try {
        plain = Buffer.concat([decipher.update(sealed.subarray(0, size - TAG_BYTES)), decipher.final()]);
      } catch {
        throw new SealError("The backup cannot be read: wrong key, or it is damaged.");
      }
      fs.writeSync(output, plain);
      if (final) return;
    }
  } finally {
    fs.closeSync(input);
    fs.closeSync(output);
  }
}

// --- escrow: the data key wrapped for the platform administrator (RSA-OAEP, SHA-256), as apps/api crypto.py --------

/** SHA-256 of the public key's DER form: names which key a wrapped value belongs to. @param {string} publicPem */
function escrowFingerprint(publicPem) {
  const der = crypto.createPublicKey(publicPem).export({ type: "spki", format: "der" });
  return crypto.createHash("sha256").update(der).digest("hex");
}

/** @param {Buffer} key @param {string} publicPem */
function wrapForEscrow(key, publicPem) {
  const wrapped = crypto.publicEncrypt(
    { key: publicPem, padding: crypto.constants.RSA_PKCS1_OAEP_PADDING, oaepHash: "sha256" },
    key,
  );
  return wrapped.toString("base64");
}

module.exports = {
  escrowFingerprint,
  wrapForEscrow,
  SealError,
  newKey,
  encodeKey,
  decodeKey,
  recoveryKey,
  keyFromRecovery,
  isSealed,
  sealFile,
  openFile,
};
