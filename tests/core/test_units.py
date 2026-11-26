"""T4 第四步：计量单位服务模块测试。

测试共用函数：normalize_unit, get_material_available_units,
get_default_unit, is_valid_unit_for_material。
"""

import pytest

from apps.core.models import MaterialMaster, StandardReference
from apps.core.services.units import (
    get_default_unit,
    get_material_available_units,
    is_valid_unit_for_material,
    normalize_unit,
)


@pytest.fixture
def std_ref():
    return StandardReference.objects.create(
        standard_no="GB/T 8163-2018",
        standard_family_code="GB/T 8163",
        standard_name="流体输送用无缝钢管",
    )


@pytest.fixture
def material_with_units(std_ref):
    return MaterialMaster.objects.create(
        material_code="M900001",
        name="无缝钢管",
        spec_model="Φ159×6",
        material_texture="20",
        standard_reference=std_ref,
        base_unit="吨",
        site_unit="米",
    )


@pytest.fixture
def material_without_site_unit(std_ref):
    return MaterialMaster.objects.create(
        material_code="M900002",
        name="圆钢",
        spec_model="Φ20",
        material_texture="45",
        standard_reference=std_ref,
        base_unit="吨",
        site_unit="",
    )


@pytest.fixture
def material_with_duplicate_units(std_ref):
    return MaterialMaster.objects.create(
        material_code="M900003",
        name="角钢",
        spec_model="50×50×5",
        material_texture="Q235",
        standard_reference=std_ref,
        base_unit="吨",
        site_unit="吨",
    )


class TestNormalizeUnit:
    def test_chinese_units(self):
        assert normalize_unit("米") == "米"
        assert normalize_unit("吨") == "吨"
        assert normalize_unit("千克") == "千克"
        assert normalize_unit("公斤") == "千克"
        assert normalize_unit("平方米") == "平方米"

    def test_english_units(self):
        assert normalize_unit("m") == "米"
        assert normalize_unit("t") == "吨"
        assert normalize_unit("kg") == "千克"

    def test_mixed_aliases(self):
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

    def test_empty(self):
        assert normalize_unit("") == ""
        assert normalize_unit(None) == ""
        assert normalize_unit("   ") == ""

    def test_unknown_unit(self):
        assert normalize_unit("根") == "根"
        assert normalize_unit("个") == "个"
        assert normalize_unit("箱") == "箱"


@pytest.mark.django_db
class TestGetMaterialAvailableUnits:
    def test_with_both_units(self, material_with_units):
        units = get_material_available_units(material_with_units)
        assert units == ["米", "吨"]

    def test_without_site_unit(self, material_without_site_unit):
        units = get_material_available_units(material_without_site_unit)
        assert units == ["吨"]

    def test_duplicate_units(self, material_with_duplicate_units):
        units = get_material_available_units(material_with_duplicate_units)
        assert len(units) == 1
        assert units[0] == "吨"


@pytest.mark.django_db
class TestGetDefaultUnit:
    def test_with_site_unit(self, material_with_units):
        assert get_default_unit(material_with_units) == "米"

    def test_without_site_unit(self, material_without_site_unit):
        assert get_default_unit(material_without_site_unit) == "吨"


@pytest.mark.django_db
class TestIsValidUnitForMaterial:
    def test_valid_site_unit(self, material_with_units):
        assert is_valid_unit_for_material("米", material_with_units) is True
        assert is_valid_unit_for_material("m", material_with_units) is True

    def test_valid_base_unit(self, material_with_units):
        assert is_valid_unit_for_material("吨", material_with_units) is True
        assert is_valid_unit_for_material("t", material_with_units) is True

    def test_invalid_unit(self, material_with_units):
        assert is_valid_unit_for_material("根", material_with_units) is False
        assert is_valid_unit_for_material("千克", material_with_units) is False

    def test_empty_unit(self, material_with_units):
        assert is_valid_unit_for_material("", material_with_units) is False
        assert is_valid_unit_for_material(None, material_with_units) is False

    def test_material_without_site_unit(self, material_without_site_unit):
        assert is_valid_unit_for_material("吨", material_without_site_unit) is True
        assert is_valid_unit_for_material("米", material_without_site_unit) is False
