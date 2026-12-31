"""T5d 理论重量后台维护测试。

- 品种规格后台页面可查看、修改默认理论重量，列表显示该列；
- 具体物资后台页面可填理论重量覆盖值，并显示实际生效值；
- 在后台改了重量后，新的折算建议随之变化；
- 种子导入后 Φ159×6 无缝钢管的理论重量有值。
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from django.contrib.auth.models import Group, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.core.models import (
    DictMaterialTexture,
    MaterialMaster,
    MaterialVariety,
    StandardReference,
)
from apps.core.services.import_material import confirm_import, validate_import_file
from apps.core.services.material import get_theoretical_weight
from apps.core.services.units import compute_conversion_hint, judge_import_row_unit

pytestmark = pytest.mark.django_db

SEED_FILE = Path("docs/seed/物资编码种子数据.xlsx")


@pytest.fixture
def planner(db):
    user = User.objects.create_user(username="tw_planner", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="计划员"))
    return user


@pytest.fixture
def std_ref(db):
    return StandardReference.objects.create(
        standard_no="GB/T 8163-2018",
        standard_family_code="GB 8163",
        standard_name="输送流体用无缝钢管",
    )


@pytest.fixture
def pipe_variety(db):
    return MaterialVariety.objects.create(
        name="无缝钢管",
        spec_model="Φ159×6",
        base_unit="kg",
        site_unit="米",
        default_theoretical_weight=Decimal("22.6379"),
    )


@pytest.fixture
def pipe_material(pipe_variety, std_ref):
    texture = DictMaterialTexture.objects.create(texture_name="20")
    m = MaterialMaster(variety=pipe_variety, material_texture=texture, standard_reference=std_ref)
    m.save()
    return m


def _variety_form_data(variety: MaterialVariety, **overrides) -> dict:
    data = {
        "name": variety.name,
        "spec_model": variety.spec_model,
        "category": str(variety.category_id or ""),
        "base_unit": variety.base_unit,
        "site_unit": variety.site_unit,
        "default_theoretical_weight": (
            "" if variety.default_theoretical_weight is None else str(variety.default_theoretical_weight)
        ),
        "status": variety.status,
        "source_project": str(variety.source_project_id or ""),
        "remark": variety.remark,
        "aliases-TOTAL_FORMS": "0",
        "aliases-INITIAL_FORMS": "0",
        "aliases-MIN_NUM_FORMS": "0",
        "aliases-MAX_NUM_FORMS": "1000",
    }
    if variety.default_is_pressure_pipe:
        data["default_is_pressure_pipe"] = "on"
    data.update({k: str(v) for k, v in overrides.items()})
    return data


def _material_form_data(material: MaterialMaster, **overrides) -> dict:
    data = {
        "variety": str(material.variety_id),
        "material_texture": str(material.material_texture_id or ""),
        "pressure_grade": str(material.pressure_grade_id or ""),
        "standard_reference": str(material.standard_reference_id or ""),
        "theoretical_weight_override": (
            "" if material.theoretical_weight_override is None else str(material.theoretical_weight_override)
        ),
        "status": material.status,
        "remark": material.remark,
    }
    data.update({k: str(v) for k, v in overrides.items()})
    return data


class TestVarietyAdminTheoreticalWeight:
    """品种规格后台：查看、修改理论重量，列表显示该列。"""

    def test_changelist_shows_weight_column(self, client, planner, pipe_variety):
        client.force_login(planner)
        resp = client.get(reverse("admin:core_materialvariety_changelist"))
        assert resp.status_code == 200
        html = resp.content.decode()
        assert "默认理论重量" in html
        assert "22.6379" in html

    def test_change_form_weight_editable(self, client, planner, pipe_variety):
        client.force_login(planner)
        resp = client.get(reverse("admin:core_materialvariety_change", args=[pipe_variety.pk]))
        assert resp.status_code == 200
        html = resp.content.decode()
        assert 'name="default_theoretical_weight"' in html
        assert "22.6379" in html

    def test_change_weight_in_admin_updates_conversion_hint(self, client, planner, pipe_variety, pipe_material):
        before = compute_conversion_hint(Decimal("100"), "米", pipe_material)
        assert before is not None
        assert before["suggested_qty"] == Decimal("2263.790")

        client.force_login(planner)
        url = reverse("admin:core_materialvariety_change", args=[pipe_variety.pk])
        resp = client.post(url, _variety_form_data(pipe_variety, default_theoretical_weight="25.5000"))
        assert resp.status_code == 302
        pipe_variety.refresh_from_db()
        assert pipe_variety.default_theoretical_weight == Decimal("25.5000")

        material = MaterialMaster.objects.get(pk=pipe_material.pk)
        after = compute_conversion_hint(Decimal("100"), "米", material)
        assert after is not None
        assert after["suggested_qty"] == Decimal("2550.000")
        assert "25.5000" in after["hint"]

        judged = judge_import_row_unit(Decimal("100"), "米", material)
        assert judged["needs_qty_confirm"] is True
        assert judged["suggested_qty"] == Decimal("2550.000")
        assert "折算约" in judged["hint"]


class TestMaterialAdminTheoreticalWeight:
    """具体物资后台：填覆盖值，显示实际生效值。"""

    def test_changelist_shows_effective_weight(self, client, planner, pipe_material):
        client.force_login(planner)
        resp = client.get(reverse("admin:core_materialmaster_changelist"))
        assert resp.status_code == 200
        html = resp.content.decode()
        assert "生效理论重量" in html
        assert "22.6379" in html

    def test_change_form_override_editable_and_effective_displayed(self, client, planner, pipe_material):
        client.force_login(planner)
        resp = client.get(reverse("admin:core_materialmaster_change", args=[pipe_material.pk]))
        assert resp.status_code == 200
        html = resp.content.decode()
        assert 'name="theoretical_weight_override"' in html
        assert "生效理论重量" in html
        assert "22.6379" in html

    def test_set_override_in_admin_changes_effective_and_hint(self, client, planner, pipe_material):
        assert get_theoretical_weight(pipe_material) == Decimal("22.6379")

        client.force_login(planner)
        url = reverse("admin:core_materialmaster_change", args=[pipe_material.pk])
        resp = client.post(url, _material_form_data(pipe_material, theoretical_weight_override="30.1234"))
        assert resp.status_code == 302

        material = MaterialMaster.objects.get(pk=pipe_material.pk)
        assert material.theoretical_weight_override == Decimal("30.1234")
        assert get_theoretical_weight(material) == Decimal("30.1234")

        hint = compute_conversion_hint(Decimal("100"), "米", material)
        assert hint is not None
        assert hint["suggested_qty"] == Decimal("3012.340")


class TestSeedImportTheoreticalWeight:
    """种子导入后 Φ159×6 无缝钢管的理论重量有值。"""

    def test_seed_import_phi159x6_has_weight(self):
        if not SEED_FILE.exists():
            pytest.skip("种子数据文件不存在")
        content = SEED_FILE.read_bytes()
        uploaded = SimpleUploadedFile(
            "物资编码种子数据.xlsx",
            content,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        result = validate_import_file(uploaded)
        assert not result.get("has_errors")
        confirm_import(result)

        variety = MaterialVariety.objects.get(name="无缝钢管", spec_model="Φ159×6")
        assert variety.default_theoretical_weight == Decimal("22.6379")

        material = MaterialMaster.objects.get(
            variety=variety,
            material_texture__texture_name="20",
            standard_reference__standard_no="GB/T 8163-2018",
        )
        assert get_theoretical_weight(material) == Decimal("22.6379")

        hint = compute_conversion_hint(Decimal("100"), "米", material)
        assert hint is not None
        assert hint["suggested_qty"] == Decimal("2263.790")
