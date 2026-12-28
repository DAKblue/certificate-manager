import sqlite3
from datetime import datetime, timezone

from ..db import connect_db


def list_categories():
    with connect_db() as connection:
        rows = connection.execute(
            """
            SELECT c.id, c.name, c.is_builtin, c.sort_order,
                   COUNT(CASE WHEN x.deleted_at IS NULL THEN x.id END) AS certificate_count,
                   COUNT(x.deleted_at) AS deleted_count
            FROM categories AS c
            LEFT JOIN certificates AS x ON x.category_id = c.id
            GROUP BY c.id
            ORDER BY c.sort_order, c.name
            """
        ).fetchall()
    return [dict(row) for row in rows]


def _validated_name(name):
    name = (name or "").strip()
    if not 1 <= len(name) <= 40:
        raise ValueError("分类名称需为1至40个字符。")
    return name


def add_category(name):
    name = _validated_name(name)
    try:
        with connect_db() as connection:
            connection.execute(
                """
                INSERT INTO categories(name, is_builtin, sort_order, created_at)
                VALUES (?, 0, 100, ?)
                """,
                (name, datetime.now(timezone.utc).isoformat(timespec="seconds")),
            )
    except sqlite3.IntegrityError as error:
        if "UNIQUE constraint failed" in str(error):
            raise ValueError("这个分类名称已经存在。") from error
        raise


def rename_category(category_id, name):
    name = _validated_name(name)
    try:
        with connect_db() as connection:
            category = connection.execute(
                "SELECT id FROM categories WHERE id = ?", (category_id,)
            ).fetchone()
            if not category:
                raise ValueError("分类不存在。")
            connection.execute(
                "UPDATE categories SET name = ? WHERE id = ?",
                (name, category_id),
            )
    except sqlite3.IntegrityError as error:
        if "UNIQUE constraint failed" in str(error):
            raise ValueError("这个分类名称已经存在。") from error
        raise


def delete_category(category_id, target_category_id=None):
    with connect_db() as connection:
        connection.execute("BEGIN IMMEDIATE")
        category = connection.execute(
            "SELECT id, name FROM categories WHERE id = ?", (category_id,)
        ).fetchone()
        if not category:
            raise ValueError("分类不存在。")

        total_categories = connection.execute(
            "SELECT COUNT(*) FROM categories"
        ).fetchone()[0]
        if total_categories <= 1:
            raise ValueError("至少保留一个证件分类。")

        certificate_count = connection.execute(
            "SELECT COUNT(*) FROM certificates WHERE category_id = ?",
            (category_id,),
        ).fetchone()[0]
        target_name = None
        if certificate_count:
            try:
                target_id = int(target_category_id or "")
            except (TypeError, ValueError) as error:
                raise ValueError("该分类下有证件，请先选择转入类别。") from error
            if target_id == category_id:
                raise ValueError("转入类别不能与待删除类别相同。")
            target = connection.execute(
                "SELECT id, name FROM categories WHERE id = ?", (target_id,)
            ).fetchone()
            if not target:
                raise ValueError("请选择有效的转入类别。")
            target_name = target["name"]
            connection.execute(
                "UPDATE certificates SET category_id = ? WHERE category_id = ?",
                (target_id, category_id),
            )

        connection.execute("DELETE FROM categories WHERE id = ?", (category_id,))
        return certificate_count, target_name