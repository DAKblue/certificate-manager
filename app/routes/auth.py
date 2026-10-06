from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from ..services import account_service


bp = Blueprint("auth", __name__)


@bp.route("/setup", methods=["GET", "POST"])
def setup():
    if account_service.account_exists():
        return redirect(url_for("auth.login"))
    if request.method == "POST":
        try:
            account_service.create_account(
                request.form.get("username"),
                request.form.get("password"),
            )
        except ValueError as error:
            flash(str(error), "error")
            return render_template("setup.html"), 400
        flash("本机账户已创建，请登录。", "success")
        return redirect(url_for("auth.login"))
    return render_template("setup.html")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if not account_service.account_exists():
        return redirect(url_for("auth.setup"))
    if request.method == "POST":
        account = account_service.authenticate(
            request.form.get("username"),
            request.form.get("password"),
        )
        if account:
            session.clear()
            session["account_id"] = account["id"]
            session["username"] = account["username"]
            flash("登录成功。", "success")
            return redirect(url_for("dashboard.home"))
        flash("用户名或密码不正确。", "error")
    return render_template("login.html")


@bp.post("/logout")
def logout():
    session.clear()
    flash("已退出登录。", "info")
    return redirect(url_for("auth.login"))
