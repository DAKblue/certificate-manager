"""Portable personal-data operations shared by the desktop UI."""

import csv
import io
import shutil
from datetime import datetime

from ..db import connect_db
from ..runtime import get_runtime_paths
from . import backup_service, certificate_service


def _csv_safe(value):
    text = "" if value is None else str(value)
    if text.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + text
    return text


def export_csv(include_number=False):
    rows = certificate_service.list_certificates()
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(
        [
            "证件名称", "持有人", "类别", "类型", "证件编号", "签发日期",
            "有效期类型", "有效期至", "签发机构", "状态", "剩余天数", "备注",
        ]
    )
    expiry_labels = {
        "dated": "有截止日期",
        "no_expiry": "长期有效",
        "unknown": "暂不清楚",
    }
    for item in rows:
        writer.writerow(
            [
                _csv_safe(item["name"]),
                _csv_safe(item["holder_name"]),
                _csv_safe(item["category_name"]),
                _csv_safe(item["certificate_type"]),
                _csv_safe(item["number"] if include_number else item["masked_number"]),
                _csv_safe(item["issue_date"] or ""),
                expiry_labels[item["expiry_kind"]],
                _csv_safe(item["expiry_date"] or ""),
                _csv_safe(item["issuer"] or ""),
                item["status_label"],
                "" if item["remaining_days"] is None else item["remaining_days"],
                _csv_safe(item["remark"] or ""),
            ]
        )
    return "\ufeff" + output.getvalue()


def save_csv_export(include_number=False):
    """Write an export only inside the application's portable data directory."""
    export_dir = get_runtime_paths().exports
    export_dir.mkdir(parents=True, exist_ok=True)
    content = export_csv(include_number)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    base_name = f"证件清单-{stamp}"
    suffix = 0

    while True:
        name = f"{base_name}-{suffix}.csv" if suffix else f"{base_name}.csv"
        path = export_dir / name
        try:
            stream = path.open("x", encoding="utf-8", newline="")
        except FileExistsError:
            suffix += 1
            continue
        try:
            with stream:
                stream.write(content)
        except Exception:
            path.unlink(missing_ok=True)
            raise
        return path


def clear_personal_data():
    """Back up first, then clear certificates, attachments and custom categories."""
    before_clear = backup_service.create_backup("before-clear")
    with connect_db() as connection:
        connection.execute("DELETE FROM certificates")
        connection.execute("DELETE FROM categories WHERE is_builtin = 0")

    paths = get_runtime_paths()
    failed = []
    for data_directory in (paths.attachments, paths.exports):
        try:
            data_directory.mkdir(parents=True, exist_ok=True)
            children = list(data_directory.iterdir())
        except OSError:
            failed.append(data_directory.name)
            continue
        for item in children:
            try:
                if item.is_symlink() or item.is_file():
                    item.unlink()
                elif item.is_dir():
                    shutil.rmtree(item)
            except OSError:
                failed.append(item.name)
    if failed:
        raise RuntimeError(f"记录已清空，但有{len(failed)}项文件未清理。请检查附件和导出目录权限。操作前备份：{before_clear}")
    return before_clear
