from datetime import date


def calculate_expiry(expiry_kind, expiry_date, remind_days=30, reminder_enabled=False, today=None):
    today = today or date.today()

    if expiry_kind == "no_expiry":
        return {
            "status": "no_expiry",
            "status_label": "长期有效",
            "remaining_days": None,
            "reminder_due": False,
        }
    if expiry_kind == "unknown" or not expiry_date:
        return {
            "status": "unknown",
            "status_label": "暂不清楚",
            "remaining_days": None,
            "reminder_due": False,
        }

    expiry = date.fromisoformat(expiry_date)
    remaining = (expiry - today).days
    if remaining < 0:
        status, label = "expired", "已过期"
    elif remaining <= 30:
        status, label = "urgent", "紧急"
    elif remaining <= 90:
        status, label = "upcoming", "即将到期"
    else:
        status, label = "normal", "正常"

    return {
        "status": status,
        "status_label": label,
        "remaining_days": remaining,
        "reminder_due": bool(reminder_enabled and 0 <= remaining <= int(remind_days)),
    }
