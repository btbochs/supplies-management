"""T1: Django 后台搜索测试。"""

from __future__ import annotations

import pytest
from django.contrib.admin.sites import AdminSite
from django.test import RequestFactory

from apps.core.admin import MaterialMasterAdmin
from apps.core.models import MaterialAlias, MaterialMaster

pytestmark = pytest.mark.django_db


class TestMaterialAdminSearch:
    def setup_method(self):
        self.factory = RequestFactory()
        self.site = AdminSite()
        self.admin = MaterialMasterAdmin(MaterialMaster, self.site)

    def test_search_by_name(self):
        m = MaterialMaster.objects.create(
            material_code="M000001", name="无缝钢管", spec_model="Φ159×6", material_texture="20号", base_unit="kg"
        )
        qs = self.admin.get_search_results(self.factory.get("/"), MaterialMaster.objects.all(), "无缝钢管")[0]
        assert m in qs

    def test_search_by_spec(self):
        m = MaterialMaster.objects.create(
            material_code="M000001", name="无缝钢管", spec_model="Φ159×6", material_texture="20号", base_unit="kg"
        )
        qs = self.admin.get_search_results(self.factory.get("/"), MaterialMaster.objects.all(), "159")[0]
        assert m in qs

    def test_search_by_alias(self):
        m = MaterialMaster.objects.create(
            material_code="M000001", name="螺纹钢", spec_model="Φ25", material_texture="HRB400", base_unit="kg"
        )
        MaterialAlias.objects.create(material=m, alias_name="盘丝")
        qs = self.admin.get_search_results(self.factory.get("/"), MaterialMaster.objects.all(), "盘丝")[0]
        assert m in qs

    def test_search_by_code(self):
        m = MaterialMaster.objects.create(
            material_code="M000001", name="无缝钢管", spec_model="Φ159×6", material_texture="20号", base_unit="kg"
        )
        qs = self.admin.get_search_results(self.factory.get("/"), MaterialMaster.objects.all(), "M000001")[0]
        assert m in qs
