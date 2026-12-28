import hashlib
import uuid
from datetime import datetime, timezone
from pathlib import Path

import config
from . import crypto_service
from ..db import connect_db
from ..runtime import get_runtime_paths


ALLOWED_EXTENSIONS = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".pdf": "application/pdf",
}


def list_for_certificate(certificate_id):
    with connect_db() as connection:
        rows = connection.execute(
            """
            SELECT id, original_name, media_type, size_bytes, created_at
            FROM attachments WHERE certificate_id = ? ORDER BY id
            """,
            (certificate_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_attachment(attachment_id):
    with connect_db() as connection:
        row = connection.execute(
            """
            SELECT id, certificate_id, original_name, stored_name,
                   relative_path, media_type, size_bytes
            FROM attachments WHERE id = ?
            """,
            (attachment_id,),
        ).fetchone()
    return dict(row) if row else None


def _safe_display_name(filename):
    name = (filename or "").replace("\\", "/").split("/")[-1]
    name = "".join(character for character in name if ord(character) >= 32 and ord(character) != 127)
    return name[:255]


def _matches_file_signature(extension, header):
    if extension in {".jpg", ".jpeg"}:
        return header.startswith(b"\xff\xd8\xff")
    if extension == ".png":
        return header.startswith(b"\x89PNG\r\n\x1a\n")
    if extension == ".webp":
        return len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP"
    if extension == ".pdf":
        return header.startswith(b"%PDF-")
    return False


def read_attachment_bytes(attachment_id) -> tuple[dict, bytes]:
    item = get_attachment(attachment_id)
    if not item:
        raise ValueError("附件记录已不存在。")
    root = get_runtime_paths().attachments.resolve()
    path = (root / item["relative_path"]).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("附件文件不存在或路径无效。")
    data = path.read_bytes()
    item["encrypted"] = crypto_service.is_encrypted_bytes(data)
    return item, crypto_service.decrypt_bytes(data)


def _is_duplicate(connection, certificate_id, name, size, root, data):
    matches = connection.execute(
        """SELECT relative_path FROM attachments
           WHERE certificate_id = ? AND original_name = ? AND size_bytes = ?""",
        (certificate_id, name, size),
    ).fetchall()
    if not matches:
        return False
    digest = hashlib.sha256(data).digest()
    for row in matches:
        candidate = (root / row["relative_path"]).resolve()
        if candidate.is_relative_to(root) and candidate.is_file():
            existing = crypto_service.decrypt_bytes(candidate.read_bytes())
            if digest == hashlib.sha256(existing).digest():
                return True
    return False


def save_upload(certificate_id, uploaded_file):
    """Return False for an identical same-name attachment, True after saving."""
    if not uploaded_file or not uploaded_file.filename:
        raise ValueError("请选择要添加的附件。")
    original_name = _safe_display_name(uploaded_file.filename)
    if not original_name:
        raise ValueError("无法识别这个文件名。")
    extension = Path(original_name).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise ValueError("目前只支持 JPG、PNG、WEBP 图片和 PDF 文件。")

    stream = uploaded_file.stream
    stream.seek(0, 2)
    size = stream.tell()
    stream.seek(0)
    if size <= 0:
        raise ValueError("附件内容为空。")
    if size > config.MAX_ATTACHMENT_BYTES:
        raise ValueError("单个附件不能超过10 MB。")
    data = stream.read(size + 1)
    if len(data) != size:
        raise ValueError("附件大小发生变化，请重新添加。")
    header = data[:16]
    if not _matches_file_signature(extension, header):
        raise ValueError("文件内容与扩展名不匹配。")

    root = get_runtime_paths().attachments.resolve()
    stored_name = uuid.uuid4().hex + extension
    destination = (root / stored_name).resolve()
    if not destination.is_relative_to(root):
        raise ValueError("附件路径无效。")

    try:
        with connect_db() as connection:
            connection.execute("BEGIN IMMEDIATE")
            certificate = connection.execute(
                "SELECT id FROM certificates WHERE id = ?", (certificate_id,)
            ).fetchone()
            if not certificate:
                raise ValueError("证件记录不存在。")
            if _is_duplicate(connection, certificate_id, original_name, size, root, data):
                return False
            count = connection.execute(
                "SELECT COUNT(*) FROM attachments WHERE certificate_id = ?",
                (certificate_id,),
            ).fetchone()[0]
            if count >= config.MAX_ATTACHMENTS_PER_CERTIFICATE:
                raise ValueError("每条证件最多添加5个附件。")
            with crypto_service.writing(connection):
                destination.write_bytes(crypto_service.encrypt_bytes(data))
            connection.execute(
                """
                INSERT INTO attachments(
                    certificate_id, original_name, stored_name, relative_path,
                    media_type, size_bytes, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    certificate_id,
                    original_name,
                    stored_name,
                    stored_name,
                    ALLOWED_EXTENSIONS[extension],
                    size,
                    datetime.now(timezone.utc).isoformat(timespec="seconds"),
                ),
            )
    except Exception:
        if destination.exists():
            destination.unlink()
        raise
    return True


def delete_attachment(attachment_id):
    attachment = get_attachment(attachment_id)
    if not attachment:
        raise ValueError("附件不存在。")
    with connect_db() as connection:
        connection.execute("DELETE FROM attachments WHERE id = ?", (attachment_id,))
    root = get_runtime_paths().attachments.resolve()
    candidate = (root / attachment["relative_path"]).resolve()
    cleanup_failed = False
    if candidate.is_relative_to(root) and candidate.is_file():
        try:
            candidate.unlink()
        except OSError:
            cleanup_failed = True
    return attachment["certificate_id"], cleanup_failed
