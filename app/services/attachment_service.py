import hashlib
import uuid
from datetime import datetime, timezone
from pathlib import Path

import config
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


def _file_digest(stream):
    digest = hashlib.sha256()
    while chunk := stream.read(65536):
        digest.update(chunk)
    return digest.digest()


def _is_duplicate(connection, certificate_id, name, size, root, stream):
    matches = connection.execute(
        """SELECT relative_path FROM attachments
           WHERE certificate_id = ? AND original_name = ? AND size_bytes = ?""",
        (certificate_id, name, size),
    ).fetchall()
    if not matches:
        return False
    digest = _file_digest(stream)
    stream.seek(0)
    for row in matches:
        candidate = (root / row["relative_path"]).resolve()
        if candidate.is_relative_to(root) and candidate.is_file():
            with candidate.open("rb") as existing:
                if digest == _file_digest(existing):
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
    header = stream.read(16)
    stream.seek(0)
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
            if _is_duplicate(connection, certificate_id, original_name, size, root, stream):
                return False
            count = connection.execute(
                "SELECT COUNT(*) FROM attachments WHERE certificate_id = ?",
                (certificate_id,),
            ).fetchone()[0]
            if count >= config.MAX_ATTACHMENTS_PER_CERTIFICATE:
                raise ValueError("每条证件最多添加5个附件。")
            uploaded_file.save(destination)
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
