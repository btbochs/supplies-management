"""T1: Django 后台搜索测试。"""

from __future__ import annotations

import pytest
from django.contrib.admin.sites import AdminSite
from django.test import RequestFactory

from apps.core.admin import MaterialMasterAdmin
from apps.core.models import DictMaterialTexture, MaterialAlias, MaterialMaster, MaterialVariety

pytestmark = pytest.mark.django_db


class TestMaterialAdminSearch:
    def setup_method(self):
        self.factory = RequestFactory()
        self.site = AdminSite()
        self.admin = MaterialMasterAdmin(MaterialMaster, self.site)

    def test_search_by_name(self):
        variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")
        texture = DictMaterialTexture.objects.create(texture_name="20号")
        m = MaterialMaster.objects.create(variety=variety, material_texture=texture)
        qs = self.admin.get_search_results(self.factory.get("/"), MaterialMaster.objects.all(), "无缝钢管")[0]
        assert m in qs

    def test_search_by_spec(self):
        variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")
        texture = DictMaterialTexture.objects.create(texture_name="20号")
        m = MaterialMaster.objects.create(variety=variety, material_texture=texture)
        qs = self.admin.get_search_results(self.factory.get("/"), MaterialMaster.objects.all(), "159")[0]
        assert m in qs

    def test_search_by_alias(self):
        variety = MaterialVariety.objects.create(name="螺纹钢", spec_model="Φ25", base_unit="kg")
        texture = DictMaterialTexture.objects.create(texture_name="HRB400")
        m = MaterialMaster.objects.create(variety=variety, material_texture=texture)
        MaterialAlias.objects.create(variety=variety, alias_name="盘丝")
        qs = self.admin.get_search_results(self.factory.get("/"), MaterialMaster.objects.all(), "盘丝")[0]
        assert m in qs

    def test_search_by_code(self):
        variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")
        texture = DictMaterialTexture.objects.create(texture_name="20号")
        m = MaterialMaster.objects.create(variety=variety, material_texture=texture)
        qs = self.admin.get_search_results(self.factory.get("/"), MaterialMaster.objects.all(), m.material_code)[0]
        assert m in qs
