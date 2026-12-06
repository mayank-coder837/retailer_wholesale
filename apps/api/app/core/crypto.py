"""Encryption of stored data: sensitive fields and backup files (AES-256-GCM). See docs/data-protection.md.

Two uses, one key per business (the *data key*, 32 random bytes, kept in the machine's protected secrets
  file and printed once for the owner as the **recovery key**):

* **Fields** (``encrypt_text`` / ``decrypt_text``): a short value becomes ``enc1:`` + base64 of a fresh
  random nonce, the ciphertext and its tag. The business id is bound in as associated data, so a value
  copied from one business's row into another's cannot be read there. Anything not starting with
  ``enc1:`` is plain text from before protection was turned on, and reads back as it is: a column can
  hold both while it is converted.
* **Backups** (``encrypt_stream`` / ``decrypt_stream``): a big file in 1 MiB chunks, each sealed on its
  own with a nonce made of a random file prefix and the chunk number, and with the chunk number and an
  "is this the last chunk" flag bound in. Cutting a file short, reordering chunks, or editing a byte
  makes decryption fail loudly, never return half a backup. The Windows desktop app implements the same
  format (``backup-crypto.cjs``).

The recovery key is the data key written in groups of 8 characters (base32, with a check at the end), so
it can be read out and typed back.
"""

import base64
import hashlib
import os
import struct
from collections.abc import Iterator
from typing import BinaryIO

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

FIELD_PREFIX = "enc1:"
KEY_BYTES = 32
NONCE_BYTES = 12
TAG_BYTES = 16

MAGIC = b"SBBK1\n"
CHUNK_BYTES = 1024 * 1024
PREFIX_BYTES = 8
HEADER = struct.Struct(">6s8sI")  # magic, nonce prefix, chunk size


class DecryptionError(Exception):
    """The data is not what it should be: wrong key, damaged, cut short, or from somewhere else."""


def new_key() -> bytes:
    return os.urandom(KEY_BYTES)


# --- the recovery key -----------------------------------------------------


def _check(key: bytes) -> bytes:
    """A 5-byte fingerprint, so a mistyped recovery key is caught before it is used."""
    import hashlib

    return hashlib.sha256(b"smartbiz-recovery-check" + key).digest()[:5]


def recovery_key(key: bytes) -> str:
    """``XXXXXXXX-XXXXXXXX-...``: the 32-byte key and its check, base32, in groups of 8 characters."""
    text = base64.b32encode(key + _check(key)).decode("ascii").rstrip("=")  # 37 bytes -> 60 characters
    return "-".join(text[i : i + 8] for i in range(0, len(text), 8))


def key_from_recovery(text: str) -> bytes:
    cleaned = "".join(ch for ch in text.upper() if ch.isalnum()).replace("0", "O").replace("1", "I")
    try:
        raw = base64.b32decode(cleaned + "=" * (-len(cleaned) % 8))
    except ValueError as error:
        raise DecryptionError("That is not a recovery key.") from error
    key, check = raw[:KEY_BYTES], raw[KEY_BYTES:]
    if len(key) != KEY_BYTES or check != _check(key):
        raise DecryptionError("That recovery key has a mistake in it: check it against the printed copy.")
    return key


# --- fields -----------------------------------------------------


def encrypt_text(plain: str, key: bytes, binding: str) -> str:
    nonce = os.urandom(NONCE_BYTES)
    sealed = AESGCM(key).encrypt(nonce, plain.encode("utf-8"), binding.encode("ascii"))
    return FIELD_PREFIX + base64.urlsafe_b64encode(nonce + sealed).decode("ascii")


def is_encrypted(value: str | None) -> bool:
    return value is not None and value.startswith(FIELD_PREFIX)


def decrypt_text(value: str, key: bytes, binding: str) -> str:
    try:
        raw = base64.urlsafe_b64decode(value[len(FIELD_PREFIX) :])
        return (
            AESGCM(key).decrypt(raw[:NONCE_BYTES], raw[NONCE_BYTES:], binding.encode("ascii")).decode("utf-8")
        )
    except (InvalidTag, ValueError) as error:
        raise DecryptionError("A protected value cannot be read with this key.") from error


# --- files -----------------------------------------------------


def _nonce(prefix: bytes, index: int) -> bytes:
    return prefix + struct.pack(">I", index)


def _aad(header: bytes, index: int, final: bool) -> bytes:
    return header + struct.pack(">IB", index, 1 if final else 0)


