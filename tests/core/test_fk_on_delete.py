"""T10b: 外键 on_delete=PROTECT 测试。"""

from __future__ import annotations

import pytest
from django.db.models import ProtectedError

from apps.core.models import (
    DictCategory,
    MaterialAlias,
    MaterialMaster,
    MaterialUnitConversion,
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
def material(std):
    return MaterialMaster.objects.create(
        name="无缝钢管",
        spec_model="Φ159×6",
        material_texture="20",
        standard_reference=std,
        base_unit="米",
    )


@pytest.mark.django_db
class TestMaterialAliasProtect:
    def test_cannot_delete_material_with_alias(self, material):
        MaterialAlias.objects.create(material=material, alias_name="钢管别名")
        with pytest.raises(ProtectedError):
            material.delete()

    def test_can_delete_material_without_alias(self, material):
        material.delete()
        assert not MaterialMaster.objects.filter(pk=material.pk).exists()


@pytest.mark.django_db
class TestMaterialUnitConversionProtect:
    def test_cannot_delete_material_with_conversion(self, material):
        material.has_theoretical_weight = True
        material.save()
        MaterialUnitConversion.objects.create(
            material=material,
            site_unit="米",
            base_unit="kg",
            theoretical_weight_per_site_unit="0.0239",
        )
        with pytest.raises(ProtectedError):
            material.delete()

    def test_can_delete_material_without_conversion(self, material):
        material.delete()
        assert not MaterialMaster.objects.filter(pk=material.pk).exists()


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
