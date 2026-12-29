"""T10b: 外键 on_delete=PROTECT 测试。"""

from __future__ import annotations

import pytest
from django.db.models import ProtectedError

from apps.core.models import (
    DictCategory,
    DictMaterialTexture,
    MaterialAlias,
    MaterialMaster,
    MaterialUnitConversion,
    MaterialVariety,
    StandardReference,
)


@pytest.fixture
def std(db):
    return StandardReference.objects.create(
        standard_family_code="GB 8163",
        standard_no="GB/T 8163-2018",
        standard_name="输送流体用无缝钢管",
    )


@pytest.fixture
def variety():
    return MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")


@pytest.fixture
def material(std, variety):
    texture = DictMaterialTexture.objects.create(texture_name="20")
    return MaterialMaster.objects.create(variety=variety, material_texture=texture, standard_reference=std)


@pytest.mark.django_db
class TestVarietyAliasProtect:
    def test_cannot_delete_variety_with_alias(self, variety):
        MaterialAlias.objects.create(variety=variety, alias_name="钢管别名")
        with pytest.raises(ProtectedError):
            variety.delete()

    def test_can_delete_variety_without_alias(self, variety):
        variety.delete()
        assert not MaterialVariety.objects.filter(pk=variety.pk).exists()


@pytest.mark.django_db
class TestVarietyUnitConversionProtect:
    def test_cannot_delete_variety_with_conversion(self, variety):
        MaterialUnitConversion.objects.create(
            variety=variety,
            site_unit="米",
            base_unit="kg",
            theoretical_weight_per_site_unit="0.0239",
        )
        with pytest.raises(ProtectedError):
            variety.delete()

    def test_can_delete_variety_without_conversion(self, variety):
        variety.delete()
        assert not MaterialVariety.objects.filter(pk=variety.pk).exists()


@pytest.mark.django_db
class TestConcreteMaterialDelete:
    def test_can_delete_concrete_material_with_alias_on_variety(self, material, variety):
        MaterialAlias.objects.create(variety=variety, alias_name="别名")
        material.delete()
        assert not MaterialMaster.objects.filter(pk=material.pk).exists()
        assert MaterialVariety.objects.filter(pk=variety.pk).exists()


@pytest.mark.django_db
class TestDictCategoryProtect:
    def test_cannot_delete_parent_with_children(self, db):
        parent = DictCategory.objects.create(category_code="01", category_name="钢材", level=1)
        DictCategory.objects.create(category_code="0101", category_name="钢管", parent=parent, level=2)
        with pytest.raises(ProtectedError):
            parent.delete()

    def test_can_delete_leaf_category(self, db):
        cat = DictCategory.objects.create(category_code="01", category_name="钢材", level=1)
        cat.delete()
        assert not DictCategory.objects.filter(pk=cat.pk).exists()
