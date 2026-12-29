from decimal import Decimal

import pytest

from apps.core.models import (
    DictMaterialTexture,
    MaterialMaster,
    MaterialUnitConversion,
    MaterialVariety,
    StandardReference,
)
from apps.core.services.units import compute_conversion_hint, normalize_unit

pytestmark = pytest.mark.django_db


@pytest.fixture
def std_ref(db):
    return StandardReference.objects.create(
        standard_no="GB/T 8163-2018",
        standard_family_code="GB/T 8163",
        standard_name="流体输送用无缝钢管",
    )


@pytest.fixture
def texture_20():
    return DictMaterialTexture.objects.create(texture_name="20")


@pytest.fixture
def steel_pipe_kg(std_ref, texture_20):
    variety = MaterialVariety.objects.create(
        name="无缝钢管",
        spec_model="Φ219×8",
        base_unit="千克",
        site_unit="米",
        default_theoretical_weight=Decimal("41.1700"),
    )
    MaterialUnitConversion.objects.create(
        variety=variety,
        site_unit="米",
        base_unit="千克",
        theoretical_weight_per_site_unit=Decimal("41.1700"),
    )
    return MaterialMaster.objects.create(variety=variety, material_texture=texture_20, standard_reference=std_ref)


class TestT5cUnitKg:
    def test_ton_aliases(self):
        assert normalize_unit("t") == "吨"
        assert normalize_unit("T") == "吨"
        assert normalize_unit("吨") == "吨"

    def test_kg_aliases(self):
        assert normalize_unit("kg") == "千克"
        assert normalize_unit("公斤") == "千克"
        assert normalize_unit("KG") == "千克"

    def test_no_divide_1000_in_hint(self, steel_pipe_kg):
        result = compute_conversion_hint(Decimal("100"), "米", steel_pipe_kg)
        assert result is not None
        assert "÷ 1000" not in result["hint"]

    def test_kg_conversion_direct(self, steel_pipe_kg):
        result = compute_conversion_hint(Decimal("10"), "米", steel_pipe_kg)
        assert result is not None
        assert result["suggested_qty"] == Decimal("411.700")

    def test_no_ton_weight_base(self, std_ref, texture_20):
        variety = MaterialVariety.objects.create(
            name="测试吨物资",
            spec_model="spec1",
            base_unit="吨",
            site_unit="米",
            default_theoretical_weight=Decimal("22.6000"),
        )
        MaterialUnitConversion.objects.create(
            variety=variety,
            site_unit="米",
            base_unit="吨",
            theoretical_weight_per_site_unit=Decimal("22.6000"),
        )
        m = MaterialMaster.objects.create(variety=variety, material_texture=texture_20, standard_reference=std_ref)
        result = compute_conversion_hint(Decimal("100"), "米", m)
        assert result is None


class TestTonToKgConversion:
    def test_ton_to_kg_hint(self, std_ref, texture_20):
        variety = MaterialVariety.objects.create(
            name="吨转千克物资",
            spec_model="spec_t2kg",
            base_unit="千克",
            site_unit="米",
        )
        m = MaterialMaster.objects.create(variety=variety, material_texture=texture_20, standard_reference=std_ref)
        result = compute_conversion_hint(Decimal("5"), "吨", m)
        assert result is not None
        assert result["suggested_qty"] == Decimal("5000.000")
        assert "× 1000" in result["hint"]

    def test_t_alias_to_kg(self, std_ref, texture_20):
        variety = MaterialVariety.objects.create(
            name="t转kg物资",
            spec_model="spec_t2kg2",
            base_unit="千克",
            site_unit="米",
        )
        m = MaterialMaster.objects.create(variety=variety, material_texture=texture_20, standard_reference=std_ref)
        result = compute_conversion_hint(Decimal("2"), "t", m)
        assert result is not None
        assert result["suggested_qty"] == Decimal("2000.000")

    def test_ton_to_kg_no_hint_when_base_not_kg(self, std_ref, texture_20):
        variety = MaterialVariety.objects.create(
            name="吨转米物资",
            spec_model="spec_t2m",
            base_unit="米",
            site_unit="米",
        )
        m = MaterialMaster.objects.create(variety=variety, material_texture=texture_20, standard_reference=std_ref)
        result = compute_conversion_hint(Decimal("5"), "吨", m)
        assert result is None
