from datetime import datetime, timezone

from werkzeug.security import check_password_hash, generate_password_hash

from ..db import connect_db


def account_exists():
    with connect_db() as connection:
        row = connection.execute("SELECT 1 FROM local_account WHERE id = 1").fetchone()
    return row is not None


def create_account(username, password):
    username = (username or "").strip()
    if not 3 <= len(username) <= 40:
        raise ValueError("用户名长度需为3至40个字符。")
    if len(password or "") < 8:
        raise ValueError("密码至少需要8个字符。")
    if account_exists():
        raise ValueError("本机账户已经创建。")

    with connect_db() as connection:
        connection.execute(
            """
            INSERT INTO local_account(id, username, password_hash, created_at)
            VALUES (1, ?, ?, ?)
            """,
            (
                username,
                generate_password_hash(password),
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
            ),
        )


def authenticate(username, password):
    with connect_db() as connection:
        account = connection.execute(
            "SELECT id, username, password_hash FROM local_account WHERE id = 1"
        ).fetchone()
    if account and account["username"] == (username or "").strip():
        if check_password_hash(account["password_hash"], password or ""):
            return {"id": account["id"], "username": account["username"]}
    return None


def current_username():
    with connect_db() as connection:
        account = connection.execute(
            "SELECT username FROM local_account WHERE id = 1"
        ).fetchone()
    return account["username"] if account else None
