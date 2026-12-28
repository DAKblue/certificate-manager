"""Authenticated envelopes for the active portable database."""
from contextlib import contextmanager
import base64
import hashlib
import os
import secrets
import threading

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from ..runtime import get_runtime_paths

FILE_MAGIC = b"CMENC1\x00\x00"
PREFIX = "enc:v1:"
RECOVERY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
RECOVERY_LENGTH = 24
_lock = threading.RLock()
_key = _database = None


def generate_recovery_key() -> str:
    """Generate a 24-char Crockford-style recovery key (120-bit entropy)."""
    chars = "".join(secrets.choice(RECOVERY_ALPHABET) for _ in range(RECOVERY_LENGTH))
    return "-".join(chars[i : i + 4] for i in range(0, RECOVERY_LENGTH, 4))


def normalize_recovery_key(raw: str) -> str:
    """Normalize user-entered recovery key, tolerating spaces, hyphens, and case."""
    cleaned = "".join(ch for ch in (raw or "").upper() if ch not in " -\t\r\n")
    if len(cleaned) != RECOVERY_LENGTH or any(ch not in RECOVERY_ALPHABET for ch in cleaned):
        raise ValueError("紧急恢复密钥格式不正确，应为 24 位字母与数字组合。")
    return "-".join(cleaned[i : i + 4] for i in range(0, RECOVERY_LENGTH, 4))


def generate_salt() -> bytes:
    return os.urandom(16)


def generate_dek() -> bytes:
    return AESGCM.generate_key(bit_length=256)


def derive_kek(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310_000, dklen=32)


def _seal(key, data, aad=None):
    nonce = os.urandom(12)
    return nonce + AESGCM(key).encrypt(nonce, data, aad)


def _open(key, data, aad=None):
    if key is None:
        raise ValueError("应用已锁定，请重新登录。")
    try:
        return AESGCM(key).decrypt(data[:12], data[12:], aad)
    except (InvalidTag, ValueError) as exc:
        raise ValueError("解密失败，请检查密码或数据完整性。") from exc


def _check_key(key):
    if not isinstance(key, bytes) or len(key) != 32:
        raise ValueError("数据密钥必须为 32 字节。")


def wrap_dek(dek: bytes, password: str, salt: bytes) -> str:
    _check_key(dek)
    return base64.b64encode(_seal(derive_kek(password, salt), dek)).decode("ascii")


def unwrap_dek(wrapped_dek: str, password: str, salt: bytes) -> bytes:
    dek = _open(derive_kek(password, salt), base64.b64decode(wrapped_dek, validate=True))
    _check_key(dek)
    return dek


def set_session_key(dek: bytes):
    global _key, _database
    _check_key(dek)
    with _lock:
        _key, _database = dek, get_runtime_paths().database


def get_session_key() -> bytes | None:
    with _lock:
        return _key if _database == get_runtime_paths().database else None


def clear_session_key():
    global _key, _database
    with _lock:
        _key = _database = None


def has_session_key() -> bool:
    return get_session_key() is not None


@contextmanager
def writing(connection):
    """Do not silently downgrade a locked, encrypted database to plaintext."""
    with _lock:
        if not has_session_key() and connection.execute(
            "SELECT 1 FROM local_account WHERE encryption_version != 0"
        ).fetchone():
            raise ValueError("应用已锁定，请重新登录。")
        yield


def encrypt_field(value, key):
    """Encode known plaintext, including literal prefix text from legacy forms."""
    if not value or key is None:
        return value
    return PREFIX + base64.b64encode(_seal(key, value.encode())).decode("ascii")


def encrypt_text(value: str | None) -> str | None:
    if not value or value.startswith(PREFIX):
        return value
    return encrypt_field(value, get_session_key())


def decrypt_text(value: str | None) -> str | None:
    if not value or not value.startswith(PREFIX):
        return value
    return _open(get_session_key(), base64.b64decode(value[len(PREFIX):], validate=True)).decode()


def is_encrypted_bytes(data: bytes) -> bool:
    return data.startswith(FILE_MAGIC)


def encrypt_bytes(data: bytes) -> bytes:
    key = get_session_key()
    return FILE_MAGIC + _seal(key, data, FILE_MAGIC) if key else data


def decrypt_bytes(data: bytes) -> bytes:
    if not is_encrypted_bytes(data):
        return data
    return _open(get_session_key(), data[len(FILE_MAGIC):], FILE_MAGIC)
