"""T4 第四步：计量单位共用函数测试。

测试：normalize_unit（等价写法）、get_registered_unit（登记单位）、
compute_conversion_hint（折算提示）、judge_import_row_unit（导入行单位判断）。
"""

from decimal import Decimal

import pytest

from apps.core.models import (
    MaterialMaster,
    MaterialUnitConversion,
    StandardReference,
)
from apps.core.services.units import (
    compute_conversion_hint,
    get_registered_unit,
    judge_import_row_unit,
    normalize_unit,
)


@pytest.fixture
def std_ref(db):
    return StandardReference.objects.create(
        standard_no="GB/T 8163-2018",
        standard_family_code="GB/T 8163",
        standard_name="流体输送用无缝钢管",
    )


@pytest.fixture
def steel_pipe_ton(std_ref):
    m = MaterialMaster(
        name="无缝钢管",
        spec_model="Φ159×6",
        material_texture="20",
        standard_reference=std_ref,
        base_unit="吨",
        site_unit="米",
        has_theoretical_weight=True,
    )
    m.save()
    MaterialUnitConversion.objects.create(
        material=m,
        site_unit="米",
        base_unit="吨",
        theoretical_weight_per_site_unit=Decimal("22.6000"),
    )
    return m


@pytest.fixture
def steel_pipe_kg(std_ref):
    m = MaterialMaster(
        name="无缝钢管",
        spec_model="Φ219×8",
        material_texture="20",
        standard_reference=std_ref,
        base_unit="千克",
        site_unit="米",
        has_theoretical_weight=True,
    )
    m.save()
    MaterialUnitConversion.objects.create(
        material=m,
        site_unit="米",
        base_unit="千克",
        theoretical_weight_per_site_unit=Decimal("41.1700"),
    )
    return m


@pytest.fixture
def rebar_no_conversion(std_ref):
    m = MaterialMaster(
        name="螺纹钢",
        spec_model="HRB400 Φ16",
        material_texture="HRB400",
        standard_reference=std_ref,
        base_unit="吨",
        site_unit="",
        has_theoretical_weight=False,
    )
    m.save()
    return m


@pytest.fixture
def material_meter_no_site(std_ref):
    m = MaterialMaster(
        name="电缆",
        spec_model="YJV 3×4",
        material_texture="",
        standard_reference=std_ref,
        base_unit="米",
        site_unit="",
        has_theoretical_weight=False,
    )
    m.save()
    return m


class TestNormalizeUnit:
    def test_chinese_to_canonical(self):
        assert normalize_unit("米") == "米"
        assert normalize_unit("吨") == "吨"
        assert normalize_unit("千克") == "千克"
        assert normalize_unit("公斤") == "千克"
        assert normalize_unit("平方米") == "平方米"

    def test_english_to_canonical(self):
        assert normalize_unit("m") == "米"
        assert normalize_unit("t") == "吨"
        assert normalize_unit("kg") == "千克"

    def test_area_aliases(self):
        assert normalize_unit("㎡") == "平方米"
        assert normalize_unit("m²") == "平方米"
        assert normalize_unit("m2") == "平方米"

    def test_case_insensitive(self):
        assert normalize_unit("M") == "米"
        assert normalize_unit("T") == "吨"
        assert normalize_unit("KG") == "千克"
        assert normalize_unit("Kg") == "千克"

    def test_whitespace(self):
        assert normalize_unit(" 米 ") == "米"
        assert normalize_unit("  吨  ") == "吨"
        assert normalize_unit("  kg  ") == "千克"

    def test_empty(self):
        assert normalize_unit("") == ""
        assert normalize_unit(None) == ""
        assert normalize_unit("   ") == ""

    def test_unknown_unit_passthrough(self):
        assert normalize_unit("根") == "根"
        assert normalize_unit("个") == "个"
        assert normalize_unit("箱") == "箱"


@pytest.mark.django_db
class TestGetRegisteredUnit:
    def test_returns_base_unit(self, steel_pipe_ton):
        assert get_registered_unit(steel_pipe_ton) == "吨"

    def test_returns_kg(self, steel_pipe_kg):
        assert get_registered_unit(steel_pipe_kg) == "千克"

    def test_returns_meter(self, material_meter_no_site):
        assert get_registered_unit(material_meter_no_site) == "米"


