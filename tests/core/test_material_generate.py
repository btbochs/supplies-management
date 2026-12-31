"""T5d 第 2、6 条：从品种生成具体物资（服务函数 + JSON 接口 + 权限）。"""

from __future__ import annotations

import json

import pytest
from django.contrib.auth.models import Group, User
from django.core.exceptions import ValidationError
from django.test import Client
from django.urls import reverse

from apps.core.models import (
    DictMaterialTexture,
    DictPressureGrade,
    MaterialMaster,
    MaterialStatus,
    MaterialVarietyAlias,
    StandardReference,
    StandardStatus,
)
from apps.core.services.material import (
    create_concrete_material,
    create_variety,
    get_or_create_concrete_material,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def variety(db):
    return create_variety(name="无缝钢管", spec_model="Φ159×6", base_unit="米")


@pytest.fixture
def texture(db):
    return DictMaterialTexture.objects.create(texture_name="20")


@pytest.fixture
def grade(db):
    return DictPressureGrade.objects.create(system="PN", grade="16")


@pytest.fixture
def standard(db):
    return StandardReference.objects.create(
        standard_family_code="GB 8163",
        standard_no="GB/T 8163-2018",
        standard_name="输送流体用无缝钢管",
        status=StandardStatus.ACTIVE,
    )


def _make_user(username, group_name=None, superuser=False):
    if superuser:
        return User.objects.create_superuser(username=username, password="x", email=f"{username}@e.com")
    user = User.objects.create_user(username=username, password="x", is_staff=True)
    if group_name:
        user.groups.add(Group.objects.get(name=group_name))
    return user


@pytest.fixture
def planner(db):
    return _make_user("gen_planner", "计划员")


@pytest.fixture
def info_admin(db):
    return _make_user("gen_info", "信息管理员")


@pytest.fixture
def keeper(db):
    return _make_user("gen_keeper", "仓库管理员")


@pytest.fixture
def manager(db):
    return _make_user("gen_manager", "部门主管")


@pytest.fixture
def superuser(db):
    return _make_user("gen_super", superuser=True)


class TestGetOrCreateConcreteMaterial:
    def test_creates_new(self, variety, texture):
        material, created = get_or_create_concrete_material(variety, texture)
        assert created is True
        assert material.pk is not None
        assert material.material_code.startswith(variety.variety_code + "-")

    def test_existing_returns_same_not_recreated(self, variety, texture, grade, standard):
        m1, created1 = get_or_create_concrete_material(variety, texture, grade, standard)
        m2, created2 = get_or_create_concrete_material(variety, texture, grade, standard)
        assert created1 is True
        assert created2 is False
        assert m1.pk == m2.pk
        assert MaterialMaster.objects.filter(variety=variety).count() == 1

    def test_all_empty_combo(self, variety):
        material, created = get_or_create_concrete_material(variety)
        assert created is True
        assert material.material_texture is None
        again, created2 = get_or_create_concrete_material(variety)
        assert created2 is False
        assert again.pk == material.pk

    def test_different_grade_is_new(self, variety, texture, standard):
        g16 = DictPressureGrade.objects.create(system="PN", grade="16")
        g25 = DictPressureGrade.objects.create(system="PN", grade="25")
        m16, _ = get_or_create_concrete_material(variety, texture, g16, standard)
        m25, created = get_or_create_concrete_material(variety, texture, g25, standard)
        assert created is True
        assert m16.pk != m25.pk

    def test_disabled_combo_raises_not_recreated(self, variety, texture):
        material = create_concrete_material(variety, texture)
        material.status = MaterialStatus.DISABLED
        material.save()
        before = MaterialMaster.objects.filter(variety=variety).count()
        with pytest.raises(ValidationError) as exc:
            get_or_create_concrete_material(variety, texture)
        assert "该物资已停用" in str(exc.value)
        assert MaterialMaster.objects.filter(variety=variety).count() == before

    def test_disabled_variety_raises(self, texture):
        v = create_variety(name="停用品种", spec_model="X", base_unit="个", status=MaterialStatus.DISABLED)
        with pytest.raises(ValidationError) as exc:
            get_or_create_concrete_material(v, texture)
        assert "品种已停用" in str(exc.value)


class TestVarietySearchApi:
    def test_planner_ok(self, planner, variety):
        MaterialVarietyAlias.objects.create(name="无缝钢管", alias_name="无缝管")
        client = Client()
        client.force_login(planner)
        resp = client.get(reverse("variety_search_api") + "?q=无缝管")
        assert resp.status_code == 200
        results = resp.json()["results"]
        assert any(r["id"] == variety.pk for r in results)

    def test_info_admin_ok(self, info_admin, variety):
        client = Client()
        client.force_login(info_admin)
        assert client.get(reverse("variety_search_api") + "?q=159").status_code == 200

    def test_superuser_ok(self, superuser, variety):
        client = Client()
        client.force_login(superuser)
        assert client.get(reverse("variety_search_api") + "?q=159").status_code == 200

    def test_keeper_forbidden(self, keeper, variety):
        client = Client()
        client.force_login(keeper)
        assert client.get(reverse("variety_search_api") + "?q=159").status_code == 403

    def test_manager_forbidden(self, manager, variety):
        client = Client()
        client.force_login(manager)
        assert client.get(reverse("variety_search_api") + "?q=159").status_code == 403

    def test_disabled_variety_not_returned(self, planner):
        create_variety(name="停用钢管", spec_model="Z", base_unit="个", status=MaterialStatus.DISABLED)
        client = Client()
        client.force_login(planner)
        results = client.get(reverse("variety_search_api") + "?q=停用钢管").json()["results"]
        assert results == []


class TestGenerateOptionsApi:
    def test_returns_active_dicts(self, planner, texture, grade, standard):
        DictMaterialTexture.objects.create(texture_name="停用材质", is_active=False)
        client = Client()
        client.force_login(planner)
        data = client.get(reverse("generate_options_api")).json()
        assert any(t["name"] == "20" for t in data["textures"])
        assert all(t["name"] != "停用材质" for t in data["textures"])
        assert any(g["display"] == "PN 16" for g in data["grades"])
        assert any(s["standard_no"] == "GB/T 8163-2018" for s in data["standards"])

    def test_keeper_forbidden(self, keeper):
        client = Client()
        client.force_login(keeper)
        assert client.get(reverse("generate_options_api")).status_code == 403


class TestGenerateFromVarietyApi:
    def _post(self, user, payload):
        client = Client()
        client.force_login(user)
        return client.post(
            reverse("generate_from_variety_api"),
            data=json.dumps(payload),
            content_type="application/json",
        )

    def test_planner_creates(self, planner, variety, texture, grade, standard):
        resp = self._post(
            planner,
            {
                "variety_id": variety.pk,
                "material_texture_id": texture.pk,
                "pressure_grade_id": grade.pk,
                "standard_reference_id": standard.pk,
            },
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is True
        assert body["created"] is True
        assert body["material"]["unit"] == "米"
        assert MaterialMaster.objects.filter(pk=body["material"]["id"]).exists()

    def test_existing_combo_returns_same(self, planner, variety, texture):
        payload = {"variety_id": variety.pk, "material_texture_id": texture.pk}
        first = self._post(planner, payload).json()
        second = self._post(planner, payload).json()
        assert first["created"] is True
        assert second["created"] is False
        assert first["material"]["id"] == second["material"]["id"]
        assert MaterialMaster.objects.filter(variety=variety).count() == 1

    def test_disabled_combo_message(self, planner, variety, texture):
        m = create_concrete_material(variety, texture)
        m.status = MaterialStatus.DISABLED
        m.save()
        resp = self._post(planner, {"variety_id": variety.pk, "material_texture_id": texture.pk})
        assert resp.status_code == 400
        assert "该物资已停用" in resp.json()["error"]

    def test_missing_variety(self, planner, texture):
        resp = self._post(planner, {"material_texture_id": texture.pk})
        assert resp.status_code == 400
        assert "品种" in resp.json()["error"]

    def test_keeper_forbidden(self, keeper, variety):
        resp = self._post(keeper, {"variety_id": variety.pk})
        assert resp.status_code == 403

    def test_manager_forbidden(self, manager, variety):
        resp = self._post(manager, {"variety_id": variety.pk})
        assert resp.status_code == 403

    def test_info_admin_allowed(self, info_admin, variety):
        resp = self._post(info_admin, {"variety_id": variety.pk})
        assert resp.status_code == 200
        assert resp.json()["ok"] is True

    def test_invalid_json(self, planner):
        client = Client()
        client.force_login(planner)
        resp = client.post(reverse("generate_from_variety_api"), data="{not json", content_type="application/json")
        assert resp.status_code == 400
