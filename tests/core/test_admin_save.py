"""测试后台表单提交时的 lineage 重算和重复检查。"""

from __future__ import annotations

import pytest
from django.contrib.admin.sites import AdminSite
from django.contrib.auth import get_user_model
from django.test import RequestFactory

from apps.core.admin import MaterialMasterAdmin
from apps.core.models import MaterialMaster, StandardReference

pytestmark = pytest.mark.django_db

User = get_user_model()


@pytest.fixture
def admin_user():
    return User.objects.create_superuser(username="admin", password="admin", email="admin@test.com")


@pytest.fixture
def rf():
    return RequestFactory()


@pytest.fixture
def std_2008():
    return StandardReference.objects.create(
        standard_no="GB/T 8163-2008",
        standard_family_code="GB/T 8163",
        standard_name="流体输送用无缝钢管",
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


class TestAdminFormLineageRecalc:
    """测试后台表单提交时 lineage 重算。"""

    def test_admin_change_spec_recalc_lineage(self, admin_user, rf, material_a, std_2008):
        """通过后台表单改规格，lineage 应变化。"""
        old_lineage = material_a.lineage_group_id

        site = AdminSite()
        admin = MaterialMasterAdmin(MaterialMaster, site)

        request = rf.post(f"/admin/core/materialmaster/{material_a.pk}/change/")
        request.user = admin_user

        form_data = {
            "material_code": material_a.material_code,
            "name": "无缝钢管",
            "spec_model": "Φ219×8",  # 改规格
            "material_texture": "20号",
            "standard_reference": std_2008.pk,
            "base_unit": "kg",
            "site_unit": "",
            "has_theoretical_weight": False,
            "default_is_pressure_pipe": False,
            "status": "active",
            "remark": "",
            "aliases-TOTAL_FORMS": "0",
            "aliases-INITIAL_FORMS": "0",
            "unit_conversions-TOTAL_FORMS": "0",
            "unit_conversions-INITIAL_FORMS": "0",
        }

        form = admin.get_form(request, obj=material_a)(data=form_data, instance=material_a)
        assert form.is_valid(), form.errors
        admin.save_model(request, material_a, form, change=True)

        material_a.refresh_from_db()
        assert material_a.lineage_group_id != old_lineage

    def test_admin_restore_spec_restore_lineage(self, admin_user, rf, material_a, std_2008):
        """通过后台表单改规格再改回，lineage 应还原。"""
        original_lineage = material_a.lineage_group_id

        site = AdminSite()
        admin = MaterialMasterAdmin(MaterialMaster, site)

        # 第一次改规格
        request = rf.post(f"/admin/core/materialmaster/{material_a.pk}/change/")
        request.user = admin_user

        form_data = {
            "material_code": material_a.material_code,
            "name": "无缝钢管",
            "spec_model": "Φ219×8",
            "material_texture": "20号",
            "standard_reference": std_2008.pk,
            "base_unit": "kg",
            "site_unit": "",
            "has_theoretical_weight": False,
            "default_is_pressure_pipe": False,
            "status": "active",
            "remark": "",
            "aliases-TOTAL_FORMS": "0",
            "aliases-INITIAL_FORMS": "0",
            "unit_conversions-TOTAL_FORMS": "0",
            "unit_conversions-INITIAL_FORMS": "0",
        }

        form = admin.get_form(request, obj=material_a)(data=form_data, instance=material_a)
        assert form.is_valid(), form.errors
        admin.save_model(request, material_a, form, change=True)

        material_a.refresh_from_db()
        assert material_a.lineage_group_id != original_lineage

        # 第二次改回原规格
        form_data["spec_model"] = "Φ159×6"
        form = admin.get_form(request, obj=material_a)(data=form_data, instance=material_a)
        assert form.is_valid(), form.errors
        admin.save_model(request, material_a, form, change=True)

        material_a.refresh_from_db()
        assert material_a.lineage_group_id == original_lineage


class TestAdminFormDuplicateCheck:
    """测试后台表单提交时重复检查。"""

    def test_admin_change_to_duplicate_rejected(self, admin_user, rf, material_a, std_2008):
        """通过后台表单改成与另一条规范化后重复，应被拒绝。"""
        # 创建另一条物资
        MaterialMaster.objects.create(
            material_code="M000002",
            name="焊接钢管",
            spec_model="Φ219×8",
            material_texture="Q235",
            standard_reference=std_2008,
            base_unit="kg",
        )

        site = AdminSite()
        admin = MaterialMasterAdmin(MaterialMaster, site)

        request = rf.post(f"/admin/core/materialmaster/{material_a.pk}/change/")
        request.user = admin_user

        # 尝试把 material_a 改成与 m2 重复
        form_data = {
            "material_code": material_a.material_code,
            "name": "焊接钢管",  # 改成与 m2 相同
            "spec_model": "Φ219×8",
            "material_texture": "Q235",
            "standard_reference": std_2008.pk,
            "base_unit": "kg",
            "site_unit": "",
            "has_theoretical_weight": False,
            "default_is_pressure_pipe": False,
            "status": "active",
            "remark": "",
            "aliases-TOTAL_FORMS": "0",
            "aliases-INITIAL_FORMS": "0",
            "unit_conversions-TOTAL_FORMS": "0",
            "unit_conversions-INITIAL_FORMS": "0",
        }

        form = admin.get_form(request, obj=material_a)(data=form_data, instance=material_a)
        # 表单验证应该失败
        assert not form.is_valid()
        assert "__all__" in form.errors or "name" in form.errors

    def test_admin_change_to_normalized_duplicate_rejected(self, admin_user, rf, material_a, std_2008):
        """通过后台表单改成与另一条规范化后重复（如空格、符号差异），应被拒绝。"""
        # 创建另一条物资（四要素不同，可以创建成功）
        MaterialMaster.objects.create(
            material_code="M000002",
            name="焊接钢管",
            spec_model="Φ219×8",
            material_texture="Q235",
            standard_reference=std_2008,
            base_unit="kg",
        )

        site = AdminSite()
        admin = MaterialMasterAdmin(MaterialMaster, site)

        request = rf.post(f"/admin/core/materialmaster/{material_a.pk}/change/")
        request.user = admin_user

        # 尝试把 material_a 改成与 m2 规范化后重复（符号不同但规范化后相同）
        form_data = {
            "material_code": material_a.material_code,
            "name": " 焊接钢管 ",
            "spec_model": "φ219x8",
            "material_texture": "Q235",
            "standard_reference": std_2008.pk,
            "base_unit": "kg",
            "site_unit": "",
            "has_theoretical_weight": False,
            "default_is_pressure_pipe": False,
            "status": "active",
            "remark": "",
            "aliases-TOTAL_FORMS": "0",
            "aliases-INITIAL_FORMS": "0",
            "unit_conversions-TOTAL_FORMS": "0",
            "unit_conversions-INITIAL_FORMS": "0",
        }

        form = admin.get_form(request, obj=material_a)(data=form_data, instance=material_a)
        # 表单验证应该失败
        assert not form.is_valid()
        assert "__all__" in form.errors or "name" in form.errors
