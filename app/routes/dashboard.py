from datetime import date
import calendar

from flask import Blueprint, render_template, session

from ..security import login_required
from ..services.certificate_service import list_certificates
from ..services.category_service import list_categories


bp = Blueprint("dashboard", __name__)


@bp.get("/")
@login_required
def home():
    today = date.today()
    certificates = list_certificates()
    categories = list_categories()

    counts = {
        "total": len(certificates),
        "normal": 0,
        "upcoming": 0,
        "urgent": 0,
        "expired": 0,
        "no_expiry": 0,
        "unknown": 0,
    }
    for item in certificates:
        counts[item["status"]] = counts.get(item["status"], 0) + 1

    dated = [item for item in certificates if item["expiry_date"]]
    due_soon = sorted(
        [item for item in dated if 0 <= item["remaining_days"] <= 90],
        key=lambda item: item["remaining_days"],
    )
    month_end_day = calendar.monthrange(today.year, today.month)[1]
    month_end = date(today.year, today.month, month_end_day).isoformat()
    due_this_month = [
        item for item in dated
        if today.isoformat() <= item["expiry_date"] <= month_end
    ]
    category_counts = []
    for category in categories:
        category_counts.append(
            {
                "name": category["name"],
                "count": sum(1 for item in certificates if item["category_id"] == category["id"]),
            }
        )

    return render_template(
        "dashboard.html",
        counts=counts,
        due_soon=due_soon[:5],
        due_this_month=sorted(due_this_month, key=lambda item: item["expiry_date"]),
        category_counts=category_counts,
        today=today,
        username=session.get("username", "本机用户"),
    )


@bp.get("/reminders")
@login_required
def reminders():
    certificates = list_certificates()
    due = sorted(
        [item for item in certificates if item["reminder_due"]],
        key=lambda item: item["remaining_days"],
    )
    return render_template("reminders.html", certificates=due)
