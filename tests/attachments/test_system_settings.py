"""T10: 系统设置测试。"""

from __future__ import annotations

import pytest

from apps.core.models import SystemSetting
from apps.core.services.system_settings import get_setting, set_setting


@pytest.mark.django_db
class TestSystemSetting:
    def test_get_default_bool(self):
        assert get_setting("require_evidence_for_cancellation") is True

    def test_get_after_set(self):
        set_setting("require_evidence_for_cancellation", "false")
        assert get_setting("require_evidence_for_cancellation") is False

    def test_set_bool_chinese(self):
        set_setting("require_evidence_for_cancellation", "否")
        assert get_setting("require_evidence_for_cancellation") is False

    def test_set_unknown_key_raises(self):
        with pytest.raises(KeyError, match="未知的设置项"):
            set_setting("nonexistent_key", "value")

    def test_get_unknown_key_raises(self):
        with pytest.raises(KeyError, match="未知的设置项"):
            get_setting("nonexistent_key")

    def test_set_invalid_bool_raises(self):
        with pytest.raises(ValueError, match="无效的布尔值"):
            set_setting("require_evidence_for_cancellation", "invalid")

    def test_model_str(self):
        obj = SystemSetting.objects.create(key="test_key", value="test_value")
        assert str(obj) == "test_key = test_value"
