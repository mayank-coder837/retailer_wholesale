"""Encryption of fields and backup files: round trips, and every way the data can be damaged."""

import io
import os

import pytest

from app.core import crypto
from app.core.crypto import DecryptionError


def test_a_field_round_trips_and_is_different_every_time() -> None:
    key = crypto.new_key()
    first = crypto.encrypt_text("AE070331234567890123456", key, "biz-1")
    second = crypto.encrypt_text("AE070331234567890123456", key, "biz-1")
    assert first != second  # a fresh nonce each time: equal values do not look equal
    assert first.startswith("enc1:")
    assert "AE07" not in first
    assert crypto.decrypt_text(first, key, "biz-1") == "AE070331234567890123456"
    assert crypto.decrypt_text(crypto.encrypt_text("", key, "b"), key, "b") == ""
    assert crypto.decrypt_text(crypto.encrypt_text("عميل ٣", key, "b"), key, "b") == "عميل ٣"


def test_a_field_cannot_be_read_with_the_wrong_key_the_wrong_business_or_after_a_change() -> None:
    key = crypto.new_key()
    sealed = crypto.encrypt_text("secret", key, "biz-1")
    with pytest.raises(DecryptionError):
        crypto.decrypt_text(sealed, crypto.new_key(), "biz-1")
    with pytest.raises(DecryptionError):
        crypto.decrypt_text(sealed, key, "biz-2")  # copied into another business's row
    mid = len(sealed) // 2
    flipped = sealed[:mid] + ("A" if sealed[mid] != "A" else "B") + sealed[mid + 1 :]
    with pytest.raises(DecryptionError):
        crypto.decrypt_text(flipped, key, "biz-1")
    with pytest.raises(DecryptionError):
        crypto.decrypt_text("enc1:!!!not base64!!!", key, "biz-1")


def test_the_recovery_key_is_readable_and_catches_a_mistake() -> None:
    key = crypto.new_key()
    written = crypto.recovery_key(key)
    groups = written.split("-")
    assert all(len(g) == 8 for g in groups[:-1])
    assert crypto.key_from_recovery(written) == key
    assert crypto.key_from_recovery(written.lower().replace("-", " ")) == key  # typed back loosely
    wrong = written[:5] + ("A" if written[5] != "A" else "B") + written[6:]
    with pytest.raises(DecryptionError):
        crypto.key_from_recovery(wrong)
    with pytest.raises(DecryptionError):
        crypto.key_from_recovery("not a key at all")
    with pytest.raises(DecryptionError):
        crypto.key_from_recovery("")


def seal(data: bytes, key: bytes, chunk: int = 64) -> bytes:
    out = io.BytesIO()
    crypto.encrypt_stream(io.BytesIO(data), out, key, chunk_bytes=chunk)
    return out.getvalue()


def open_(blob: bytes, key: bytes) -> bytes:
    out = io.BytesIO()
    crypto.decrypt_stream(io.BytesIO(blob), out, key)
    return out.getvalue()


@pytest.mark.parametrize("size", [0, 1, 63, 64, 65, 128, 129, 1000])
def test_a_file_of_any_size_round_trips_including_exact_chunk_multiples(size: int) -> None:
    key = crypto.new_key()
    data = os.urandom(size)
    assert open_(seal(data, key), key) == data


def test_a_big_file_in_real_sized_chunks_round_trips() -> None:
    key = crypto.new_key()
    data = os.urandom(crypto.CHUNK_BYTES * 2 + 12345)
    sealed = io.BytesIO()
    crypto.encrypt_stream(io.BytesIO(data), sealed, key)
    assert open_(sealed.getvalue(), key) == data
    assert data[:100] not in sealed.getvalue()


def test_a_wrong_key_a_flipped_byte_a_cut_file_and_swapped_chunks_all_fail_loudly() -> None:
    key = crypto.new_key()
    data = os.urandom(500)
    blob = seal(data, key)
    with pytest.raises(DecryptionError):
        open_(blob, crypto.new_key())
    flipped = bytearray(blob)
    flipped[len(blob) // 2] ^= 0x01
    with pytest.raises(DecryptionError):
        open_(bytes(flipped), key)
    with pytest.raises(DecryptionError):  # cut at a chunk boundary: no chunk is marked final any more
        open_(blob[: crypto.HEADER.size + 4 + 64 + crypto.TAG_BYTES], key)
    with pytest.raises(DecryptionError):  # cut in the middle of a chunk
        open_(blob[:-10], key)
    with pytest.raises(DecryptionError):
        open_(b"", key)
    with pytest.raises(DecryptionError):
        open_(b"SBBK1\n" + b"x" * 5, key)
    with pytest.raises(DecryptionError):
        open_(b"plain text, not a backup at all" * 3, key)
    # Two chunks swapped.
    header = blob[: crypto.HEADER.size]
    body = blob[crypto.HEADER.size :]
    size = 4 + 64 + crypto.TAG_BYTES
    a, b, rest = body[:size], body[size : 2 * size], body[2 * size :]
    with pytest.raises(DecryptionError):
        open_(header + b + a + rest, key)
    # Two encryptions of the same data differ (random prefix).
    assert seal(data, key) != blob
