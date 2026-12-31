"""T5d 第 6 条：统一的物资搜索函数。

所有物资搜索入口（需求计划录入、导入预览、合同无计划物资、汇总筛选、后台）
都调用 apps.core.services.material_search.search_materials，
匹配编码、名称、别名、规格、材质、压力等级、标准号，
两侧都做规范化，因此搜 "PN16" 和 "PN 16" 都能找到压力等级 PN 16 的物资。
"""

from __future__ import annotations

import pytest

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
from apps.core.services.material import create_concrete_material
from apps.core.services.material_search import (
    material_search_result_dict,
    search_materials,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def search_data(db):
    """弯头（PN16/PN25）、无缝钢管（无压力等级、停用一条）。"""
    std_elbow = StandardReference.objects.create(
        standard_family_code="GB 12459",
        standard_no="GB/T 12459-2017",
        standard_name="钢制对焊无缝管件",
    )
    std_pipe = StandardReference.objects.create(
        standard_family_code="GB 8163",
        standard_no="GB/T 8163-2018",
        standard_name="输送流体用无缝钢管",
    )
    pn16 = DictPressureGrade.objects.create(system="PN", grade="16")
    pn25 = DictPressureGrade.objects.create(system="PN", grade="25")
    texture_20 = DictMaterialTexture.objects.create(texture_name="20")

    variety_elbow = MaterialVariety.objects.create(name="弯头", spec_model="Φ219×8", base_unit="个", site_unit="个")
    m16 = create_concrete_material(
        variety=variety_elbow, material_texture=texture_20, pressure_grade=pn16, standard_reference=std_elbow
    )
    m25 = create_concrete_material(
        variety=variety_elbow, material_texture=texture_20, pressure_grade=pn25, standard_reference=std_elbow
    )

    variety_pipe = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="kg", site_unit="米")
    m_pipe = create_concrete_material(variety=variety_pipe, material_texture=texture_20, standard_reference=std_pipe)
    m_pipe_disabled = MaterialMaster(
        variety=variety_pipe,
        material_texture=texture_20,
        standard_reference=std_pipe,
        pressure_grade=pn16,
        status=MaterialStatus.DISABLED,
    )
    m_pipe_disabled.save()

    MaterialVarietyAlias.objects.create(name="弯头", alias_name="弯管")
    MaterialAlias.objects.create(variety=variety_pipe, alias_name="钢管")

    return {
        "m16": m16,
        "m25": m25,
        "m_pipe": m_pipe,
        "m_pipe_disabled": m_pipe_disabled,
        "variety_elbow": variety_elbow,
        "variety_pipe": variety_pipe,
    }


def _codes(query: str, **kwargs) -> list[str]:
    return [m.material.material_code for m in search_materials(query, **kwargs)]


class TestPressureGradeSearch:
    def test_search_pn16_without_space(self, search_data):
        assert _codes("PN16") == [search_data["m16"].material_code]

    def test_search_pn16_with_space(self, search_data):
        assert _codes("PN 16") == [search_data["m16"].material_code]

    def test_search_pn16_lowercase(self, search_data):
        assert _codes("pn16") == [search_data["m16"].material_code]

    def test_search_pn25(self, search_data):
        assert _codes("PN25") == [search_data["m25"].material_code]

    def test_search_pn_full_width(self, search_data):
        assert _codes("ＰＮ１６") == [search_data["m16"].material_code]

    def test_search_name_plus_pressure(self, search_data):
        assert _codes("弯头 PN16") == [search_data["m16"].material_code]

    def test_search_pn_matches_both_grades(self, search_data):
        assert set(_codes("PN")) == {
            search_data["m16"].material_code,
            search_data["m25"].material_code,
        }


class TestOtherFields:
    def test_search_by_code(self, search_data):
        assert _codes(search_data["m16"].material_code) == [search_data["m16"].material_code]

    def test_search_by_name(self, search_data):
        assert _codes("无缝钢管") == [search_data["m_pipe"].material_code]

    def test_search_by_spec_symbol_equivalence(self, search_data):
        expected = {search_data["m16"].material_code, search_data["m25"].material_code}
        assert set(_codes("219x8")) == expected
        assert set(_codes("219*8")) == expected
        assert set(_codes("ø219×8")) == expected

    def test_search_by_texture(self, search_data):
        assert set(_codes("20")) >= {search_data["m_pipe"].material_code}

    def test_search_by_standard_no(self, search_data):
        assert set(_codes("GB/T 12459-2017")) == {
            search_data["m16"].material_code,
            search_data["m25"].material_code,
        }

    def test_search_by_standard_family(self, search_data):
        assert set(_codes("GB 12459")) == {
            search_data["m16"].material_code,
            search_data["m25"].material_code,
        }

    def test_search_by_variety_alias(self, search_data):
        """别名按品名挂：搜"弯管"能找到该品名下所有品种规格的物资。"""
        assert set(_codes("弯管")) == {
            search_data["m16"].material_code,
            search_data["m25"].material_code,
        }

    def test_search_by_material_alias(self, search_data):
        assert _codes("钢管") == [search_data["m_pipe"].material_code]

    def test_alias_hint_for_variety_alias(self, search_data):
        matches = search_materials("弯管")
        assert matches
        assert matches[0].alias_hint == "别名：弯管"

    def test_no_alias_hint_when_matched_by_name(self, search_data):
        matches = search_materials("无缝钢管")
        assert len(matches) == 1
        assert matches[0].alias_hint == ""

    def test_multi_keyword_and(self, search_data):
        assert _codes("弯头 无缝钢管") == []

    def test_empty_query(self, search_data):
        assert search_materials("") == []
        assert search_materials("   ") == []


class TestStatusAndLimit:
    def test_disabled_excluded_by_default(self, search_data):
        codes = _codes("无缝钢管")
        assert search_data["m_pipe_disabled"].material_code not in codes

    def test_include_disabled(self, search_data):
        codes = _codes("无缝钢管", include_disabled=True)
        assert search_data["m_pipe_disabled"].material_code in codes

    def test_limit(self, db):
        texture = DictMaterialTexture.objects.create(texture_name="Q235B")
        for i in range(60):
            variety = MaterialVariety.objects.create(name=f"测试物资{i}", spec_model=f"规格{i}", base_unit="个")
            create_concrete_material(variety=variety, material_texture=texture)
        assert len(search_materials("测试物资")) == 50
        assert len(search_materials("测试物资", limit=10)) == 10

    def test_ordered_by_material_code(self, search_data):
        codes = _codes("弯头")
        assert codes == sorted(codes)


class TestResultSerialization:
    def test_result_dict_fields(self, search_data):
        match = search_materials("PN16")[0]
        data = material_search_result_dict(match)
        assert data["id"] == search_data["m16"].pk
        assert data["code"] == search_data["m16"].material_code
        assert data["name"] == "弯头"
        assert data["spec"] == "Φ219×8"
        assert data["texture"] == "20"
        assert data["pressure"] == "PN 16"
        assert data["standard"] == "GB/T 12459-2017"
        assert data["unit"] == "个"
        assert data["alias_hint"] == ""
        assert data["display"] == (f"{search_data['m16'].material_code} 弯头 Φ219×8 20 PN 16 GB/T 12459-2017")