def _read_full(source: BinaryIO, size: int) -> bytes:
    data = b""
    while len(data) < size:
        part = source.read(size - len(data))
        if not part:
            break
        data += part
    return data


def encrypt_stream(source: BinaryIO, target: BinaryIO, key: bytes, chunk_bytes: int = CHUNK_BYTES) -> None:
    prefix = os.urandom(PREFIX_BYTES)
    header = HEADER.pack(MAGIC, prefix, chunk_bytes)
    target.write(header)
    aes = AESGCM(key)
    chunk = _read_full(source, chunk_bytes)
    index = 0
    while True:
        following = _read_full(source, chunk_bytes) if len(chunk) == chunk_bytes else b""
        final = not following
        sealed = aes.encrypt(_nonce(prefix, index), chunk, _aad(header, index, final))
        target.write(struct.pack(">I", len(sealed)) + sealed)
        if final:
            return
        chunk, index = following, index + 1


def chunks(source: BinaryIO, key: bytes) -> Iterator[bytes]:
    """The plain chunks of an encrypted file, in order; raises DecryptionError on any damage."""
    header = _read_full(source, HEADER.size)
    if len(header) != HEADER.size:
        raise DecryptionError("This is not an encrypted backup.")
    magic, prefix, chunk_bytes = HEADER.unpack(header)
    if magic != MAGIC or not 0 < chunk_bytes <= 64 * CHUNK_BYTES:
        raise DecryptionError("This is not an encrypted backup.")
    aes = AESGCM(key)
    index = 0
    while True:
        size_raw = _read_full(source, 4)
        if len(size_raw) != 4:
            raise DecryptionError("The backup is cut short.")  # a file must end with a chunk marked final
        (size,) = struct.unpack(">I", size_raw)
        if size < TAG_BYTES or size > chunk_bytes + TAG_BYTES:
            raise DecryptionError("The backup is damaged.")
        sealed = _read_full(source, size)
        if len(sealed) != size:
            raise DecryptionError("The backup is cut short.")
        peek = source.read(1)
        final = peek == b""
        try:
            plain = aes.decrypt(_nonce(prefix, index), sealed, _aad(header, index, final))
        except InvalidTag as error:
            raise DecryptionError("The backup cannot be read: wrong key, or it is damaged.") from error
        yield plain
        if final:
            return
        source.seek(-1, os.SEEK_CUR)
        index += 1


def decrypt_stream(source: BinaryIO, target: BinaryIO, key: bytes) -> None:
    for plain in chunks(source, key):
        target.write(plain)


# --- escrow: the data key wrapped for the platform administrator ---------------------------
# RSA-OAEP (SHA-256) with the platform's public key. Only whoever holds the matching private key, kept
# offline, can open it. The desktop app wraps with Node's equivalent call (``backup-crypto.cjs``).

_OAEP = padding.OAEP(mgf=padding.MGF1(algorithm=hashes.SHA256()), algorithm=hashes.SHA256(), label=None)


def make_escrow_keypair() -> tuple[bytes, bytes]:
    """(private PEM, public PEM). Done once, offline, by the platform administrator."""
    private = rsa.generate_private_key(public_exponent=65537, key_size=4096)
    private_pem = private.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    public_pem = private.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return private_pem, public_pem


def escrow_fingerprint(public_pem: bytes) -> str:
    """SHA-256 of the public key's DER form: names which key a wrapped value belongs to."""
    public = serialization.load_pem_public_key(public_pem)
    der = public.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return hashlib.sha256(der).hexdigest()


def wrap_for_escrow(key: bytes, public_pem: bytes) -> str:
    public = serialization.load_pem_public_key(public_pem)
    if not isinstance(public, rsa.RSAPublicKey):
        raise DecryptionError("The escrow key must be an RSA public key.")
    return base64.b64encode(public.encrypt(key, _OAEP)).decode("ascii")


def unwrap_from_escrow(wrapped: str, private_pem: bytes) -> bytes:
    private = serialization.load_pem_private_key(private_pem, password=None)
    if not isinstance(private, rsa.RSAPrivateKey):
        raise DecryptionError("The escrow key must be an RSA private key.")
    try:
        return private.decrypt(base64.b64decode(wrapped), _OAEP)
    except ValueError as error:
        raise DecryptionError("This private key does not open that escrow record.") from error
