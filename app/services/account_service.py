import base64
import math
import shutil
import threading
import time
from datetime import datetime, timezone

from werkzeug.security import check_password_hash, generate_password_hash

from ..db import connect_db
from ..runtime import get_runtime_paths
from . import backup_service, crypto_service as crypto

_guard = threading.RLock()
_failures = 0
_locked_until = 0.0


def reset_login_guard():
    global _failures, _locked_until
    with _guard:
        _failures = 0
        _locked_until = 0.0


def _credentials(password, dek):
    salt = crypto.generate_salt()
    return (generate_password_hash(password), base64.b64encode(salt).decode("ascii"),
            crypto.wrap_dek(dek, password, salt))


def _unwrap(account, password):
    if account["encryption_version"] != 1 or not account["wrapped_dek"] or not account["key_salt"]:
        raise ValueError("账户密钥信息不完整或版本不支持，请检查备份。")
    return crypto.unwrap_dek(account["wrapped_dek"], password,
                             base64.b64decode(account["key_salt"], validate=True))


def migrate_plaintext_records(connection, dek):
    # Version zero is entirely plaintext. Do not publish the DEK before commit.
    for row in connection.execute("SELECT id, number, remark FROM certificates"):
        connection.execute("UPDATE certificates SET number=?, remark=? WHERE id=?",
                           (crypto.encrypt_field(row["number"], dek),
                            crypto.encrypt_field(row["remark"], dek), row["id"]))



def account_exists():
    with connect_db() as connection:
        row = connection.execute("SELECT 1 FROM local_account WHERE id = 1").fetchone()
    return row is not None


def _recovery_credentials(recovery_key: str, dek: bytes):
    salt = crypto.generate_salt()
    return (
        base64.b64encode(salt).decode("ascii"),
        crypto.wrap_dek(dek, recovery_key, salt),
    )


def create_account(username, password):
    username = (username or "").strip()
    if not 3 <= len(username) <= 40:
        raise ValueError("用户名长度需为3至40个字符。")
    if len(password or "") < 8:
        raise ValueError("密码至少需要8个字符。")
    if account_exists():
        raise ValueError("本机账户已经创建。")

    dek = crypto.generate_dek()
    recovery_key = crypto.generate_recovery_key()
    with _guard:
        with connect_db() as connection:
            connection.execute(
                """INSERT INTO local_account(id, username, password_hash, key_salt,
                   wrapped_dek, encryption_version, recovery_salt, recovery_wrapped_dek,
                   created_at) VALUES (1, ?, ?, ?, ?, 1, ?, ?, ?)""",
                (
                    username,
                    *_credentials(password, dek),
                    *_recovery_credentials(recovery_key, dek),
                    datetime.now(timezone.utc).isoformat(timespec="seconds"),
                ),
            )
            migrate_plaintext_records(connection, dek)
        crypto.set_session_key(dek)
        reset_login_guard()
    return recovery_key


def _check_guard():
    remaining = _locked_until - time.monotonic()
    if remaining > 0:
        raise ValueError(f"登录尝试次数过多，请在 {math.ceil(remaining)} 秒后重试。")
    if _locked_until:
        reset_login_guard()


def authenticate(username, password):
    global _failures, _locked_until
    with _guard:
        _check_guard()
        with connect_db() as connection:
            connection.execute("BEGIN IMMEDIATE")
            account = connection.execute("SELECT * FROM local_account WHERE id=1").fetchone()
            if (not account or account["username"] != (username or "").strip()
                    or not check_password_hash(account["password_hash"], password or "")):
                _failures += 1
                if _failures >= 5:
                    _locked_until = time.monotonic() + 30
                    _check_guard()
                return None

            if account["encryption_version"] == 0:
                dek = crypto.generate_dek()
                salt = crypto.generate_salt()
                connection.execute(
                    """UPDATE local_account SET key_salt=?, wrapped_dek=?,
                       encryption_version=1 WHERE id=1""",
                    (base64.b64encode(salt).decode("ascii"), crypto.wrap_dek(dek, password, salt)),
                )
                migrate_plaintext_records(connection, dek)
            else:
                dek = _unwrap(account, password)
        crypto.set_session_key(dek)
        reset_login_guard()
        return {"id": account["id"], "username": account["username"]}


