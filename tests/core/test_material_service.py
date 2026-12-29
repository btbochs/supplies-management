"""T1: 物资服务函数测试（lineage 归一化、create_variety/create_concrete_material、重复检查）。"""

from __future__ import annotations

import uuid

import pytest
from django.core.exceptions import ValidationError

from apps.core.models import (
    DictCategory,
    DictMaterialTexture,
    StandardReference,
    StandardStatus,
)
from apps.core.services.material import (
    create_concrete_material,
    create_variety,
    normalize_for_lineage,
    normalize_standard_family,
)

pytestmark = pytest.mark.django_db


class TestNormalizeForLineage:
    def test_strip_whitespace(self):
        assert normalize_for_lineage("  abc  ") == "abc"

    def test_lowercase(self):
        assert normalize_for_lineage("ABC") == "abc"

    def test_fullwidth_to_halfwidth(self):
        assert normalize_for_lineage("ＡＢＣ") == "abc"
        assert normalize_for_lineage("１２３") == "123"

    def test_unify_multiplication_signs(self):
        base = normalize_for_lineage("159×6")
        assert normalize_for_lineage("159x6") == base
        assert normalize_for_lineage("159*6") == base
        assert normalize_for_lineage("159Ｘ6") == base

    def test_unify_phi_signs(self):
        base = normalize_for_lineage("Φ159")
        assert normalize_for_lineage("φ159") == base
        assert normalize_for_lineage("Ø159") == base
        assert normalize_for_lineage("ø159") == base

    def test_empty_and_none(self):
        assert normalize_for_lineage("") == ""
        assert normalize_for_lineage(None) == ""

    def test_combined(self):
        assert normalize_for_lineage(" Φ１５９ × 6 ") == normalize_for_lineage("φ159×6")


class TestNormalizeStandardFamily:
    def test_strip_t_and_year(self):
        assert normalize_standard_family("GB/T 8163-2018") == "gb8163"

    def test_strip_year_only(self):
        assert normalize_standard_family("GB 1499.2-2024") == "gb1499.2"

    def test_no_year(self):
        result = normalize_standard_family("GB/T 8163")
        assert result == "gb8163"

    def test_empty(self):
        assert normalize_standard_family("") == ""
        assert normalize_standard_family(None) == ""


