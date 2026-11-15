"""T10: 系统设置服务。

设置项在代码里声明类型和默认值，计划员可以在后台修改值，不能新增或删除设置项。
"""

from __future__ import annotations

SETTING_DEFINITIONS: dict[str, dict] = {
    "require_evidence_for_cancellation": {
        "type": "bool",
        "default": True,
        "description": "作废需求计划时是否必须上传依据附件",
    },
}


def get_setting(key: str):
    """获取设置项的值。未找到返回默认值。"""
    if key not in SETTING_DEFINITIONS:
        raise KeyError(f"未知的设置项：{key}")

    definition = SETTING_DEFINITIONS[key]
    try:
        from apps.core.models import SystemSetting

        obj = SystemSetting.objects.get(key=key)
        value = obj.value
    except Exception:
        value = str(definition["default"]).lower() if definition["type"] == "bool" else str(definition["default"])

    if definition["type"] == "bool":
        return value.lower() in {"true", "1", "yes", "是"}

    return value


def set_setting(key: str, value: str) -> None:
    """设置设置项的值。只能修改已声明的设置项。"""
    if key not in SETTING_DEFINITIONS:
        raise KeyError(f"未知的设置项：{key}")

    from apps.core.models import SystemSetting

    definition = SETTING_DEFINITIONS[key]
    if definition["type"] == "bool" and value.lower() not in {"true", "false", "1", "0", "yes", "no", "是", "否"}:
        raise ValueError(f"无效的布尔值：{value}")

    obj, _ = SystemSetting.objects.get_or_create(key=key, defaults={"value": value})
    obj.value = value
    obj.save(update_fields=["value"])
