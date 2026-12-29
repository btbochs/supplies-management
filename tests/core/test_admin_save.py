"""测试后台表单提交时的 lineage 重算和重复检查。"""

from __future__ import annotations

import pytest
from django.contrib.admin.sites import AdminSite
from django.contrib.auth import get_user_model
from django.test import RequestFactory

from apps.core.admin import MaterialVarietyAdmin
from apps.core.models import DictMaterialTexture, MaterialMaster, MaterialVariety, StandardReference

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
def variety_a():
    return MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")


@pytest.fixture
def material_a(std_2008, variety_a):
    texture = DictMaterialTexture.objects.create(texture_name="20号")
    return MaterialMaster.objects.create(variety=variety_a, material_texture=texture, standard_reference=std_2008)


class TestAdminFormLineageRecalc:
    """测试后台表单提交时 lineage 重算。"""

    def test_admin_change_spec_recalc_lineage(self, admin_user, rf, material_a, variety_a):
        old_lineage = material_a.lineage_group_id

        site = AdminSite()
        admin = MaterialVarietyAdmin(MaterialVariety, site)

        request = rf.post(f"/admin/core/materialvariety/{variety_a.pk}/change/")
        request.user = admin_user

        form_data = {
            "name": "无缝钢管",
            "spec_model": "Φ219×8",
            "base_unit": "kg",
            "site_unit": "",
            "default_is_pressure_pipe": False,
            "status": "active",
            "remark": "",
            "aliases-TOTAL_FORMS": "0",
            "aliases-INITIAL_FORMS": "0",
            "unit_conversions-TOTAL_FORMS": "0",
            "unit_conversions-INITIAL_FORMS": "0",
        }

        form = admin.get_form(request, obj=variety_a)(data=form_data, instance=variety_a)
        assert form.is_valid(), form.errors
        admin.save_model(request, variety_a, form, change=True)

        material_a.refresh_from_db()
        assert material_a.lineage_group_id != old_lineage

    def test_admin_restore_spec_restore_lineage(self, admin_user, rf, material_a, variety_a):
        original_lineage = material_a.lineage_group_id

        site = AdminSite()
        admin = MaterialVarietyAdmin(MaterialVariety, site)

        request = rf.post(f"/admin/core/materialvariety/{variety_a.pk}/change/")
        request.user = admin_user

        form_data = {
            "name": "无缝钢管",
            "spec_model": "Φ219×8",
            "base_unit": "kg",
            "site_unit": "",
            "default_is_pressure_pipe": False,
            "status": "active",
            "remark": "",
            "aliases-TOTAL_FORMS": "0",
            "aliases-INITIAL_FORMS": "0",
            "unit_conversions-TOTAL_FORMS": "0",
            "unit_conversions-INITIAL_FORMS": "0",
        }

        form = admin.get_form(request, obj=variety_a)(data=form_data, instance=variety_a)
        assert form.is_valid(), form.errors
        admin.save_model(request, variety_a, form, change=True)

        material_a.refresh_from_db()
        assert material_a.lineage_group_id != original_lineage

        form_data["spec_model"] = "Φ159×6"
        form = admin.get_form(request, obj=variety_a)(data=form_data, instance=variety_a)
        assert form.is_valid(), form.errors
        admin.save_model(request, variety_a, form, change=True)

        material_a.refresh_from_db()
        assert material_a.lineage_group_id == original_lineage


class TestAdminFormDuplicateCheck:
    """测试后台表单提交时重复检查。"""

    def test_admin_change_to_duplicate_rejected(self, admin_user, rf, variety_a):
        MaterialVariety.objects.create(name="焊接钢管", spec_model="Φ219×8", base_unit="kg")

        site = AdminSite()
        admin = MaterialVarietyAdmin(MaterialVariety, site)

        request = rf.post(f"/admin/core/materialvariety/{variety_a.pk}/change/")
        request.user = admin_user

        form_data = {
            "name": "焊接钢管",
            "spec_model": "Φ219×8",
            "base_unit": "kg",
            "site_unit": "",
            "default_is_pressure_pipe": False,
            "status": "active",
            "remark": "",
            "aliases-TOTAL_FORMS": "0",
            "aliases-INITIAL_FORMS": "0",
            "unit_conversions-TOTAL_FORMS": "0",
            "unit_conversions-INITIAL_FORMS": "0",
        }

        form = admin.get_form(request, obj=variety_a)(data=form_data, instance=variety_a)
        assert not form.is_valid()

    def test_admin_change_to_normalized_duplicate_rejected(self, admin_user, rf, variety_a):
        from django.core.exceptions import ValidationError

        MaterialVariety.objects.create(name="焊接钢管", spec_model="Φ219×8", base_unit="kg")

        site = AdminSite()
        admin = MaterialVarietyAdmin(MaterialVariety, site)

        request = rf.post(f"/admin/core/materialvariety/{variety_a.pk}/change/")
        request.user = admin_user

        form_data = {
            "name": " 焊接钢管 ",
            "spec_model": "φ219x8",
            "base_unit": "kg",
            "site_unit": "",
            "default_is_pressure_pipe": False,
            "status": "active",
            "remark": "",
            "aliases-TOTAL_FORMS": "0",
            "aliases-INITIAL_FORMS": "0",
            "unit_conversions-TOTAL_FORMS": "0",
            "unit_conversions-INITIAL_FORMS": "0",
        }

        form = admin.get_form(request, obj=variety_a)(data=form_data, instance=variety_a)
        assert form.is_valid()
        with pytest.raises(ValidationError):
            admin.save_model(request, variety_a, form, change=True)
