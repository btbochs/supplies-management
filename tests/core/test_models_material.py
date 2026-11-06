"""T1: 标准号与物资相关模型测试（StandardReference、MaterialMaster、MaterialAlias、MaterialUnitConversion）。"""

from __future__ import annotations

import pytest
from django.db import IntegrityError

from apps.core.models import (
    MaterialAlias,
    MaterialMaster,
    MaterialStatus,
    MaterialUnitConversion,
    StandardReference,
    StandardStatus,
)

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


class TestMaterialMaster:
    def test_create(self):
        m = MaterialMaster.objects.create(
            material_code="M000001",
            name="无缝钢管",
            spec_model="Φ159×6",
            material_texture="20号",
            base_unit="kg",
            status=MaterialStatus.ACTIVE,
        )
        assert m.pk
        assert m.status == MaterialStatus.ACTIVE

    def test_status_choices(self):
        assert MaterialStatus.ACTIVE.label == "启用"
        assert MaterialStatus.DISABLED.label == "停用"

    def test_unique_constraint(self):
        std = StandardReference.objects.create(
            standard_family_code="GB/T 8163",
            standard_no="GB/T 8163-2018",
            standard_name="test",
            status=StandardStatus.ACTIVE,
        )
        MaterialMaster.objects.create(
            material_code="M000001",
            name="无缝钢管",
            spec_model="Φ159×6",
            material_texture="20号",
            standard_reference=std,
            base_unit="kg",
        )
        from django.core.exceptions import ValidationError

        with pytest.raises(ValidationError, match="物资已存在"):
            MaterialMaster.objects.create(
                material_code="M000002",
                name="无缝钢管",
                spec_model="Φ159×6",
                material_texture="20号",
                standard_reference=std,
                base_unit="kg",
            )

    def test_material_code_unique(self):
        MaterialMaster.objects.create(
            material_code="M000001", name="A", spec_model="s", material_texture="t", base_unit="kg"
        )
        with pytest.raises(IntegrityError):
            MaterialMaster.objects.create(
                material_code="M000001", name="B", spec_model="s", material_texture="t", base_unit="kg"
            )

    def test_str(self):
        m = MaterialMaster(material_code="M000001", name="无缝钢管", spec_model="Φ159×6")
        assert "M000001" in str(m) or "无缝钢管" in str(m)


class TestMaterialAlias:
    def test_create(self):
        m = MaterialMaster.objects.create(
            material_code="M000001", name="螺纹钢", spec_model="Φ25", material_texture="HRB400", base_unit="kg"
        )
        a = MaterialAlias.objects.create(material=m, alias_name="盘丝")
        assert a.pk

    def test_unique_together(self):
        m = MaterialMaster.objects.create(
            material_code="M000001", name="螺纹钢", spec_model="Φ25", material_texture="HRB400", base_unit="kg"
        )
        MaterialAlias.objects.create(material=m, alias_name="盘丝")
        with pytest.raises(IntegrityError):
            MaterialAlias.objects.create(material=m, alias_name="盘丝")

    def test_search_by_alias(self):
        m = MaterialMaster.objects.create(
            material_code="M000001", name="螺纹钢", spec_model="Φ25", material_texture="HRB400", base_unit="kg"
        )
        MaterialAlias.objects.create(material=m, alias_name="盘丝")
        found = MaterialMaster.objects.filter(aliases__alias_name="盘丝")
        assert m in found


class TestMaterialUnitConversion:
    def test_create(self):
        m = MaterialMaster.objects.create(
            material_code="M000001",
            name="无缝钢管",
            spec_model="Φ159×6",
            material_texture="20号",
            base_unit="kg",
            site_unit="m",
            has_theoretical_weight=True,
        )
        conv = MaterialUnitConversion.objects.create(
            material=m,
            site_unit="m",
            base_unit="kg",
            theoretical_weight_per_site_unit="22.4600",
        )
        assert conv.pk

    def test_only_for_theoretical_weight_materials(self):
        m = MaterialMaster.objects.create(
            material_code="M000001",
            name="桥架",
            spec_model="200×100",
            material_texture="镀锌",
            base_unit="kg",
            has_theoretical_weight=False,
        )
        conv = MaterialUnitConversion(
            material=m,
            site_unit="m",
            base_unit="kg",
            theoretical_weight_per_site_unit="10.0000",
        )
        from django.core.exceptions import ValidationError

        with pytest.raises(ValidationError):
            conv.full_clean()
