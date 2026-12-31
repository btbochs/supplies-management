"""单位换算后台入口测试（T5d 代理模型）。

- 后台首页恢复"单位换算"入口；
- 列表显示品种编码、品名、规格型号、现场单位→基本单位、默认理论重量、状态；
- 计划员可修改换算字段（现场单位、基本单位、默认理论重量），改后折算建议随之变化；
- 品名、规格、状态在该页面只读；不提供新增、删除入口；
- 信息管理员、仓库管理员、部门主管只读。
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.contrib.auth.models import Group, User
from django.urls import reverse

from apps.core.models import (
    DictMaterialTexture,
    MaterialMaster,
    MaterialVariety,
    StandardReference,
)
from apps.core.services.units import compute_conversion_hint

pytestmark = pytest.mark.django_db


@pytest.fixture
def variety(db):
    return MaterialVariety.objects.create(
        name="无缝钢管",
        spec_model="Φ159×6",
        base_unit="kg",
        site_unit="米",
        default_theoretical_weight=Decimal("22.6379"),
    )


@pytest.fixture
def material(variety):
    std = StandardReference.objects.create(
        standard_no="GB/T 8163-2018",
        standard_family_code="GB 8163",
        standard_name="输送流体用无缝钢管",
    )
    texture = DictMaterialTexture.objects.create(texture_name="20")
    m = MaterialMaster(variety=variety, material_texture=texture, standard_reference=std)
    m.save()
    return m


def _staff(username: str, group_name: str) -> User:
    user = User.objects.create_user(username=username, password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name=group_name))
    return user


@pytest.fixture
def planner(db):
    return _staff("uc_planner", "计划员")


class TestUnitConversionEntry:
    def test_admin_index_shows_entry(self, client, planner):
        client.force_login(planner)
        resp = client.get(reverse("admin:index"))
        assert resp.status_code == 200
        html = resp.content.decode()
        assert "单位换算" in html
        assert reverse("admin:core_unitconversion_changelist") in html

    def test_changelist_shows_conversion_columns(self, client, planner, variety):
        client.force_login(planner)
        resp = client.get(reverse("admin:core_unitconversion_changelist"))
        assert resp.status_code == 200
        html = resp.content.decode()
        assert "默认理论重量" in html
        assert "22.6379" in html
        assert "米 → kg" in html
        assert "Φ159×6" in html

    def test_change_form_weight_editable_identity_readonly(self, client, planner, variety):
        client.force_login(planner)
        resp = client.get(reverse("admin:core_unitconversion_change", args=[variety.pk]))
        assert resp.status_code == 200
        html = resp.content.decode()
        assert 'name="default_theoretical_weight"' in html
        assert 'name="site_unit"' in html
        assert 'name="base_unit"' in html
        assert 'name="name"' not in html
        assert 'name="spec_model"' not in html

    def test_planner_change_weight_updates_conversion_hint(self, client, planner, variety, material):
        before = compute_conversion_hint(Decimal("100"), "米", material)
        assert before is not None
        assert before["suggested_qty"] == Decimal("2263.790")

        client.force_login(planner)
        resp = client.post(
            reverse("admin:core_unitconversion_change", args=[variety.pk]),
            {"site_unit": "米", "base_unit": "kg", "default_theoretical_weight": "25.5000"},
        )
        assert resp.status_code == 302
        variety.refresh_from_db()
        assert variety.default_theoretical_weight == Decimal("25.5000")

        m = MaterialMaster.objects.get(pk=material.pk)
        hint = compute_conversion_hint(Decimal("100"), "米", m)
        assert hint is not None
        assert hint["suggested_qty"] == Decimal("2550.000")
        assert "25.5000" in hint["hint"]

    def test_no_add_entry(self, client, planner):
        client.force_login(planner)
        resp = client.get(reverse("admin:core_unitconversion_changelist"))
        assert reverse("admin:core_unitconversion_add") not in resp.content.decode()
        assert client.get(reverse("admin:core_unitconversion_add")).status_code == 403

    def test_no_delete_entry(self, client, planner, variety):
        client.force_login(planner)
        resp = client.get(reverse("admin:core_unitconversion_change", args=[variety.pk]))
        delete_url = reverse("admin:core_unitconversion_delete", args=[variety.pk])
        assert delete_url not in resp.content.decode()
        assert client.post(delete_url).status_code == 403
        assert MaterialVariety.objects.filter(pk=variety.pk).exists()


class TestUnitConversionRolePermissions:
    @pytest.mark.parametrize(
        ("group_name", "username"),
        [
            ("信息管理员", "uc_role_info"),
            ("仓库管理员", "uc_role_keeper"),
            ("部门主管", "uc_role_manager"),
        ],
    )
    def test_view_allowed_change_denied(self, client, variety, group_name, username):
        user = _staff(username, group_name)
        client.force_login(user)

        resp = client.get(reverse("admin:core_unitconversion_changelist"))
        assert resp.status_code == 200
        assert "22.6379" in resp.content.decode()

        post = client.post(
            reverse("admin:core_unitconversion_change", args=[variety.pk]),
            {"site_unit": "米", "base_unit": "kg", "default_theoretical_weight": "99"},
        )
        assert post.status_code == 403
        variety.refresh_from_db()
        assert variety.default_theoretical_weight == Decimal("22.6379")
