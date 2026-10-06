from flask import Blueprint, Response, abort, flash, redirect, render_template, request, send_file, session, url_for

from ..db import connect_db
from ..security import login_required
from ..services import backup_service, data_service


bp = Blueprint("data_management", __name__, url_prefix="/data")


@bp.get("")
@login_required
def index():
    backups = backup_service.list_backups()
    return render_template("data_management.html", backups=backups)


@bp.post("/backup")
@login_required
def create_backup():
    path = backup_service.create_backup()
    flash("备份已生成。备份文件包含本机证件数据，请妥善保管。", "success")
    return redirect(url_for("data_management.index", saved=path.name))


@bp.get("/backups/<path:filename>")
@login_required
def download_backup(filename):
    matching = [path for path in backup_service.list_backups() if path.name == filename]
    if not matching:
        abort(404)
    return send_file(matching[0], as_attachment=True, download_name=matching[0].name)


@bp.post("/restore")
@login_required
def restore():
    uploaded = request.files.get("backup_file")
    if not uploaded or not uploaded.filename:
        flash("请选择备份文件。", "error")
        return redirect(url_for("data_management.index"))
    try:
        previous = backup_service.restore_backup(uploaded)
    except (ValueError, OSError) as error:
        flash("恢复未完成：" + str(error), "error")
        return redirect(url_for("data_management.index"))
    session.clear()
    flash("数据已恢复。请使用备份中的本机账户重新登录。恢复前数据备份为：" + previous.name, "success")
    return redirect(url_for("auth.login"))


@bp.get("/export.csv")
@login_required
def export_csv():
    include_number = request.args.get("include_number") == "1"
    content = data_service.export_csv(include_number)
    return Response(
        content,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=certificate-list.csv"},
    )


@bp.post("/clear")
@login_required
def clear_data():
    if request.form.get("confirmation") != "清空":
        flash("请输入“清空”后再提交。", "error")
        return redirect(url_for("data_management.index"))

    try:
        before_clear = data_service.clear_personal_data()
    except OSError as error:
        flash("清空过程中出现文件错误：" + str(error), "error")
        return redirect(url_for("data_management.index"))

    flash(
        "证件记录、附件和自定义分类已清空；本机登录账户及预设类别保留。清空前备份为：" + before_clear.name,
        "success",
    )
    return redirect(url_for("data_management.index"))
