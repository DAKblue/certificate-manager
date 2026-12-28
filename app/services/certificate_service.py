from datetime import date, datetime, timezone
from pathlib import Path

from ..db import connect_db
from ..runtime import get_runtime_paths
from . import crypto_service
from .expiry_service import calculate_expiry


def _date_value(value, label):
    value = (value or "").strip()
    if not value:
        return None
    try:
        parsed = date.fromisoformat(value)
    except ValueError as error:
        raise ValueError(label + "格式不正确。") from error
    if parsed.isoformat() != value:
        raise ValueError(label + "格式应为YYYY-MM-DD。")
    return value


def _text(value, label, maximum, required=False):
    value = (value or "").strip()
    if required and not value:
        raise ValueError("请填写" + label + "。")
    if len(value) > maximum:
        raise ValueError(label + "不能超过" + str(maximum) + "个字符。")
    return value or None


def _validate_form(form):
    name = _text(form.get("name"), "证件名称", 120, required=True)
    certificate_type = _text(form.get("certificate_type"), "证件类型", 80, required=True)
    number = _text(form.get("number"), "证件编号", 120)
    issuer = _text(form.get("issuer"), "签发机构", 120)
    remark = _text(form.get("remark"), "备注", 2000)
    issue_date = _date_value(form.get("issue_date"), "签发日期")
    expiry_kind = (form.get("expiry_kind") or "unknown").strip()
    if expiry_kind not in {"dated", "no_expiry", "unknown"}:
        raise ValueError("有效期类型不正确。")
    expiry_date = _date_value(form.get("expiry_date"), "有效期至")
    if expiry_kind == "dated" and not expiry_date:
        raise ValueError("请选择有效期至日期。")
    if expiry_kind != "dated":
        expiry_date = None
    if issue_date and expiry_date and issue_date > expiry_date:
        raise ValueError("签发日期不能晚于有效期至。")

    try:
        category_id = int(form.get("category_id", ""))
    except (TypeError, ValueError) as error:
        raise ValueError("请选择证件类别。") from error

    try:
        remind_days = int(form.get("remind_days", "30"))
    except (TypeError, ValueError) as error:
        raise ValueError("提醒天数必须为整数。") from error
    if not 1 <= remind_days <= 365:
        raise ValueError("提醒天数需在1至365天之间。")

    reminder_enabled = bool(form.get("reminder_enabled")) and expiry_kind == "dated"
    return {
        "name": name,
        "category_id": category_id,
        "certificate_type": certificate_type,
        "number": number,
        "issue_date": issue_date,
        "expiry_kind": expiry_kind,
        "expiry_date": expiry_date,
        "issuer": issuer,
        "reminder_enabled": int(reminder_enabled),
        "remind_days": remind_days,
        "remark": remark,
    }


def _decorate(row):
    item = dict(row)
    for field in ("number", "remark"):
        item[field] = crypto_service.decrypt_text(item[field])
    item.update(
        calculate_expiry(
            item["expiry_kind"],
            item["expiry_date"],
            item["remind_days"],
            item["reminder_enabled"],
        )
    )
    if item["number"]:
        item["masked_number"] = "•••• " + item["number"][-4:]
    else:
        item["masked_number"] = "未填写"
    return item


def list_certificates():
    with connect_db() as connection:
        rows = connection.execute(
            """
            SELECT x.*, c.name AS category_name,
                   (SELECT COUNT(*) FROM attachments a WHERE a.certificate_id = x.id) AS attachment_count
            FROM certificates x
            JOIN categories c ON c.id = x.category_id
            ORDER BY
                CASE WHEN x.expiry_kind = 'dated' THEN 0 ELSE 1 END,
                x.expiry_date,
                x.updated_at DESC
            """
        ).fetchall()
    return [_decorate(row) for row in rows]


def get_certificate(certificate_id):
    with connect_db() as connection:
        row = connection.execute(
            """
            SELECT x.*, c.name AS category_name
            FROM certificates x
            JOIN categories c ON c.id = x.category_id
            WHERE x.id = ?
            """,
            (certificate_id,),
        ).fetchone()
        if row is None:
            return None
        attachments = connection.execute(
            """
            SELECT id, original_name, media_type, size_bytes, created_at
            FROM attachments WHERE certificate_id = ? ORDER BY id
            """,
            (certificate_id,),
        ).fetchall()
    item = _decorate(row)
    item["attachments"] = [dict(row) for row in attachments]
    return item


def save_certificate(form, certificate_id=None):
    data = _validate_form(form)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with connect_db() as connection:
        connection.execute("BEGIN IMMEDIATE")
        with crypto_service.writing(connection):
            for field in ("number", "remark"):
                value = data[field]
                if value and value.startswith(crypto_service.PREFIX):
                    data[field] = crypto_service.encrypt_field(value, crypto_service.get_session_key())
                else:
                    data[field] = crypto_service.encrypt_text(value)
        category = connection.execute(
            "SELECT id FROM categories WHERE id = ?", (data["category_id"],)
        ).fetchone()
        if category is None:
            raise ValueError("所选类别不存在。")

        if certificate_id is None:
            cursor = connection.execute(
                """
                INSERT INTO certificates(
                    name, category_id, certificate_type, number, issue_date,
                    expiry_kind, expiry_date, issuer, reminder_enabled,
                    remind_days, remark, created_at, updated_at
                ) VALUES (
                    :name, :category_id, :certificate_type, :number, :issue_date,
                    :expiry_kind, :expiry_date, :issuer, :reminder_enabled,
                    :remind_days, :remark, :created_at, :updated_at
                )
                """,
                {**data, "created_at": now, "updated_at": now},
            )
            return cursor.lastrowid

        existing = connection.execute(
            "SELECT id FROM certificates WHERE id = ?", (certificate_id,)
        ).fetchone()
        if existing is None:
            raise ValueError("证件记录不存在。")
        connection.execute(
            """
            UPDATE certificates SET
                name = :name, category_id = :category_id,
                certificate_type = :certificate_type, number = :number,
                issue_date = :issue_date, expiry_kind = :expiry_kind,
                expiry_date = :expiry_date, issuer = :issuer,
                reminder_enabled = :reminder_enabled,
                remind_days = :remind_days, remark = :remark,
                updated_at = :updated_at
            WHERE id = :id
            """,
            {**data, "updated_at": now, "id": certificate_id},
        )
        return certificate_id


def delete_certificate(certificate_id):
    with connect_db() as connection:
        rows = connection.execute(
            "SELECT relative_path FROM attachments WHERE certificate_id = ?",
            (certificate_id,),
        ).fetchall()
        exists = connection.execute(
            "SELECT 1 FROM certificates WHERE id = ?", (certificate_id,)
        ).fetchone()
        if not exists:
            raise ValueError("证件记录不存在。")
        connection.execute("DELETE FROM certificates WHERE id = ?", (certificate_id,))

    attachment_root = get_runtime_paths().attachments.resolve()
    cleanup_failed = False
    for row in rows:
        candidate = (attachment_root / row["relative_path"]).resolve()
        if candidate.is_relative_to(attachment_root) and candidate.is_file():
            try:
                candidate.unlink()
            except OSError:
                cleanup_failed = True
    return cleanup_failed