class TestComputeLineageGroupId:
    @pytest.fixture
    def std_2008(self):
        return StandardReference.objects.create(
            standard_family_code="GB/T 8163",
            standard_no="GB/T 8163-2008",
            standard_name="test",
            status=StandardStatus.ABOLISHED,
        )

    @pytest.fixture
    def std_2018(self):
        return StandardReference.objects.create(
            standard_family_code="GB/T 8163",
            standard_no="GB/T 8163-2018",
            standard_name="test",
            status=StandardStatus.ACTIVE,
        )

    @pytest.fixture
    def std_9711(self):
        return StandardReference.objects.create(
            standard_family_code="GB/T 9711",
            standard_no="GB/T 9711-2017",
            standard_name="test",
            status=StandardStatus.ACTIVE,
        )

    @pytest.fixture
    def texture_20(self):
        return DictMaterialTexture.objects.create(texture_name="20号")

    @pytest.fixture
    def texture_45(self):
        return DictMaterialTexture.objects.create(texture_name="45号")

    def test_same_family_different_year(self, std_2008, std_2018, texture_20):
        variety = create_variety(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")
        m1 = create_concrete_material(variety, material_texture=texture_20, standard_reference=std_2008)
        m2 = create_concrete_material(variety, material_texture=texture_20, standard_reference=std_2018)
        assert m1.lineage_group_id == m2.lineage_group_id
        assert isinstance(m1.lineage_group_id, uuid.UUID)

    def test_different_material(self, std_2018, texture_20, texture_45):
        variety = create_variety(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")
        m1 = create_concrete_material(variety, material_texture=texture_20, standard_reference=std_2018)
        m2 = create_concrete_material(variety, material_texture=texture_45, standard_reference=std_2018)
        assert m1.lineage_group_id != m2.lineage_group_id

    def test_different_spec(self, std_2018, texture_20):
        v1 = create_variety(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")
        v2 = create_variety(name="无缝钢管", spec_model="Φ108×4", base_unit="kg")
        m1 = create_concrete_material(v1, material_texture=texture_20, standard_reference=std_2018)
        m2 = create_concrete_material(v2, material_texture=texture_20, standard_reference=std_2018)
        assert m1.lineage_group_id != m2.lineage_group_id

    def test_different_family(self, std_2018, std_9711, texture_20):
        variety = create_variety(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")
        m1 = create_concrete_material(variety, material_texture=texture_20, standard_reference=std_2018)
        m2 = create_concrete_material(variety, material_texture=texture_20, standard_reference=std_9711)
        assert m1.lineage_group_id != m2.lineage_group_id

    def test_normalization_equivalence(self, std_2018, texture_20):
        from apps.core.services.material import normalize_for_lineage

        variety = create_variety(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")
        m = create_concrete_material(variety, material_texture=texture_20, standard_reference=std_2018)

        assert normalize_for_lineage("Φ159×6") == normalize_for_lineage("φ159x6")
        assert normalize_for_lineage("无缝钢管") == normalize_for_lineage(" 无缝钢管 ")
        assert m.lineage_group_id is not None


class TestCreateVariety:
    def test_basic_create(self):
        cat = DictCategory.objects.create(category_code="01", category_name="钢材")
        v = create_variety(
            name="无缝钢管",
            spec_model="Φ159×6",
            category=cat,
            base_unit="kg",
        )
        assert v.pk
        assert v.variety_code.startswith("M")
        assert len(v.variety_code) == 9

    def test_auto_increment_code(self):
        v1 = create_variety(name="A", spec_model="s1", base_unit="kg")
        v2 = create_variety(name="B", spec_model="s2", base_unit="kg")
        assert v1.variety_code != v2.variety_code
        code1_num = int(v1.variety_code[1:])
        code2_num = int(v2.variety_code[1:])
        assert code2_num == code1_num + 11

    def test_duplicate_rejected(self):
        create_variety(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")
        with pytest.raises(ValidationError, match="品种规格已存在"):
            create_variety(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")

    def test_duplicate_normalized(self):
        create_variety(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")
        with pytest.raises(ValidationError, match="品种规格已存在"):
            create_variety(name=" 无缝钢管 ", spec_model="φ159x6", base_unit="kg")


class TestCreateConcreteMaterial:
    def test_basic_create(self):
        std = StandardReference.objects.create(
            standard_family_code="GB/T 8163",
            standard_no="GB/T 8163-2018",
            standard_name="test",
            status=StandardStatus.ACTIVE,
        )
        texture = DictMaterialTexture.objects.create(texture_name="20号")
        variety = create_variety(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")
        m = create_concrete_material(
            variety=variety,
            material_texture=texture,
            standard_reference=std,
        )
        assert m.pk
        assert m.material_code.startswith(variety.variety_code + "-")
        assert m.lineage_group_id is not None
        assert isinstance(m.lineage_group_id, uuid.UUID)

    def test_concrete_code_format(self):
        variety = create_variety(name="A", spec_model="s1", base_unit="kg")
        m = create_concrete_material(variety)
        assert m.material_code == f"{variety.variety_code}-001"
        m2 = create_concrete_material(variety, material_texture=DictMaterialTexture.objects.create(texture_name="t"))
        assert m2.material_code == f"{variety.variety_code}-002"

    def test_duplicate_rejected(self):
        std = StandardReference.objects.create(
            standard_family_code="GB/T 8163",
            standard_no="GB/T 8163-2018",
            standard_name="test",
            status=StandardStatus.ACTIVE,
        )
        texture = DictMaterialTexture.objects.create(texture_name="20号")
        variety = create_variety(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")
        create_concrete_material(variety, material_texture=texture, standard_reference=std)
        from django.db import IntegrityError

        with pytest.raises(IntegrityError):
            create_concrete_material(variety, material_texture=texture, standard_reference=std)

    def test_lineage_auto_computed(self):
        std1 = StandardReference.objects.create(
            standard_family_code="GB/T 8163",
            standard_no="GB/T 8163-2008",
            standard_name="test",
            status=StandardStatus.ABOLISHED,
        )
        std2 = StandardReference.objects.create(
            standard_family_code="GB/T 8163",
            standard_no="GB/T 8163-2018",
            standard_name="test",
            status=StandardStatus.ACTIVE,
        )
        texture = DictMaterialTexture.objects.create(texture_name="20号")
        variety = create_variety(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")
        m1 = create_concrete_material(variety, material_texture=texture, standard_reference=std1)
        m2 = create_concrete_material(variety, material_texture=texture, standard_reference=std2)
        assert m1.lineage_group_id == m2.lineage_group_id

    def test_no_standard_reference(self):
        texture = DictMaterialTexture.objects.create(texture_name="混合")
        variety = create_variety(name="辅材", spec_model="杂项", base_unit="个")
        m = create_concrete_material(variety, material_texture=texture)
        assert m.pk
        assert m.lineage_group_id is not None

    def test_no_texture(self):
        variety = create_variety(name="辅材", spec_model="杂项2", base_unit="个")
        m = create_concrete_material(variety)
        assert m.pk
        assert m.material_texture is None
