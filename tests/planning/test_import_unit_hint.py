"""T4-4b2: import_unit_hint 视图测试。"""

from __future__ import annotations

import pytest
from django.contrib.auth.models import Group, User
from django.test import Client

from apps.core.models import (
    MaterialMaster,
    MaterialStatus,
    StandardReference,
    StandardStatus,
)


@pytest.fixture
def uh_std(db):
    return StandardReference.objects.create(
        standard_family_code="GB 8163",
        standard_no="GB/T 8163-2018",
        standard_name="输送流体用无缝钢管",
        status=StandardStatus.ACTIVE,
    )


@pytest.fixture
def uh_material(uh_std):
    from apps.core.models import DictMaterialTexture, MaterialVariety

    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    m = MaterialMaster(variety=variety, material_texture=texture, standard_reference=uh_std)
    m.save()
    return m


@pytest.fixture
def uh_material_inactive(uh_std):
    from apps.core.models import DictMaterialTexture, MaterialVariety

    variety = MaterialVariety.objects.create(
        name="停用的钢管", spec_model="Φ219×8", base_unit="kg", status=MaterialStatus.DISABLED
    )
    texture = DictMaterialTexture.objects.create(texture_name="20_inactive")
    m = MaterialMaster(
        variety=variety, material_texture=texture, standard_reference=uh_std, status=MaterialStatus.DISABLED
    )
    m.save()
    return m


@pytest.fixture
def uh_planner(db):
    user = User.objects.create_user(username="uh_planner", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="计划员"))
    return user


@pytest.fixture
def uh_info_admin(db):
    user = User.objects.create_user(username="uh_info", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="信息管理员"))
    return user


@pytest.fixture
def uh_keeper(db):
    user = User.objects.create_user(username="uh_keeper", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="仓库管理员"))
    return user


@pytest.mark.django_db
class TestImportUnitHintView:
    """import_unit_hint 接口权限和参数测试。"""

    def test_unauthenticated_redirects(self):
        client = Client()
        resp = client.get("/planning/api/import-unit-hint/")
        assert resp.status_code == 302
        assert "login" in resp.url

    def test_keeper_403(self, uh_keeper, uh_material):
        client = Client()
        client.force_login(uh_keeper)
        resp = client.get(f"/planning/api/import-unit-hint/?material_id={uh_material.pk}&excel_unit=米&excel_qty=100")
        assert resp.status_code == 403

    def test_planner_200(self, uh_planner, uh_material):
        client = Client()
        client.force_login(uh_planner)
        resp = client.get(f"/planning/api/import-unit-hint/?material_id={uh_material.pk}&excel_unit=米&excel_qty=100")
        assert resp.status_code == 200
        data = resp.json()
        assert data["registered_unit"] == "kg"
        assert data["needs_qty_confirm"] is True

    def test_info_admin_200(self, uh_info_admin, uh_material):
        client = Client()
        client.force_login(uh_info_admin)
        resp = client.get(f"/planning/api/import-unit-hint/?material_id={uh_material.pk}&excel_unit=米&excel_qty=100")
        assert resp.status_code == 200

    def test_material_not_found_404(self, uh_planner):
        client = Client()
        client.force_login(uh_planner)
        resp = client.get("/planning/api/import-unit-hint/?material_id=999999&excel_unit=米&excel_qty=100")
        assert resp.status_code == 404

    def test_material_inactive_404(self, uh_planner, uh_material_inactive):
        client = Client()
        client.force_login(uh_planner)
        resp = client.get(
            f"/planning/api/import-unit-hint/?material_id={uh_material_inactive.pk}&excel_unit=米&excel_qty=100"
        )
        assert resp.status_code == 404

    def test_non_numeric_qty_400(self, uh_planner, uh_material):
        client = Client()
        client.force_login(uh_planner)
        resp = client.get(f"/planning/api/import-unit-hint/?material_id={uh_material.pk}&excel_unit=米&excel_qty=abc")
        assert resp.status_code == 400
        data = resp.json()
        assert "数字" in data["error"]

    def test_missing_material_id_400(self, uh_planner):
        client = Client()
        client.force_login(uh_planner)
        resp = client.get("/planning/api/import-unit-hint/?excel_unit=米&excel_qty=100")
        assert resp.status_code == 400

    def test_unit_consistent_no_confirm(self, uh_planner, uh_material):
        client = Client()
        client.force_login(uh_planner)
        resp = client.get(f"/planning/api/import-unit-hint/?material_id={uh_material.pk}&excel_unit=千克&excel_qty=5")
        assert resp.status_code == 200
        data = resp.json()
        assert data["needs_qty_confirm"] is False

    def test_empty_qty_no_confirm(self, uh_planner, uh_material):
        client = Client()
        client.force_login(uh_planner)
        resp = client.get(f"/planning/api/import-unit-hint/?material_id={uh_material.pk}&excel_unit=米&excel_qty=")
        assert resp.status_code == 200
        data = resp.json()
        assert data["needs_qty_confirm"] is False
