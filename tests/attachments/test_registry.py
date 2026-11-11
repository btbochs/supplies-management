"""T10: 注册表测试。"""

from __future__ import annotations

import pytest

from apps.attachments.models import AttachmentType
from apps.attachments.registry import (
    _ATTACHMENT_REGISTRY,
    get_config,
    get_registry,
    is_registered,
    register,
)
from apps.core.models import DictCategory


@pytest.mark.django_db
class TestRegistry:
    def test_register_and_get(self):
        register(
            DictCategory,
            allowed_types=[AttachmentType.OTHER],
            upload_groups=["计划员"],
            delete_groups=["计划员"],
            view_groups=["计划员", "信息管理员"],
        )
        config = get_config(DictCategory)
        assert config is not None
        assert config["allowed_types"] == [AttachmentType.OTHER]
        assert config["upload_groups"] == ["计划员"]
        _ATTACHMENT_REGISTRY.pop("core.DictCategory", None)

    def test_unregistered_returns_none(self):
        assert get_config(DictCategory) is None

    def test_is_registered_true(self):
        register(
            DictCategory,
            allowed_types=[AttachmentType.OTHER],
            upload_groups=["计划员"],
            delete_groups=["计划员"],
            view_groups=["计划员"],
        )
        assert is_registered(DictCategory) is True
        _ATTACHMENT_REGISTRY.pop("core.DictCategory", None)

    def test_is_registered_false(self):
        assert is_registered(DictCategory) is False

    def test_is_registered_on_instance(self):
        register(
            DictCategory,
            allowed_types=[AttachmentType.OTHER],
            upload_groups=["计划员"],
            delete_groups=["计划员"],
            view_groups=["计划员"],
        )
        cat = DictCategory(category_code="test", category_name="test")
        assert is_registered(cat) is True
        _ATTACHMENT_REGISTRY.pop("core.DictCategory", None)

    def test_get_registry(self):
        register(
            DictCategory,
            allowed_types=[AttachmentType.OTHER],
            upload_groups=["计划员"],
            delete_groups=["计划员"],
            view_groups=["计划员"],
        )
        registry = get_registry()
        assert "core.DictCategory" in registry
        _ATTACHMENT_REGISTRY.pop("core.DictCategory", None)

    def test_register_with_all_type_fields(self):
        register(
            DictCategory,
            allowed_types=[AttachmentType.CHANGE_EVIDENCE, AttachmentType.WECHAT_RECORD, AttachmentType.OTHER],
            upload_groups=["计划员", "信息管理员"],
            delete_groups=["计划员", "信息管理员"],
            view_groups=["计划员", "信息管理员", "仓库管理员"],
        )
        config = get_config(DictCategory)
        assert len(config["allowed_types"]) == 3
        assert len(config["upload_groups"]) == 2
        assert len(config["delete_groups"]) == 2
        assert len(config["view_groups"]) == 3
        _ATTACHMENT_REGISTRY.pop("core.DictCategory", None)
