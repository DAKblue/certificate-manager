"""Presets for new certificates; no database or Qt dependencies."""


def _template(key, name, category, kind, days, issuer, expiry="dated"):
    return dict(key=key, label=name, name=name, preferred_category=category,
                certificate_type=kind, expiry_kind=expiry, remind_days=days,
                issuer_placeholder=issuer)


CERTIFICATE_TEMPLATES = (
    _template("id_card", "居民身份证", "身份与出行", "身份证", 90, "例如：北京市公安局朝阳分局"),
    _template("passport", "普通护照", "身份与出行", "护照", 180, "例如：国家移民管理局"),
    _template("travel_permit", "往来港澳通行证", "身份与出行", "港澳通行证", 90, "例如：国家移民管理局"),
    _template("driver_license", "机动车驾驶证", "驾驶与交通", "驾驶证", 90, "例如：市公安局交通警察支队"),
    _template("vehicle_license", "机动车行驶证", "驾驶与交通", "行驶证", 30, "例如：市公安局交通警察支队"),
    _template("diploma", "学历毕业证", "学习与学历", "毕业证", 30, "例如：毕业院校名称", "no_expiry"),
    _template("qualification", "职业资格证", "资格与技能", "职业资格证书", 60, "例如：职业技能鉴定中心"),
    _template("social_security", "社会保障卡", "社会保障", "社保卡", 60, "例如：省人力资源和社会保障厅"),
)

_KEYWORDS = {
    "id_card": ("身份", "户籍"),
    "passport": ("护照", "出入境", "出行", "旅行", "旅游", "身份"),
    "travel_permit": ("港澳", "通行", "出入境", "出行", "旅行", "身份"),
    "driver_license": ("驾驶", "驾照", "交通", "车辆"),
    "vehicle_license": ("行驶", "车辆", "机动车", "交通", "驾驶"),
    "diploma": ("学历", "毕业", "教育", "学位", "学习"),
    "qualification": ("资格", "职业", "技能", "资质"),
    "social_security": ("社保", "医保", "社会保障", "医疗", "身份"),
}


def list_templates():
    return [item.copy() for item in CERTIFICATE_TEMPLATES]


def resolve_template_category(template, categories) -> int | None:
    preferred = template["preferred_category"]
    for category in categories:
        if category["name"] == preferred:
            return category["id"]
    for keyword in (preferred, *_KEYWORDS.get(template["key"], ())):
        for category in categories:
            if keyword in category["name"]:
                return category["id"]
    return categories[0]["id"] if categories else None
