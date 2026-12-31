"""T5d 第 7 条：需求计划导入"压力等级"列 + 将生成新物资（will_generate）确认流程。"""

from __future__ import annotations

import io
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.contrib.auth.models import Group, User
from django.core.exceptions import ValidationError
from django.test import Client
from django.urls import reverse

from apps.core.models import (
    DictMaterialTexture,
    DictPressureGrade,
    DrawingInfo,
    MaterialMaster,
    MaterialStatus,
    MaterialVariety,
    Project,
    ProjectStatus,
    StandardReference,
    StandardStatus,
    Team,
)
from apps.planning.services.import_demand_plan import (
    confirm_import,
    generate_import_template,
    parse_import_excel,
    save_staging,
)

HEADERS = [
    "图号",
    "使用部位",
    "用途",
    "物资名称",
    "规格型号",
    "材质",
    "压力等级",
    "标准号",
    "计量单位",
    "数量",
    "需用日期",
    "压力管道",
    "压力管道等级",
    "备注",
]

# 没有"压力等级"列的旧模板
OLD_HEADERS = [h for h in HEADERS if h != "压力等级"]


def _wb(rows, headers):
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "需求计划"
    ws.append(headers)
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _row(name="无缝钢管", spec="Φ159×6", texture="20", pressure="", std="GB/T 8163-2018", unit="米", qty="100"):
    return ["J1001", "", "主体结构", name, spec, texture, pressure, std, unit, qty, "2026-12-01", "否", "", ""]


def _row_old(name="无缝钢管", spec="Φ159×6", texture="20", std="GB/T 8163-2018", unit="米", qty="100"):
    return ["J1001", "", "主体结构", name, spec, texture, std, unit, qty, "2026-12-01", "否", "", ""]


@pytest.fixture
def project(db):
    return Project.objects.create(project_name="PG项目", project_code="PG1", status=ProjectStatus.ACTIVE)


@pytest.fixture
def team(project):
    return Team.objects.create(project=project, team_name="安装一班", leader="张三")


@pytest.fixture
def drawing(project):
    return DrawingInfo.objects.create(project=project, drawing_no="J1001", drawing_version="v1", purpose="主体结构")


@pytest.fixture
def user(db):
    u = User.objects.create_user(username="pg_planner", password="x", is_staff=True)
    u.groups.add(Group.objects.get(name="计划员"))
    return u


@pytest.fixture
def std(db):
    return StandardReference.objects.create(
        standard_family_code="GB 8163",
        standard_no="GB/T 8163-2018",
        standard_name="输送流体用无缝钢管",
        status=StandardStatus.ACTIVE,
    )


@pytest.fixture
def texture20(db):
    return DictMaterialTexture.objects.create(texture_name="20")


@pytest.fixture
def pn16(db):
    return DictPressureGrade.objects.create(system="PN", grade="16")


@pytest.fixture
def pn25(db):
    return DictPressureGrade.objects.create(system="PN", grade="25")


@pytest.fixture
def variety_pipe(db):
    """米计量的品种，无换算。"""
    return MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")


@pytest.fixture
def variety_steel(db):
    """千克计量、现场单位米、默认理论重量的品种，用于折算建议。"""
    return MaterialVariety.objects.create(
        name="无缝钢管",
        spec_model="Φ219×8",
        base_unit="千克",
        site_unit="米",
        default_theoretical_weight=Decimal("22.64"),
    )


class TestTemplateColumn:
    def test_template_has_pressure_grade_column(self):
        from openpyxl import load_workbook

        wb = load_workbook(io.BytesIO(generate_import_template()))
        ws = wb.active
        headers = [ws.cell(row=1, column=i).value for i in range(1, 15)]
        assert "压力等级" in headers


