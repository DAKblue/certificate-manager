import sqlite3
from contextlib import contextmanager
from pathlib import Path

import config
from .runtime import get_runtime_paths


SCHEMA = """
CREATE TABLE IF NOT EXISTS app_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS local_account (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    is_builtin INTEGER NOT NULL DEFAULT 0 CHECK (is_builtin IN (0, 1)),
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS certificates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
    certificate_type TEXT NOT NULL,
    number TEXT,
    issue_date TEXT,
    expiry_kind TEXT NOT NULL CHECK (expiry_kind IN ('dated', 'no_expiry', 'unknown')),
    expiry_date TEXT,
    issuer TEXT,
    reminder_enabled INTEGER NOT NULL DEFAULT 1 CHECK (reminder_enabled IN (0, 1)),
    remind_days INTEGER NOT NULL DEFAULT 30 CHECK (remind_days BETWEEN 1 AND 365),
    remark TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK (
        (expiry_kind = 'dated' AND expiry_date IS NOT NULL)
        OR (expiry_kind IN ('no_expiry', 'unknown') AND expiry_date IS NULL)
    ),
    CHECK (
        (expiry_kind = 'dated' AND reminder_enabled IN (0, 1))
        OR (expiry_kind IN ('no_expiry', 'unknown') AND reminder_enabled = 0)
    )
);

CREATE TABLE IF NOT EXISTS attachments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    certificate_id INTEGER NOT NULL REFERENCES certificates(id) ON DELETE CASCADE,
    original_name TEXT NOT NULL,
    stored_name TEXT NOT NULL UNIQUE,
    relative_path TEXT NOT NULL,
    media_type TEXT NOT NULL,
    size_bytes INTEGER NOT NULL CHECK (size_bytes >= 0),
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_certificates_expiry ON certificates(expiry_date);
CREATE INDEX IF NOT EXISTS idx_certificates_category ON certificates(category_id);
CREATE INDEX IF NOT EXISTS idx_attachments_certificate ON attachments(certificate_id);
"""


BUILTIN_CATEGORIES = [
    ("身份与出行", 10),
    ("学习与学历", 20),
    ("驾驶与交通", 30),
    ("资格与技能", 40),
    ("其他", 50),
]


@contextmanager
def connect_db(path=None):
    database = Path(path or get_runtime_paths().database)
    database.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database, timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def _ensure_schema_columns(connection):
    columns = {row[1] for row in connection.execute("PRAGMA table_info(certificates)")}
    if "holder_name" not in columns:
        connection.execute("ALTER TABLE certificates ADD COLUMN holder_name TEXT NOT NULL DEFAULT '本人'")
    if "deleted_at" not in columns:
        connection.execute("ALTER TABLE certificates ADD COLUMN deleted_at TEXT")

    columns = {row[1] for row in connection.execute("PRAGMA table_info(local_account)")}
    for name, declaration in (
        ("key_salt", "TEXT"), ("wrapped_dek", "TEXT"),
        ("encryption_version", "INTEGER NOT NULL DEFAULT 0"),
        ("recovery_salt", "TEXT"), ("recovery_wrapped_dek", "TEXT"),
    ):
        if name not in columns:
            connection.execute(f"ALTER TABLE local_account ADD COLUMN {name} {declaration}")


def initialize_database(*, database_path=None, schema_version=None):
    """Initialize the SQLite schema in the selected runtime directory."""
    database_path = database_path or get_runtime_paths().database
    schema_version = schema_version or config.SCHEMA_VERSION

    with connect_db(database_path) as connection:
        connection.executescript(SCHEMA)
        connection.execute('BEGIN IMMEDIATE')
        _ensure_schema_columns(connection)
        current_version = connection.execute(
            "SELECT value FROM app_meta WHERE key = 'schema_version'"
        ).fetchone()
        if current_version and int(current_version["value"]) != schema_version:
            raise RuntimeError(
                "数据库结构版本不匹配。请先使用兼容版本备份或迁移数据。"
            )
        connection.execute(
            "INSERT OR IGNORE INTO app_meta(key, value) VALUES('schema_version', ?)",
            (str(schema_version),),
        )
        seeded = connection.execute(
            "SELECT value FROM app_meta WHERE key = 'builtin_categories_seeded'"
        ).fetchone()
        if not seeded:
            for name, order in BUILTIN_CATEGORIES:
                connection.execute(
                    """
                    INSERT OR IGNORE INTO categories(name, is_builtin, sort_order, created_at)
                    VALUES (?, 1, ?, datetime('now'))
                    """,
                    (name, order),
                )
            connection.execute(
                "INSERT INTO app_meta(key, value) VALUES('builtin_categories_seeded', '1')"
            )
