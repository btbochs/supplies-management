"""测试 MaterialMaster.save() 层的 lineage 重算和重复检查。"""

from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError

from apps.core.models import MaterialMaster, StandardReference

pytestmark = pytest.mark.django_db


@pytest.fixture
def std_2008():
    return StandardReference.objects.create(
        standard_no="GB/T 8163-2008",
        standard_family_code="GB/T 8163",
        standard_name="流体输送用无缝钢管",
    )


@pytest.fixture
def std_2018():
    return StandardReference.objects.create(
        standard_no="GB/T 9711-2017",
        standard_family_code="GB/T 9711",
        standard_name="石油天然气工业管线输送系统用钢管",
    )


@pytest.fixture
def material_a(std_2008):
    return MaterialMaster.objects.create(
        material_code="M000001",
        name="无缝钢管",
        spec_model="Φ159×6",
        material_texture="20号",
        standard_reference=std_2008,
        base_unit="kg",
    )


class TestMaterialMasterSaveLineageRecalc:
    """测试 save() 时四要素变化触发 lineage 重算。"""

    def test_save_change_spec_recalc_lineage(self, material_a):
        """直接 save() 改规格，lineage 应变化。"""
        old_lineage = material_a.lineage_group_id
        material_a.spec_model = "Φ219×8"
        material_a.save()
        material_a.refresh_from_db()
        assert material_a.lineage_group_id != old_lineage

    def test_save_change_texture_recalc_lineage(self, material_a):
        """直接 save() 改材质，lineage 应变化。"""
        old_lineage = material_a.lineage_group_id
        material_a.material_texture = "45号"
        material_a.save()
        material_a.refresh_from_db()
        assert material_a.lineage_group_id != old_lineage

    def test_save_change_name_recalc_lineage(self, material_a):
        """直接 save() 改名称，lineage 应变化。"""
        old_lineage = material_a.lineage_group_id
        material_a.name = "焊接钢管"
        material_a.save()
        material_a.refresh_from_db()
        assert material_a.lineage_group_id != old_lineage

    def test_save_change_standard_recalc_lineage(self, material_a, std_2018):
        """直接 save() 改标准号，lineage 应变化。"""
        old_lineage = material_a.lineage_group_id
        material_a.standard_reference = std_2018
        material_a.save()
        material_a.refresh_from_db()
        assert material_a.lineage_group_id != old_lineage

    def test_save_restore_spec_restore_lineage(self, material_a):
        """改规格再改回，lineage 应还原。"""
        original_lineage = material_a.lineage_group_id
        material_a.spec_model = "Φ219×8"
        material_a.save()
        material_a.refresh_from_db()
        assert material_a.lineage_group_id != original_lineage

        material_a.spec_model = "Φ159×6"
        material_a.save()
        material_a.refresh_from_db()
        assert material_a.lineage_group_id == original_lineage


class TestMaterialMasterSaveDuplicateCheck:
    """测试 save() 时重复检查。"""

    def test_save_duplicate_normalized_rejected(self, material_a, std_2008):
        """直接 save() 改成与另一条规范化后重复，应抛 ValidationError。"""
        # 创建另一条物资（四要素不同，可以创建成功）
        MaterialMaster.objects.create(
            material_code="M000002",
            name="焊接钢管",
            spec_model="Φ219×8",
            material_texture="Q235",
            standard_reference=std_2008,
            base_unit="kg",
        )
        # 现在尝试把 material_a 改成与 m2 规范化后重复（符号不同但规范化后相同）
        with pytest.raises(ValidationError, match="物资已存在"):
            material_a.name = " 焊接钢管 "
            material_a.spec_model = "φ219x8"
            material_a.material_texture = "Q235"
            material_a.save()

    def test_save_duplicate_exact_rejected(self, material_a, std_2008):
        """直接 save() 改成完全重复，应抛 ValidationError。"""
        MaterialMaster.objects.create(
            material_code="M000002",
            name="焊接钢管",
            spec_model="Φ219×8",
            material_texture="Q235",
            standard_reference=std_2008,
            base_unit="kg",
        )
        with pytest.raises(ValidationError, match="物资已存在"):
            material_a.name = "焊接钢管"
            material_a.spec_model = "Φ219×8"
            material_a.material_texture = "Q235"
            material_a.save()


class TestMaterialMasterSaveCodePreserved:
    """测试 save() 时 material_code 不变。"""

    def test_save_preserves_material_code(self, material_a):
        """save() 不应改变 material_code。"""
        original_code = material_a.material_code
        material_a.name = "焊接钢管"
        material_a.save()
        material_a.refresh_from_db()
        assert material_a.material_code == original_code


class TestStandardReferenceCascade:
    """测试 StandardReference.save() 级联更新物资 lineage。"""

    def test_change_family_code_cascade_update(self, material_a, std_2008):
        """修改标准号的族编号，相关物资的 lineage 应同步变化。"""
        old_lineage = material_a.lineage_group_id
        std_2008.standard_family_code = "GB/T 9711"
        std_2008.save()
        material_a.refresh_from_db()
        assert material_a.lineage_group_id != old_lineage

    def test_change_family_code_multiple_materials(self, std_2008):
        """修改标准号的族编号，多条相关物资都应同步变化。"""
        m1 = MaterialMaster.objects.create(
            material_code="M000001",
            name="无缝钢管",
            spec_model="Φ159×6",
            material_texture="20号",
            standard_reference=std_2008,
            base_unit="kg",
        )
        m2 = MaterialMaster.objects.create(
            material_code="M000002",
            name="无缝钢管",
            spec_model="Φ219×8",
            material_texture="20号",
            standard_reference=std_2008,
            base_unit="kg",
        )
        old_lineage_m1 = m1.lineage_group_id
        old_lineage_m2 = m2.lineage_group_id

        std_2008.standard_family_code = "GB/T 9711"
        std_2008.save()

        m1.refresh_from_db()
        m2.refresh_from_db()
        assert m1.lineage_group_id != old_lineage_m1
        assert m2.lineage_group_id != old_lineage_m2