class TestParsePressureGrade:
    def test_matched_with_pressure(self, project, drawing, variety_pipe, texture20, pn16, std):
        MaterialMaster.objects.create(
            variety=variety_pipe, material_texture=texture20, pressure_grade=pn16, standard_reference=std
        )
        content = _wb([_row(pressure="PN16")], HEADERS)
        result = parse_import_excel(content, "t.xlsx", project)
        assert result["rows"][0]["match_status"] == "matched"

    def test_pressure_filter_makes_will_generate(self, project, drawing, variety_pipe, texture20, pn16, pn25, std):
        # 库里只有 PN16 的组合，表格填 PN25 → 该组合不存在 → 将生成
        MaterialMaster.objects.create(
            variety=variety_pipe, material_texture=texture20, pressure_grade=pn16, standard_reference=std
        )
        content = _wb([_row(pressure="PN25")], HEADERS)
        result = parse_import_excel(content, "t.xlsx", project)
        row = result["rows"][0]
        assert row["match_status"] == "will_generate"
        assert row["gen_variety_id"] == variety_pipe.pk
        assert row["gen_pressure_id"] == pn25.pk

    def test_will_generate_saves_dict_ids_and_no_code(self, project, drawing, variety_pipe, texture20, pn16, std):
        content = _wb([_row(pressure="PN16")], HEADERS)
        result = parse_import_excel(content, "t.xlsx", project)
        row = result["rows"][0]
        assert row["match_status"] == "will_generate"
        assert row["gen_texture_id"] == texture20.pk
        assert row["gen_pressure_id"] == pn16.pk
        assert row["gen_std_id"] == std.pk
        # 调整 4：预览不含预计编码
        assert "M0" not in row["gen_display"]
        assert row["gen_display"].startswith("无缝钢管")

    def test_blank_pressure_existing_material_not_generated(self, project, drawing, variety_pipe, texture20, std):
        # 调整 2：表格缺压力等级，但品种下已有符合其余条件（材质、标准号）的物资 → 不生成新物资
        MaterialMaster.objects.create(variety=variety_pipe, material_texture=texture20, standard_reference=std)
        content = _wb([_row(pressure="")], HEADERS)
        result = parse_import_excel(content, "t.xlsx", project)
        status = result["rows"][0]["match_status"]
        assert status != "will_generate"
        assert status in ("matched", "needs_selection")

    def test_blank_pressure_two_existing_is_needs_selection(
        self, project, drawing, variety_pipe, texture20, pn16, pn25, std
    ):
        MaterialMaster.objects.create(
            variety=variety_pipe, material_texture=texture20, pressure_grade=pn16, standard_reference=std
        )
        MaterialMaster.objects.create(
            variety=variety_pipe, material_texture=texture20, pressure_grade=pn25, standard_reference=std
        )
        content = _wb([_row(pressure="")], HEADERS)
        result = parse_import_excel(content, "t.xlsx", project)
        assert result["rows"][0]["match_status"] == "needs_selection"

    def test_no_variety_is_unmatched(self, project, drawing):
        content = _wb([_row(name="不存在品种", spec="Φ999")], HEADERS)
        result = parse_import_excel(content, "t.xlsx", project)
        assert result["rows"][0]["match_status"] == "unmatched"

    def test_texture_not_in_dict_is_insufficient(self, project, drawing, variety_pipe, std):
        # 材质填了但对不上字典 → 信息不足以确定组合 → unmatched + gen_insufficient
        content = _wb([_row(texture="ZZZ不存在", pressure="")], HEADERS)
        result = parse_import_excel(content, "t.xlsx", project)
        row = result["rows"][0]
        assert row["match_status"] == "unmatched"
        assert row.get("gen_insufficient") is True

    def test_disabled_combo_not_generated(self, project, drawing, variety_pipe, texture20, std):
        m = MaterialMaster.objects.create(
            variety=variety_pipe,
            material_texture=texture20,
            standard_reference=std,
            status=MaterialStatus.DISABLED,
        )
        content = _wb([_row(pressure="")], HEADERS)
        result = parse_import_excel(content, "t.xlsx", project)
        row = result["rows"][0]
        assert row["match_status"] == "unmatched"
        assert row.get("gen_disabled_combo") is True
        assert row.get("gen_disabled_code") == m.material_code

    def test_old_template_without_column_still_parses(self, project, drawing, variety_pipe, texture20, std):
        MaterialMaster.objects.create(variety=variety_pipe, material_texture=texture20, standard_reference=std)
        content = _wb([_row_old()], OLD_HEADERS)
        result = parse_import_excel(content, "t.xlsx", project)
        assert result["rows"][0]["match_status"] == "matched"

    def test_will_generate_qty_confirm_uses_variety_weight(self, project, drawing, variety_steel, texture20, std):
        # 调整 6：将生成行同样做单位折算建议，重量取品种默认值
        content = _wb([_row(spec="Φ219×8", unit="米", qty="100")], HEADERS)
        result = parse_import_excel(content, "t.xlsx", project)
        row = result["rows"][0]
        assert row["match_status"] == "will_generate"
        assert row["needs_qty_confirm"] is True
        assert Decimal(row["suggested_qty"]) == Decimal("2264.000")


