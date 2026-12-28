import json
import os
import shutil
import sqlite3
import tempfile
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

import config
from ..db import connect_db, _ensure_schema_columns
from . import crypto_service
from ..runtime import get_runtime_paths


FORMAT_VERSION = 1


def create_backup(label="backup"):
    paths = get_runtime_paths()
    backup_dir = paths.backups.resolve()
    attachment_dir = paths.attachments.resolve()
    database = paths.database.resolve()
    backup_dir.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    output = backup_dir / (label + "-" + stamp + ".zip")
    with tempfile.TemporaryDirectory(dir=backup_dir) as temp_dir:
        temp = Path(temp_dir)
        database_snapshot = temp / "app.db"
        source = sqlite3.connect(str(database))
        destination = sqlite3.connect(str(database_snapshot))
        try:
            source.backup(destination)
        finally:
            destination.close()
            source.close()

        manifest = {
            "format_version": FORMAT_VERSION,
            "schema_version": config.SCHEMA_VERSION,
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        with zipfile.ZipFile(temp / "complete.zip", "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.write(database_snapshot, "app.db")
            archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False))
            if attachment_dir.exists():
                for file_path in attachment_dir.rglob("*"):
                    if file_path.is_file():
                        archive.write(file_path, "attachments/" + file_path.relative_to(attachment_dir).as_posix())
        os.replace(temp / "complete.zip", output)
    return output


def _safe_member_path(stage, member):
    name = member.filename
    posix_path = PurePosixPath(name)
    if (
        posix_path.is_absolute()
        or ".." in posix_path.parts
        or "\\" in name
        or ":" in name
    ):
        raise ValueError("备份文件包含无效路径。")
    if name not in {"app.db", "manifest.json"} and not name.startswith("attachments/"):
        raise ValueError("备份文件包含未支持的内容。")
    mode = member.external_attr >> 16
    if mode and (mode & 0o170000) == 0o120000:
        raise ValueError("备份文件不允许包含符号链接。")
    result = (stage / Path(*posix_path.parts)).resolve()
    if not result.is_relative_to(stage.resolve()):
        raise ValueError("备份路径超出恢复目录。")
    return result


