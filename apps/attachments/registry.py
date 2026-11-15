"""T10: 附件注册表。

声明每种业务对象的附件规则，新增对象只需加一条，不改附件模块。
"""

from __future__ import annotations

from typing import Any

_ATTACHMENT_REGISTRY: dict[str, dict[str, Any]] = {}


def register(
    model_class: type,
    *,
    allowed_types: list[str],
    upload_groups: list[str],
    delete_groups: list[str],
    view_groups: list[str],
) -> None:
    """注册一个业务对象的附件规则。"""
    key = f"{model_class._meta.app_label}.{model_class.__name__}"
    _ATTACHMENT_REGISTRY[key] = {
        "model": model_class,
        "allowed_types": allowed_types,
        "upload_groups": upload_groups,
        "delete_groups": delete_groups,
        "view_groups": view_groups,
    }


def get_config(obj: Any) -> dict[str, Any] | None:
    """获取对象的附件配置，未注册返回 None。"""
    model_class = obj.__class__ if not isinstance(obj, type) else obj
    key = f"{model_class._meta.app_label}.{model_class.__name__}"
    return _ATTACHMENT_REGISTRY.get(key)


def is_registered(obj: Any) -> bool:
    """判断对象是否已注册附件功能。"""
    return get_config(obj) is not None


def get_registry() -> dict[str, dict[str, Any]]:
    """返回完整注册表（只读用）。"""
    return dict(_ATTACHMENT_REGISTRY)
