from pathlib import Path

from flask import Blueprint, current_app, flash, redirect, request, send_file, url_for

from ..security import login_required
from ..services import attachment_service, certificate_service


bp = Blueprint("attachments", __name__, url_prefix="/attachments")


@bp.post("/certificate/<int:certificate_id>")
@login_required
def upload(certificate_id):
    if not certificate_service.get_certificate(certificate_id):
        flash("证件记录不存在。", "error")
        return redirect(url_for("certificates.index"))
    try:
        attachment_service.save_upload(certificate_id, request.files.get("attachment"))
    except ValueError as error:
        flash(str(error), "error")
    else:
        flash("附件已添加。", "success")
    return redirect(url_for("certificates.detail", certificate_id=certificate_id))


@bp.get("/<int:attachment_id>/open")
@login_required
def open_attachment(attachment_id):
    attachment = attachment_service.get_attachment(attachment_id)
    if not attachment:
        flash("附件不存在。", "error")
        return redirect(url_for("certificates.index"))
    root = Path(current_app.config["ATTACHMENT_DIR"]).resolve()
    path = (root / attachment["relative_path"]).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        flash("附件文件缺失或路径无效。", "error")
        return redirect(url_for("certificates.detail", certificate_id=attachment["certificate_id"]))
    return send_file(
        path,
        mimetype=attachment["media_type"],
        as_attachment=False,
        download_name=attachment["original_name"],
        conditional=True,
    )


@bp.post("/<int:attachment_id>/delete")
@login_required
def delete_attachment(attachment_id):
    try:
        certificate_id, cleanup_failed = attachment_service.delete_attachment(attachment_id)
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("certificates.index"))
    if cleanup_failed:
        flash("附件记录已删除，但本机文件无法清理；请检查附件目录。", "error")
    else:
        flash("附件已删除。", "success")
    return redirect(url_for("certificates.detail", certificate_id=certificate_id))