def restore_backup(uploaded_file):
    paths = get_runtime_paths()
    instance = paths.root.resolve()
    backup_dir = paths.backups.resolve()
    database = paths.database.resolve()
    attachment_dir = paths.attachments.resolve()
    restore_id = uuid.uuid4().hex

    with tempfile.TemporaryDirectory(dir=backup_dir) as temp_dir:
        stage = Path(temp_dir).resolve()
        archive_path = stage / "incoming.zip"
        uploaded_file.save(archive_path)
        extraction = stage / "restored"
        extraction.mkdir()

        try:
            with zipfile.ZipFile(archive_path) as archive:
                members = archive.infolist()
                if len(members) > 10000:
                    raise ValueError("备份文件包含过多项目。")
                total_uncompressed = sum(item.file_size for item in members)
                if total_uncompressed > 250 * 1024 * 1024:
                    raise ValueError("备份解压后的总大小超过250 MB。")
                if len({item.filename for item in members}) != len(members):
                    raise ValueError("备份文件包含重复路径。")
                for member in members:
                    target = _safe_member_path(extraction, member)
                    if member.is_dir():
                        target.mkdir(parents=True, exist_ok=True)
                        continue
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(member) as source, target.open("wb") as destination:
                        shutil.copyfileobj(source, destination)
        except (zipfile.BadZipFile, RuntimeError, NotImplementedError) as error:
            raise ValueError("备份文件无法读取。") from error

        manifest_path = extraction / "manifest.json"
        staged_db = extraction / "app.db"
        staged_attachments = extraction / "attachments"
        if not manifest_path.is_file() or not staged_db.is_file():
            raise ValueError("备份缺少数据库或版本清单。")
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (UnicodeError, json.JSONDecodeError) as error:
            raise ValueError("备份版本清单无法读取。") from error
        if not isinstance(manifest, dict):
            raise ValueError("备份版本清单格式不正确。")
        if type(manifest.get("format_version")) is not int or manifest["format_version"] != FORMAT_VERSION:
            raise ValueError("备份文件格式版本不受支持。")
        if (
            type(manifest.get("schema_version")) is not int
            or manifest["schema_version"] != config.SCHEMA_VERSION
        ):
            raise ValueError("备份数据库版本与当前软件不匹配。")

        check = sqlite3.connect(str(staged_db))
        try:
            result = check.execute("PRAGMA integrity_check").fetchone()
            if not result or result[0] != "ok":
                raise ValueError("备份数据库完整性检查未通过。")
            account_row = check.execute(
                "SELECT id FROM local_account WHERE id = 1"
            ).fetchone()
            version_row = check.execute(
                "SELECT value FROM app_meta WHERE key = 'schema_version'"
            ).fetchone()
            if (
                not account_row
                or not version_row
                or int(version_row[0]) != config.SCHEMA_VERSION
            ):
                raise ValueError("备份数据库内容与版本清单不一致。")

            expected_tables = {
                "app_meta", "local_account", "categories", "certificates", "attachments"
            }
            actual_tables = {
                row[0]
                for row in check.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                ).fetchall()
            }
            if not expected_tables.issubset(actual_tables):
                raise ValueError("备份数据库缺少系统所需的数据表。")
            if check.execute("PRAGMA foreign_key_check").fetchone():
                raise ValueError("备份数据库存在无效的数据关联。")

            attachment_rows = check.execute(
                "SELECT relative_path FROM attachments"
            ).fetchall()
            attachment_root = staged_attachments.resolve()
            for attachment_row in attachment_rows:
                relative_name = attachment_row[0]
                if (
                    not isinstance(relative_name, str)
                    or not relative_name
                    or "\\" in relative_name
                    or ":" in relative_name
                ):
                    raise ValueError("备份中的附件路径无效。")
                relative_path = PurePosixPath(relative_name)
                if (
                    relative_path.is_absolute()
                    or ".." in relative_path.parts
                    or relative_path.as_posix() != relative_name
                ):
                    raise ValueError("备份中的附件路径无效。")
                attachment_file = (
                    staged_attachments / Path(*relative_path.parts)
                ).resolve()
                if (
                    not attachment_file.is_relative_to(attachment_root)
                    or not attachment_file.is_file()
                ):
                    raise ValueError("备份缺少数据库所引用的附件文件。")
        except sqlite3.DatabaseError as error:
            raise ValueError("备份中的数据库无法读取。") from error
        finally:
            check.close()

        with connect_db(staged_db) as staged:
            _ensure_schema_columns(staged)
        current_backup = create_backup("before-restore")
        old_db = instance / ("app-old-" + restore_id + ".db")
        old_attachments = instance / ("attachments-old-" + restore_id)
        moved_db = False
        moved_attachments = False
        installed_db = False
        installed_attachments = False

        try:
            if database.exists():
                os.replace(database, old_db)
                moved_db = True
            if attachment_dir.exists():
                os.replace(attachment_dir, old_attachments)
                moved_attachments = True

            os.replace(staged_db, database)
            installed_db = True
            if staged_attachments.exists():
                os.replace(staged_attachments, attachment_dir)
            else:
                attachment_dir.mkdir(parents=True, exist_ok=True)
            installed_attachments = True
        except Exception as install_error:
            try:
                if installed_attachments and attachment_dir.exists():
                    shutil.rmtree(attachment_dir)
                if moved_attachments and old_attachments.exists():
                    os.replace(old_attachments, attachment_dir)
                if installed_db and database.exists():
                    database.unlink()
                if moved_db and old_db.exists():
                    os.replace(old_db, database)
            except Exception as rollback_error:
                raise RuntimeError(f"恢复失败，回退未完成。请保留程序目录并检查资料。操作前备份：{current_backup}。详细信息：{rollback_error}") from install_error
            raise RuntimeError(f"恢复失败，已回退原资料。操作前备份：{current_backup}。详细信息：{install_error}") from install_error

        if old_db.exists():
            try:
                old_db.unlink()
            except OSError:
                pass
        if old_attachments.exists():
            shutil.rmtree(old_attachments, ignore_errors=True)
        crypto_service.clear_session_key()
        return current_backup


def list_backups():
    directory = get_runtime_paths().backups
    return sorted(
        [path for path in directory.glob("*.zip") if path.is_file()],
        key=lambda item: item.stat().st_mtime,
        reverse=True,
    )
