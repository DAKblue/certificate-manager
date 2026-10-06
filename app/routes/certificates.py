from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..security import login_required
from ..services import certificate_service, category_service


bp = Blueprint("certificates", __name__, url_prefix="/certificates")


def _form_page(certificate=None, status=200):
    return (
        render_template(
            "certificate_form.html",
            certificate=certificate or {},
            categories=category_service.list_categories(),
            editing=bool(certificate and certificate.get("id")),
        ),
        status,
    )


@bp.get("")
@login_required
def index():
    all_items = certificate_service.list_certificates()
    categories = category_service.list_categories()
    query = (request.args.get("q") or "").strip()
    status_filter = request.args.get("status", "")
    category_filter = request.args.get("category", "")
    try:
        category_id = int(category_filter) if category_filter else None
    except ValueError:
        category_id = None

    items = all_items
    if query:
        lowered = query.casefold()
        items = [
            item for item in items
            if any(
                lowered in str(item.get(field) or "").casefold()
                for field in ("name", "certificate_type", "number", "issuer")
            )
        ]
    if status_filter:
        items = [item for item in items if item["status"] == status_filter]
    if category_id:
        items = [item for item in items if item["category_id"] == category_id]

    return render_template(
        "certificates.html",
        certificates=items,
        categories=categories,
        query=query,
        selected_status=status_filter,
        selected_category=category_filter,
    )


@bp.get("/new")
@login_required
def new():
    return _form_page()


@bp.post("/new")
@login_required
def create():
    try:
        certificate_id = certificate_service.save_certificate(request.form)
    except ValueError as error:
        flash(str(error), "error")
        return _form_page(request.form, 400)
    flash("证件已添加。", "success")
    return redirect(url_for("certificates.detail", certificate_id=certificate_id))


@bp.get("/<int:certificate_id>")
@login_required
def detail(certificate_id):
    certificate = certificate_service.get_certificate(certificate_id)
    if not certificate:
        flash("没有找到这条证件记录。", "error")
        return redirect(url_for("certificates.index"))
    show_number = request.args.get("show_number") == "1"
    certificate["display_number"] = (
        certificate["number"] or "未填写"
        if show_number
        else certificate["masked_number"]
    )
    return render_template(
        "certificate_detail.html",
        certificate=certificate,
        show_number=show_number,
    )


@bp.get("/<int:certificate_id>/edit")
@login_required
def edit(certificate_id):
    certificate = certificate_service.get_certificate(certificate_id)
    if not certificate:
        flash("没有找到这条证件记录。", "error")
        return redirect(url_for("certificates.index"))
    return _form_page(certificate)


@bp.post("/<int:certificate_id>/edit")
@login_required
def update(certificate_id):
    try:
        certificate_service.save_certificate(request.form, certificate_id)
    except ValueError as error:
        flash(str(error), "error")
        return _form_page({**request.form, "id": certificate_id}, 400)
    flash("证件信息已更新。", "success")
    return redirect(url_for("certificates.detail", certificate_id=certificate_id))


@bp.post("/<int:certificate_id>/delete")
@login_required
def delete(certificate_id):
    try:
        cleanup_failed = certificate_service.delete_certificate(certificate_id)
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("certificates.index"))
    if cleanup_failed:
        flash("证件已删除，但有附件文件无法清理；请检查本机附件目录。", "error")
    else:
        flash("证件及其关联附件已删除。", "success")
    return redirect(url_for("certificates.index"))
