from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..security import login_required
from ..services import category_service


bp = Blueprint("categories", __name__, url_prefix="/categories")


@bp.get("")
@login_required
def index():
    return render_template("categories.html", categories=category_service.list_categories())


@bp.post("")
@login_required
def create():
    try:
        category_service.add_category(request.form.get("name"))
    except ValueError as error:
        flash(str(error), "error")
    else:
        flash("分类已添加。", "success")
    return redirect(url_for("categories.index"))


@bp.post("/<int:category_id>/rename")
@login_required
def rename(category_id):
    try:
        category_service.rename_category(category_id, request.form.get("name"))
    except ValueError as error:
        flash(str(error), "error")
    else:
        flash("分类名称已更新。", "success")
    return redirect(url_for("categories.index"))


@bp.post("/<int:category_id>/delete")
@login_required
def delete(category_id):
    try:
        moved_count, target_name = category_service.delete_category(
            category_id,
            request.form.get("target_category_id"),
        )
    except ValueError as error:
        flash(str(error), "error")
    else:
        if moved_count:
            flash(
                f"分类已删除，{moved_count} 条证件已转入“{target_name}”。",
                "success",
            )
        else:
            flash("分类已删除。", "success")
    return redirect(url_for("categories.index"))