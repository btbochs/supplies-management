"""测试 MaterialMaster.save() 层的 lineage 重算和重复检查。"""

from __future__ import annotations

import pytest

from apps.core.models import DictMaterialTexture, StandardReference
from apps.core.services.material import create_concrete_material, create_variety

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
def texture_20():
    return DictMaterialTexture.objects.create(texture_name="20号")


@pytest.fixture
def texture_45():
    return DictMaterialTexture.objects.create(texture_name="45号")


@pytest.fixture
def texture_q235():
    return DictMaterialTexture.objects.create(texture_name="Q235")


@pytest.fixture
def variety_a():
    return create_variety(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")


@pytest.fixture
def material_a(variety_a, texture_20, std_2008):
    return create_concrete_material(variety_a, material_texture=texture_20, standard_reference=std_2008)


class TestMaterialMasterSaveLineageRecalc:
    """测试 save() 时四要素变化触发 lineage 重算。"""

    def test_save_change_texture_recalc_lineage(self, variety_a, material_a, texture_45):
        """直接 save() 改材质，lineage 应变化。"""
        old_lineage = material_a.lineage_group_id
        material_a.material_texture = texture_45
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


class TestVarietySaveLineageRecalc:
    """测试 variety.save() 时 name/spec_model 变化触发关联物资 lineage 重算。"""

    def test_save_variety_change_spec_recalc_lineage(self, material_a):
        """修改 variety 的 spec_model，关联物资的 lineage 应变化。"""
        old_lineage = material_a.lineage_group_id
        variety = material_a.variety
        variety.spec_model = "Φ219×8"
        variety.save()
        material_a.refresh_from_db()
        assert material_a.lineage_group_id != old_lineage

    def test_save_variety_change_name_recalc_lineage(self, material_a):
        """修改 variety 的 name，关联物资的 lineage 应变化。"""
        old_lineage = material_a.lineage_group_id
        variety = material_a.variety
        variety.name = "焊接钢管"
        variety.save()
        material_a.refresh_from_db()
        assert material_a.lineage_group_id != old_lineage

    def test_save_variety_restore_spec_restore_lineage(self, material_a):
        """改 spec 再改回，lineage 应还原。"""
        original_lineage = material_a.lineage_group_id
        variety = material_a.variety
        variety.spec_model = "Φ219×8"
        variety.save()
        material_a.refresh_from_db()
        assert material_a.lineage_group_id != original_lineage

        variety.spec_model = "Φ159×6"
        variety.save()
        material_a.refresh_from_db()
        assert material_a.lineage_group_id == original_lineage


class TestMaterialMasterSaveDuplicateCheck:
    """测试 save() 时重复检查（通过 UniqueConstraint）。"""

    def test_save_duplicate_rejected(self, variety_a, texture_20, texture_q235, std_2008):
        """直接 save() 改成与另一条重复，应抛 IntegrityError。"""
        from django.db import IntegrityError

        create_concrete_material(variety_a, material_texture=texture_20, standard_reference=std_2008)
        m2 = create_concrete_material(variety_a, material_texture=texture_q235, standard_reference=std_2008)
        with pytest.raises(IntegrityError):
            m2.material_texture = texture_20
            m2.save()


class TestMaterialMasterSaveCodePreserved:
    """测试 save() 时 material_code 不变。"""

    def test_save_preserves_material_code(self, material_a, texture_45):
        """save() 不应改变 material_code。"""
        original_code = material_a.material_code
        material_a.material_texture = texture_45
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

    def test_change_family_code_multiple_materials(self, variety_a, texture_20, texture_q235, std_2008):
        """修改标准号的族编号，多条相关物资都应同步变化。"""
        m1 = create_concrete_material(variety_a, material_texture=texture_20, standard_reference=std_2008)
        m2 = create_concrete_material(variety_a, material_texture=texture_q235, standard_reference=std_2008)
        old_lineage_m1 = m1.lineage_group_id
        old_lineage_m2 = m2.lineage_group_id

        std_2008.standard_family_code = "GB/T 9711"
        std_2008.save()

        m1.refresh_from_db()
        m2.refresh_from_db()
        assert m1.lineage_group_id != old_lineage_m1
        assert m2.lineage_group_id != old_lineage_m2
