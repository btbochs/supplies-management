"""T1: 标准号与物资相关模型测试（StandardReference、MaterialVariety、MaterialMaster、MaterialVarietyAlias、MaterialUnitConversion）。"""

from __future__ import annotations

import pytest
from django.db import IntegrityError

from apps.core.models import (
    DictMaterialTexture,
    MaterialStatus,
    MaterialUnitConversion,
    MaterialVariety,
    MaterialVarietyAlias,
    StandardReference,
    StandardStatus,
)
from apps.core.services.material import create_concrete_material, create_variety

pytestmark = pytest.mark.django_db


class TestStandardReference:
    def test_create(self):
        s = StandardReference.objects.create(
            standard_family_code="GB/T 8163",
            standard_no="GB/T 8163-2018",
            standard_name="输送流体用无缝钢管",
            status=StandardStatus.ACTIVE,
        )
        assert s.pk

    def test_version_chain(self):
        old = StandardReference.objects.create(
            standard_family_code="GB/T 8163",
            standard_no="GB/T 8163-2008",
            standard_name="输送流体用无缝钢管",
            status=StandardStatus.ABOLISHED,
        )
        new = StandardReference.objects.create(
            standard_family_code="GB/T 8163",
            standard_no="GB/T 8163-2018",
            standard_name="输送流体用无缝钢管",
            status=StandardStatus.ACTIVE,
            replaces_standard=old,
        )
        assert new.replaces_standard == old
        assert old.replaced_by.first() == new

    def test_status_choices(self):
        assert StandardStatus.ACTIVE.label == "现行"
        assert StandardStatus.ABOLISHED.label == "废止"


class TestMaterialVariety:
    def test_create(self):
        v = create_variety(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")
        assert v.pk
        assert v.variety_code.startswith("M")

    def test_status_choices(self):
        assert MaterialStatus.ACTIVE.label == "启用"
        assert MaterialStatus.DISABLED.label == "停用"

    def test_unique_constraint(self):
        create_variety(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")
        from django.core.exceptions import ValidationError

        with pytest.raises(ValidationError, match="品种规格已存在"):
            create_variety(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")

    def test_variety_code_auto_generated(self):
        v = create_variety(name="A", spec_model="s", base_unit="kg")
        assert v.variety_code.startswith("M")
        assert len(v.variety_code) == 9

    def test_str(self):
        v = create_variety(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")
        assert v.variety_code in str(v)
        assert "无缝钢管" in str(v)


class TestMaterialMaster:
    def test_create(self):
        variety = create_variety(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")
        texture = DictMaterialTexture.objects.create(texture_name="20号")
        m = create_concrete_material(variety, material_texture=texture)
        assert m.pk
        assert m.status == MaterialStatus.ACTIVE

    def test_material_code_format(self):
        variety = create_variety(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")
        m = create_concrete_material(variety)
        assert m.material_code == f"{variety.variety_code}-001"

    def test_material_code_unique(self):
        variety = create_variety(name="A", spec_model="s1", base_unit="kg")
        create_concrete_material(variety)
        v2 = create_variety(name="B", spec_model="s2", base_unit="kg")
        m2 = create_concrete_material(v2)
        assert m2.material_code != f"{variety.variety_code}-001"

    def test_unique_constraint_same_combination(self):
        variety = create_variety(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")
        texture = DictMaterialTexture.objects.create(texture_name="20号")
        std = StandardReference.objects.create(
            standard_family_code="GB/T 8163",
            standard_no="GB/T 8163-2018",
            standard_name="test",
            status=StandardStatus.ACTIVE,
        )
        create_concrete_material(variety, material_texture=texture, standard_reference=std)
        with pytest.raises(IntegrityError):
            create_concrete_material(variety, material_texture=texture, standard_reference=std)

    def test_str(self):
        variety = create_variety(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")
        m = create_concrete_material(variety)
        assert m.material_code in str(m) or "无缝钢管" in str(m)


class TestMaterialVarietyAlias:
    def test_create(self):
        variety = create_variety(name="螺纹钢", spec_model="Φ25", base_unit="kg")
        a = MaterialVarietyAlias.objects.create(name=variety.name, alias_name="盘丝")
        assert a.pk

    def test_unique_together(self):
        variety = create_variety(name="螺纹钢", spec_model="Φ25", base_unit="kg")
        MaterialVarietyAlias.objects.create(name=variety.name, alias_name="盘丝")
        with pytest.raises(IntegrityError):
            MaterialVarietyAlias.objects.create(name=variety.name, alias_name="盘丝")

    def test_search_by_alias(self):
        variety = create_variety(name="螺纹钢", spec_model="Φ25", base_unit="kg")
        MaterialVarietyAlias.objects.create(name=variety.name, alias_name="盘丝")
        found = MaterialVariety.objects.filter(
            name__in=MaterialVarietyAlias.objects.filter(alias_name="盘丝").values_list("name", flat=True)
        )
        assert variety in found


class TestMaterialUnitConversion:
    def test_create(self):
        variety = create_variety(
            name="无缝钢管",
            spec_model="Φ159×6",
            base_unit="kg",
            site_unit="m",
            default_theoretical_weight=None,
        )
        conv = MaterialUnitConversion.objects.create(
            variety=variety,
            site_unit="m",
            base_unit="kg",
            theoretical_weight_per_site_unit="22.4600",
        )
        assert conv.pk
