from functools import wraps

from flask import flash, redirect, session, url_for


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if session.get("account_id") != 1:
            flash("请先登录。", "info")
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)

    return wrapped
