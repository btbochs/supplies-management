"""T1: Django 后台搜索测试。"""

from __future__ import annotations

import pytest
from django.contrib.admin.sites import AdminSite
from django.test import RequestFactory

from apps.core.admin import MaterialMasterAdmin
from apps.core.models import (
    DictMaterialTexture,
    DictPressureGrade,
    MaterialAlias,
    MaterialMaster,
    MaterialStatus,
    MaterialVariety,
    MaterialVarietyAlias,
    StandardReference,
)

pytestmark = pytest.mark.django_db


class TestMaterialAdminSearch:
    def setup_method(self):
        self.factory = RequestFactory()
        self.site = AdminSite()
        self.admin = MaterialMasterAdmin(MaterialMaster, self.site)

    def _search(self, term):
        return self.admin.get_search_results(self.factory.get("/"), MaterialMaster.objects.all(), term)[0]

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

    def test_search_by_variety_alias(self):
        """按品名挂的现场别名（T5d 决定记录第 2 条）。"""
        variety = MaterialVariety.objects.create(name="弯头", spec_model="Φ219×8", base_unit="个")
        MaterialMaster.objects.create(variety=variety)
        MaterialVarietyAlias.objects.create(name="弯头", alias_name="弯管")
        assert MaterialMaster.objects.filter(variety=variety).first() in self._search("弯管")

    def test_search_by_pressure_grade_without_space(self):
        variety = MaterialVariety.objects.create(name="弯头", spec_model="Φ219×8", base_unit="个")
        pn16 = DictPressureGrade.objects.create(system="PN", grade="16")
        pn25 = DictPressureGrade.objects.create(system="PN", grade="25")
        m16 = MaterialMaster.objects.create(variety=variety, pressure_grade=pn16)
        m25 = MaterialMaster.objects.create(variety=variety, pressure_grade=pn25)
        qs = self._search("PN16")
        assert m16 in qs
        assert m25 not in qs

    def test_search_by_pressure_grade_with_space(self):
        variety = MaterialVariety.objects.create(name="弯头", spec_model="Φ219×8", base_unit="个")
        pn16 = DictPressureGrade.objects.create(system="PN", grade="16")
        m16 = MaterialMaster.objects.create(variety=variety, pressure_grade=pn16)
        assert m16 in self._search("PN 16")

    def test_search_by_standard_no(self):
        std = StandardReference.objects.create(
            standard_family_code="GB 8163",
            standard_no="GB/T 8163-2018",
            standard_name="输送流体用无缝钢管",
        )
        variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")
        m = MaterialMaster.objects.create(variety=variety, standard_reference=std)
        assert m in self._search("8163")
        assert m in self._search("GB 8163")

    def test_search_includes_disabled(self):
        """后台要能搜到停用的物资（列表本来就有停用筛选）。"""
        variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")
        m = MaterialMaster.objects.create(variety=variety, status=MaterialStatus.DISABLED)
        assert m in self._search("无缝钢管")

    def test_empty_search_returns_all(self):
        variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")
        m = MaterialMaster.objects.create(variety=variety)
        qs = self._search("")
        assert m in qs
        assert qs.count() == MaterialMaster.objects.count()