def change_password(current_password: str, new_password: str):
    with _guard, connect_db() as connection:
        connection.execute("BEGIN IMMEDIATE")
        account = connection.execute("SELECT * FROM local_account WHERE id=1").fetchone()
        if not account or not check_password_hash(account["password_hash"], current_password or ""):
            raise ValueError("当前密码不正确。")
        if len(new_password or "") < 8:
            raise ValueError("新密码至少需要8个字符。")
        dek = _unwrap(account, current_password)
        connection.execute(
            "UPDATE local_account SET password_hash=?, key_salt=?, wrapped_dek=? WHERE id=1",
            _credentials(new_password, dek),
        )


def has_recovery_key() -> bool:
    with connect_db() as connection:
        row = connection.execute(
            "SELECT recovery_wrapped_dek FROM local_account WHERE id = 1"
        ).fetchone()
    return bool(row and row["recovery_wrapped_dek"])


def regenerate_recovery_key(current_password: str) -> str:
    with _guard, connect_db() as connection:
        connection.execute("BEGIN IMMEDIATE")
        account = connection.execute("SELECT * FROM local_account WHERE id=1").fetchone()
        if not account or not check_password_hash(account["password_hash"], current_password or ""):
            raise ValueError("当前密码不正确。")
        dek = _unwrap(account, current_password)
        recovery_key = crypto.generate_recovery_key()
        connection.execute(
            "UPDATE local_account SET recovery_salt=?, recovery_wrapped_dek=? WHERE id=1",
            _recovery_credentials(recovery_key, dek),
        )
    return recovery_key


def reset_password_with_recovery_key(recovery_key: str, new_password: str) -> str:
    global _failures, _locked_until
    if len(new_password or "") < 8:
        raise ValueError("新密码至少需要8个字符。")
    normalized = crypto.normalize_recovery_key(recovery_key)
    with _guard:
        _check_guard()
        with connect_db() as connection:
            connection.execute("BEGIN IMMEDIATE")
            account = connection.execute("SELECT * FROM local_account WHERE id=1").fetchone()
            if not account:
                raise ValueError("尚未创建本机账户。")
            if not account["recovery_wrapped_dek"] or not account["recovery_salt"]:
                raise ValueError("当前账户尚未生成紧急恢复密钥，请使用原密码登录或选择清空重建。")
            try:
                dek = crypto.unwrap_dek(
                    account["recovery_wrapped_dek"],
                    normalized,
                    base64.b64decode(account["recovery_salt"], validate=True),
                )
            except ValueError as exc:
                _failures += 1
                if _failures >= 5:
                    _locked_until = time.monotonic() + 30
                    _check_guard()
                raise ValueError("紧急恢复密钥不正确。") from exc
            connection.execute(
                "UPDATE local_account SET password_hash=?, key_salt=?, wrapped_dek=?, encryption_version=1 WHERE id=1",
                _credentials(new_password, dek),
            )
            username = account["username"]
        crypto.set_session_key(dek)
        reset_login_guard()
        return username


def reset_account_and_wipe_data():
    """Last-resort local reset when both password and recovery key are lost."""
    with _guard:
        before_reset = backup_service.create_backup("before-reset")
        with connect_db() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("DELETE FROM certificates")
            connection.execute("DELETE FROM categories WHERE is_builtin = 0")
            connection.execute("DELETE FROM local_account")
        paths = get_runtime_paths()
        for folder in (paths.attachments, paths.exports):
            folder.mkdir(parents=True, exist_ok=True)
            for item in list(folder.iterdir()):
                try:
                    if item.is_symlink() or item.is_file():
                        item.unlink()
                    elif item.is_dir():
                        shutil.rmtree(item)
                except OSError:
                    pass
        crypto.clear_session_key()
        reset_login_guard()
        return before_reset


def lock_session():
    with _guard:
        crypto.clear_session_key()


def current_username():
    with connect_db() as connection:
        account = connection.execute(
            "SELECT username FROM local_account WHERE id = 1"
        ).fetchone()
    return account["username"] if account else None