@pytest.mark.django_db
class TestComputeConversionHint:
    def test_steel_pipe_100m_to_ton(self, steel_pipe_ton):
        result = compute_conversion_hint(Decimal("100"), "米", steel_pipe_ton)
        assert result is not None
        assert result["suggested_qty"] == Decimal("2.260")
        assert result["hint"] == "100 米 × 22.6000 千克/米 ÷ 1000 ≈ 2.260 吨"

    def test_steel_pipe_50m_to_ton(self, steel_pipe_ton):
        result = compute_conversion_hint(Decimal("50"), "米", steel_pipe_ton)
        assert result is not None
        assert result["suggested_qty"] == Decimal("1.130")

    def test_steel_pipe_m_to_kg(self, steel_pipe_kg):
        result = compute_conversion_hint(Decimal("10"), "米", steel_pipe_kg)
        assert result is not None
        assert result["suggested_qty"] == Decimal("411.700")
        assert "÷ 1000" not in result["hint"]

    def test_english_unit_m_matches(self, steel_pipe_ton):
        result = compute_conversion_hint(Decimal("100"), "m", steel_pipe_ton)
        assert result is not None
        assert result["suggested_qty"] == Decimal("2.260")

    def test_no_conversion_when_base_not_weight(self, material_meter_no_site):
        result = compute_conversion_hint(Decimal("100"), "米", material_meter_no_site)
        assert result is None

    def test_no_conversion_when_no_has_theoretical_weight(self, rebar_no_conversion):
        result = compute_conversion_hint(Decimal("100"), "吨", rebar_no_conversion)
        assert result is None

    def test_no_conversion_when_empty_unit(self, steel_pipe_ton):
        result = compute_conversion_hint(Decimal("100"), "", steel_pipe_ton)
        assert result is None

    def test_no_conversion_when_unit_not_site(self, steel_pipe_ton):
        result = compute_conversion_hint(Decimal("100"), "根", steel_pipe_ton)
        assert result is None

    def test_no_conversion_record(self, std_ref):
        m = MaterialMaster(
            name="测试物资",
            spec_model="test1",
            material_texture="20",
            standard_reference=std_ref,
            base_unit="吨",
            site_unit="米",
            has_theoretical_weight=True,
        )
        m.save()
        result = compute_conversion_hint(Decimal("100"), "米", m)
        assert result is None


@pytest.mark.django_db
class TestJudgeImportRowUnit:
    def test_consistent_unit(self, steel_pipe_ton):
        result = judge_import_row_unit(Decimal("100"), "吨", steel_pipe_ton)
        assert result["needs_qty_confirm"] is False
        assert result["suggested_qty"] is None
        assert result["hint"] == ""

    def test_consistent_english_unit(self, steel_pipe_ton):
        result = judge_import_row_unit(Decimal("100"), "t", steel_pipe_ton)
        assert result["needs_qty_confirm"] is False
        assert result["suggested_qty"] is None

    def test_empty_unit(self, steel_pipe_ton):
        result = judge_import_row_unit(Decimal("100"), "", steel_pipe_ton)
        assert result["needs_qty_confirm"] is False
        assert result["suggested_qty"] is None
        assert result["hint"] == ""

    def test_can_convert_m_to_ton(self, steel_pipe_ton):
        result = judge_import_row_unit(Decimal("100"), "米", steel_pipe_ton)
        assert result["needs_qty_confirm"] is True
        assert result["suggested_qty"] == Decimal("2.260")
        assert "折算约" in result["hint"]
        assert "2.260" in result["hint"]

    def test_cannot_convert_no_data(self, rebar_no_conversion):
        result = judge_import_row_unit(Decimal("10"), "根", rebar_no_conversion)
        assert result["needs_qty_confirm"] is True
        assert result["suggested_qty"] is None
        assert "没有换算数据" in result["hint"]

    def test_cannot_convert_base_not_weight(self, material_meter_no_site):
        result = judge_import_row_unit(Decimal("10"), "根", material_meter_no_site)
        assert result["needs_qty_confirm"] is True
        assert result["suggested_qty"] is None
        assert "没有换算数据" in result["hint"]

    def test_different_material_different_result(self, steel_pipe_ton, rebar_no_conversion):
        r1 = judge_import_row_unit(Decimal("100"), "米", steel_pipe_ton)
        r2 = judge_import_row_unit(Decimal("100"), "米", rebar_no_conversion)
        assert r1["needs_qty_confirm"] is True
        assert r1["suggested_qty"] is not None
        assert r2["needs_qty_confirm"] is True
        assert r2["suggested_qty"] is None
