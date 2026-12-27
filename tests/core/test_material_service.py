"""T1: 物资服务函数测试（lineage 归一化、create_material、重复检查）。"""

from __future__ import annotations

import uuid

import pytest

from apps.core.exceptions import MaterialDuplicateError
from apps.core.models import StandardReference, StandardStatus
from apps.core.services.material import (
    compute_lineage_group_id,
    create_material,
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
    def test_same_family_different_year(self):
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
        id1 = compute_lineage_group_id("无缝钢管", "Φ159×6", "20号", std1)
        id2 = compute_lineage_group_id("无缝钢管", "Φ159×6", "20号", std2)
        assert id1 == id2
        assert isinstance(id1, uuid.UUID)

    def test_different_material(self):
        std = StandardReference.objects.create(
            standard_family_code="GB/T 8163",
            standard_no="GB/T 8163-2018",
            standard_name="test",
            status=StandardStatus.ACTIVE,
        )
        id1 = compute_lineage_group_id("无缝钢管", "Φ159×6", "20号", std)
        id2 = compute_lineage_group_id("无缝钢管", "Φ159×6", "45号", std)
        assert id1 != id2

    def test_different_spec(self):
        std = StandardReference.objects.create(
            standard_family_code="GB/T 8163",
            standard_no="GB/T 8163-2018",
            standard_name="test",
            status=StandardStatus.ACTIVE,
        )
        id1 = compute_lineage_group_id("无缝钢管", "Φ159×6", "20号", std)
        id2 = compute_lineage_group_id("无缝钢管", "Φ108×4", "20号", std)
        assert id1 != id2

    def test_different_family(self):
        std1 = StandardReference.objects.create(
            standard_family_code="GB/T 8163",
            standard_no="GB/T 8163-2018",
            standard_name="test",
            status=StandardStatus.ACTIVE,
        )
        std2 = StandardReference.objects.create(
            standard_family_code="GB/T 9711",
            standard_no="GB/T 9711-2017",
            standard_name="test",
            status=StandardStatus.ACTIVE,
        )
        id1 = compute_lineage_group_id("无缝钢管", "Φ159×6", "20号", std1)
        id2 = compute_lineage_group_id("无缝钢管", "Φ159×6", "20号", std2)
        assert id1 != id2

    def test_normalization_equivalence(self):
        std = StandardReference.objects.create(
            standard_family_code="GB/T 8163",
            standard_no="GB/T 8163-2018",
            standard_name="test",
            status=StandardStatus.ACTIVE,
        )
        id1 = compute_lineage_group_id("无缝钢管", "Φ159×6", "20号", std)
        id2 = compute_lineage_group_id("无缝钢管", "φ159x6", "20号", std)
        assert id1 == id2


class TestCreateMaterial:
    def test_basic_create(self):
        std = StandardReference.objects.create(
            standard_family_code="GB/T 8163",
            standard_no="GB/T 8163-2018",
            standard_name="test",
            status=StandardStatus.ACTIVE,
        )
        cat = __import__("apps.core.models", fromlist=["DictCategory"]).DictCategory.objects.create(
            category_code="01", category_name="钢材"
        )
        m = create_material(
            name="无缝钢管",
            spec_model="Φ159×6",
            material_texture="20号",
            standard_reference=std,
            category=cat,
            base_unit="kg",
        )
        assert m.pk
        assert m.material_code.startswith("M")
        assert len(m.material_code) == 9
        assert m.lineage_group_id is not None
        assert isinstance(m.lineage_group_id, uuid.UUID)

    def test_auto_increment_code(self):
        m1 = create_material(name="A", spec_model="s1", material_texture="t", base_unit="kg")
        m2 = create_material(name="B", spec_model="s2", material_texture="t", base_unit="kg")
        assert m1.material_code != m2.material_code
        code1_num = int(m1.material_code[1:])
        code2_num = int(m2.material_code[1:])
        assert code2_num == code1_num + 11

    def test_duplicate_rejected(self):
        std = StandardReference.objects.create(
            standard_family_code="GB/T 8163",
            standard_no="GB/T 8163-2018",
            standard_name="test",
            status=StandardStatus.ACTIVE,
        )
        create_material(
            name="无缝钢管",
            spec_model="Φ159×6",
            material_texture="20号",
            standard_reference=std,
            base_unit="kg",
        )
        with pytest.raises(MaterialDuplicateError):
            create_material(
                name="无缝钢管",
                spec_model="Φ159×6",
                material_texture="20号",
                standard_reference=std,
                base_unit="kg",
            )

    def test_duplicate_normalized(self):
        std = StandardReference.objects.create(
            standard_family_code="GB/T 8163",
            standard_no="GB/T 8163-2018",
            standard_name="test",
            status=StandardStatus.ACTIVE,
        )
        create_material(
            name="无缝钢管",
            spec_model="Φ159×6",
            material_texture="20号",
            standard_reference=std,
            base_unit="kg",
        )
        with pytest.raises(MaterialDuplicateError):
            create_material(
                name=" 无缝钢管 ",
                spec_model="φ159x6",
                material_texture="20号",
                standard_reference=std,
                base_unit="kg",
            )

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
        m1 = create_material(
            name="无缝钢管", spec_model="Φ159×6", material_texture="20号", standard_reference=std1, base_unit="kg"
        )
        m2 = create_material(
            name="无缝钢管", spec_model="Φ159×6", material_texture="20号", standard_reference=std2, base_unit="kg"
        )
        assert m1.lineage_group_id == m2.lineage_group_id

    def test_no_standard_reference(self):
        m = create_material(name="辅材", spec_model="杂项", material_texture="混合", base_unit="个")
        assert m.pk
        assert m.lineage_group_id is not None