class TestConfirmGeneration:
    def _stage(self, content, user, project, team):
        result = parse_import_excel(content, "t.xlsx", project)
        staging_id = save_staging(result, content, user, project, team.pk, "张三")
        return result, staging_id

    def test_unconfirmed_will_generate_rejected(self, project, team, drawing, user, variety_pipe, texture20, std):
        content = _wb([_row(pressure="")], HEADERS)
        result, sid = self._stage(content, user, project, team)
        before = MaterialMaster.objects.count()
        with pytest.raises(ValidationError, match="确认生成"):
            confirm_import(sid, user, project, [], {}, generations=[])
        assert MaterialMaster.objects.count() == before

    def test_confirmed_will_generate_creates_material(self, project, team, drawing, user, variety_pipe, texture20, std):
        content = _wb([_row(pressure="")], HEADERS)
        result, sid = self._stage(content, user, project, team)
        excel_row = result["rows"][0]["excel_row"]
        before = MaterialMaster.objects.count()
        out = confirm_import(sid, user, project, [], {}, generations=[excel_row])
        assert MaterialMaster.objects.count() == before + 1
        item = out["plan"].items.first()
        assert item.material.variety_id == variety_pipe.pk
        assert item.material.material_texture_id == texture20.pk

    def test_same_combo_twice_creates_one(self, project, team, drawing, user, variety_pipe, texture20, std):
        content = _wb([_row(pressure=""), _row(pressure="")], HEADERS)
        result, sid = self._stage(content, user, project, team)
        rows = [r["excel_row"] for r in result["rows"]]
        before = MaterialMaster.objects.count()
        out = confirm_import(sid, user, project, [], {}, generations=rows)
        assert MaterialMaster.objects.count() == before + 1
        mats = {it.material_id for it in out["plan"].items.all()}
        assert len(mats) == 1

    def test_rollback_leaves_no_material(self, project, team, drawing, user, variety_pipe, texture20, std):
        content = _wb([_row(pressure="")], HEADERS)
        result, sid = self._stage(content, user, project, team)
        excel_row = result["rows"][0]["excel_row"]
        before = MaterialMaster.objects.count()
        with (
            patch("apps.attachments.services.attachment.upload_attachment", side_effect=RuntimeError("boom")),
            pytest.raises(RuntimeError),
        ):
            confirm_import(sid, user, project, [], {}, generations=[excel_row])
        assert MaterialMaster.objects.count() == before

    def test_excluded_will_generate_not_created(self, project, team, drawing, user, variety_pipe, texture20, std):
        content = _wb([_row(pressure="")], HEADERS)
        result, sid = self._stage(content, user, project, team)
        excel_row = result["rows"][0]["excel_row"]
        before = MaterialMaster.objects.count()
        with pytest.raises(ValidationError):
            # 唯一一行被排除 → 没有可导入的有效行
            confirm_import(sid, user, project, [excel_row], {}, generations=[])
        assert MaterialMaster.objects.count() == before


@pytest.fixture
def keeper(db):
    u = User.objects.create_user(username="pg_keeper", password="x", is_staff=True)
    u.groups.add(Group.objects.get(name="仓库管理员"))
    return u


def _login_set_project(client, user, project):
    client.force_login(user)
    session = client.session
    session["current_project_id"] = project.pk
    session.save()


class TestPreviewGenerateEntry:
    def _stage(self, content, user, project, team):
        result = parse_import_excel(content, "t.xlsx", project)
        sid = save_staging(result, content, user, project, team.pk, "张三")
        return result, sid

    def test_preview_shows_generate_entry(
        self, project, team, drawing, user, variety_pipe, texture20, std, settings, tmp_path
    ):
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "staging")
        content = _wb([_row(pressure="")], HEADERS)
        result, sid = self._stage(content, user, project, team)
        assert result["rows"][0]["match_status"] == "will_generate"

        client = Client()
        _login_set_project(client, user, project)
        resp = client.get(reverse("planning:import_preview", args=[sid]))
        assert resp.status_code == 200
        html = resp.content.decode()
        assert "将生成新物资" in html
        assert "确认生成" in html
        assert "全部确认生成" in html
        assert "确认后编号" in html
        assert "从品种生成" in html or "改用弹窗生成" in html
        # 全局配置里 canGenerate 为真（计划员）
        assert "canGenerate: true" in html

    def test_preview_no_db_write(self, project, team, drawing, user, variety_pipe, texture20, std, settings, tmp_path):
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "staging")
        content = _wb([_row(pressure="")], HEADERS)
        result, sid = self._stage(content, user, project, team)
        before = MaterialMaster.objects.count()
        client = Client()
        _login_set_project(client, user, project)
        client.get(reverse("planning:import_preview", args=[sid]))
        assert MaterialMaster.objects.count() == before

    def test_keeper_cannot_open_preview(self, project, team, drawing, keeper, variety_pipe, std, settings, tmp_path):
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "staging")
        content = _wb([_row(pressure="")], HEADERS)
        # 用计划员暂存，再用仓库管理员访问 → 403
        planner = User.objects.create_user(username="pg_p2", password="x", is_staff=True)
        planner.groups.add(Group.objects.get(name="计划员"))
        result = parse_import_excel(content, "t.xlsx", project)
        sid = save_staging(result, content, planner, project, team.pk, "张三")
        client = Client()
        _login_set_project(client, keeper, project)
        resp = client.get(reverse("planning:import_preview", args=[sid]))
        assert resp.status_code == 403
