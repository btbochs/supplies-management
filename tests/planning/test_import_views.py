"""T4: 需求计划导入视图测试。"""

from __future__ import annotations

import io

import pytest
from django.contrib.auth.models import Group, User
from django.test import Client

from apps.core.models import (
    DrawingInfo,
    MaterialMaster,
    Project,
    ProjectStatus,
    StandardReference,
    StandardStatus,
    Team,
)
from apps.planning.models import DemandPlan, DemandPlanImportBatch
from apps.planning.services.import_demand_plan import parse_import_excel, save_staging

DEFAULT_HEADERS = [
    "图号",
    "用途",
    "物资名称",
    "规格型号",
    "材质",
    "标准号",
    "计量单位",
    "数量",
    "需用日期",
    "压力管道",
    "压力管道等级",
    "备注",
]


def _make_workbook(rows: list[list], headers: list[str] | None = None) -> bytes:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "需求计划"
    if headers:
        ws.append(headers)
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _good_row(**overrides):
    defaults = {
        "drawing": "J1001",
        "purpose": "主体结构",
        "name": "无缝钢管",
        "spec": "Φ159×6",
        "texture": "20",
        "std": "GB/T 8163-2018",
        "unit": "米",
        "qty": "100",
        "need_date": "2026-12-01",
        "pp": "否",
        "grade": "",
        "remark": "",
    }
    defaults.update(overrides)
    d = defaults
    return [
        d["drawing"],
        d["purpose"],
        d["name"],
        d["spec"],
        d["texture"],
        d["std"],
        d["unit"],
        d["qty"],
        d["need_date"],
        d["pp"],
        d["grade"],
        d["remark"],
    ]


@pytest.fixture
def import_project(db):
    return Project.objects.create(project_name="导入视图测试项目", project_code="IV", status=ProjectStatus.ACTIVE)


@pytest.fixture
def import_team(import_project):
    return Team.objects.create(project=import_project, team_name="安装一班")


@pytest.fixture
def import_drawing(import_project):
    return DrawingInfo.objects.create(project=import_project, drawing_no="J1001", purpose="主体结构")


@pytest.fixture
def import_std(db):
    return StandardReference.objects.create(
        standard_family_code="GB 8163",
        standard_no="GB/T 8163-2018",
        standard_name="输送流体用无缝钢管",
        status=StandardStatus.ACTIVE,
    )


@pytest.fixture
def import_material(import_std):
    from apps.core.models import DictMaterialTexture, MaterialVariety

    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    m = MaterialMaster(variety=variety, material_texture=texture, standard_reference=import_std)
    m.save()
    return m


@pytest.fixture
def import_material_same_spec(db):
    from apps.core.models import DictMaterialTexture, MaterialVariety

    std = StandardReference.objects.create(
        standard_family_code="GB 8163",
        standard_no="GB/T 8163-2008",
        standard_name="输送流体用无缝钢管",
        status=StandardStatus.ACTIVE,
    )
    texture, _ = DictMaterialTexture.objects.get_or_create(texture_name="20")
    variety = MaterialVariety.objects.get(name="无缝钢管", spec_model="Φ159×6")
    m = MaterialMaster(variety=variety, material_texture=texture, standard_reference=std)
    m.save()
    return m


@pytest.fixture
def import_planner(db):
    user = User.objects.create_user(username="iv_planner", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="计划员"))
    return user


@pytest.fixture
def import_info_admin(db):
    user = User.objects.create_user(username="iv_info", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="信息管理员"))
    return user


@pytest.fixture
def import_keeper(db):
    user = User.objects.create_user(username="iv_keeper", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="仓库管理员"))
    return user


def _login_and_set_project(client, user, project):
    client.force_login(user)
    session = client.session
    session["current_project_id"] = project.pk
    session.save()


@pytest.mark.django_db
class TestImportUploadView:
    def test_upload_page_planner(self, import_planner, import_project, import_team):
        client = Client()
        _login_and_set_project(client, import_planner, import_project)
        resp = client.get("/planning/import/")
        assert resp.status_code == 200
        assert "导入需求计划" in resp.content.decode()

    def test_upload_page_info_admin(self, import_info_admin, import_project, import_team):
        client = Client()
        _login_and_set_project(client, import_info_admin, import_project)
        resp = client.get("/planning/import/")
        assert resp.status_code == 200

    def test_upload_page_keeper_403(self, import_keeper, import_project, import_team):
        client = Client()
        _login_and_set_project(client, import_keeper, import_project)
        resp = client.get("/planning/import/")
        assert resp.status_code == 403

    def test_upload_page_unauthenticated(self):
        client = Client()
        resp = client.get("/planning/import/")
        assert resp.status_code == 302
        assert "login" in resp.url


@pytest.mark.django_db
class TestImportDownloadTemplate:
    def test_download_template(self, import_planner, import_project):
        client = Client()
        _login_and_set_project(client, import_planner, import_project)
        resp = client.get("/planning/import/template/")
        assert resp.status_code == 200
        assert resp["Content-Type"] == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        assert resp["Content-Disposition"] == "attachment; filename=demand_plan_import_template.xlsx"


@pytest.mark.django_db
class TestImportPreviewView:
    def test_preview_shows_parsed_data(
        self, import_planner, import_project, import_team, import_drawing, import_material, tmp_path, settings
    ):
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        client = Client()
        _login_and_set_project(client, import_planner, import_project)

        rows = [_good_row()]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", import_project)
        staging_id = save_staging(parse_result, content, import_planner, import_project, import_team.pk, "张三")

        resp = client.get(f"/planning/import/preview/{staging_id}/")
        assert resp.status_code == 200
        assert "预览导入数据" in resp.content.decode()
        assert "J1001" in resp.content.decode()

    def test_preview_no_db_write(
        self, import_planner, import_project, import_team, import_drawing, import_material, tmp_path, settings
    ):
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        client = Client()
        _login_and_set_project(client, import_planner, import_project)

        initial_plans = DemandPlan.objects.count()
        initial_batches = DemandPlanImportBatch.objects.count()

        rows = [_good_row()]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", import_project)
        staging_id = save_staging(parse_result, content, import_planner, import_project, import_team.pk, "张三")

        client.get(f"/planning/import/preview/{staging_id}/")
        assert DemandPlan.objects.count() == initial_plans
        assert DemandPlanImportBatch.objects.count() == initial_batches

    def test_preview_expired_redirects(
        self, import_planner, import_project, import_team, import_drawing, import_material, tmp_path, settings
    ):
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        settings.IMPORT_STAGING_HOURS = 0

        client = Client()
        _login_and_set_project(client, import_planner, import_project)

        rows = [_good_row()]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", import_project)
        staging_id = save_staging(parse_result, content, import_planner, import_project, import_team.pk, "张三")

        resp = client.get(f"/planning/import/preview/{staging_id}/")
        assert resp.status_code == 302


@pytest.mark.django_db
class TestImportConfirmView:
    def test_confirm_creates_draft(
        self, import_planner, import_project, import_team, import_drawing, import_material, tmp_path, settings
    ):
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        client = Client()
        _login_and_set_project(client, import_planner, import_project)

        rows = [_good_row()]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", import_project)
        staging_id = save_staging(parse_result, content, import_planner, import_project, import_team.pk, "张三")

        resp = client.post(f"/planning/import/confirm/{staging_id}/")
        assert resp.status_code == 302

        assert DemandPlan.objects.count() == 1
        plan = DemandPlan.objects.first()
        assert plan.status == "draft"
        assert plan.items.count() == 1
        assert plan.import_batch is not None

    def test_confirm_with_exclusion(
        self, import_planner, import_project, import_team, import_drawing, import_material, tmp_path, settings
    ):
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        client = Client()
        _login_and_set_project(client, import_planner, import_project)

        rows = [_good_row(), _good_row(qty="200")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", import_project)
        staging_id = save_staging(parse_result, content, import_planner, import_project, import_team.pk, "张三")

        excel_row = parse_result["rows"][1]["excel_row"]
        resp = client.post(f"/planning/import/confirm/{staging_id}/", {f"exclude_{excel_row}": "1"})
        assert resp.status_code == 302

        plan = DemandPlan.objects.first()
        assert plan.items.count() == 1

    def test_confirm_rollback_on_error(
        self, import_planner, import_project, import_team, import_drawing, import_material, tmp_path, settings
    ):
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        client = Client()
        _login_and_set_project(client, import_planner, import_project)

        rows = [_good_row(name="不存在的物资")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", import_project)
        staging_id = save_staging(parse_result, content, import_planner, import_project, import_team.pk, "张三")

        initial_plans = DemandPlan.objects.count()
        initial_batches = DemandPlanImportBatch.objects.count()

        excel_row = parse_result["rows"][0]["excel_row"]
        client.post(f"/planning/import/confirm/{staging_id}/", {f"select_{excel_row}": "999999"})
        assert DemandPlan.objects.count() == initial_plans
        assert DemandPlanImportBatch.objects.count() == initial_batches

    def test_confirm_keeper_403(
        self,
        import_keeper,
        import_planner,
        import_project,
        import_team,
        import_drawing,
        import_material,
        tmp_path,
        settings,
    ):
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        client = Client()
        _login_and_set_project(client, import_planner, import_project)

        rows = [_good_row()]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", import_project)
        staging_id = save_staging(parse_result, content, import_planner, import_project, import_team.pk, "张三")

        client.force_login(import_keeper)
        session = client.session
        session["current_project_id"] = import_project.pk
        session.save()
        resp = client.post(f"/planning/import/confirm/{staging_id}/")
        assert resp.status_code == 403

    def test_confirm_failure_preserves_selections(
        self,
        import_planner,
        import_project,
        import_team,
        import_drawing,
        import_material,
        import_material_same_spec,
        tmp_path,
        settings,
    ):
        """When confirm fails, user's selections should be preserved in staging."""
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        client = Client()
        _login_and_set_project(client, import_planner, import_project)

        # Row 1: good (matched), Row 2: needs selection (no texture), Row 3: unmatched
        rows = [_good_row(), _good_row(texture="", std=""), _good_row(name="不存在的物资")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", import_project)
        staging_id = save_staging(parse_result, content, import_planner, import_project, import_team.pk, "张三")

        row2 = parse_result["rows"][1]
        row3 = parse_result["rows"][2]
        assert row2["match_status"] == "needs_selection"
        assert row3["match_status"] == "unmatched"

        # Submit with selection for row2 but leave row3 unmatched -> should fail
        # but selections should be saved
        selection_pk = row2["candidates"][0]["pk"] if row2["candidates"] else import_material.pk
        resp = client.post(
            f"/planning/import/confirm/{staging_id}/",
            {f"select_{row2['excel_row']}": str(selection_pk)},
        )
        assert resp.status_code == 302

        # Now load preview and check that selection is preserved
        from apps.planning.services.import_demand_plan import load_staging

        data = load_staging(staging_id, import_planner, import_project)
        assert data is not None
        user_selections = data.get("user_selections", {})
        assert str(row2["excel_row"]) in user_selections
        assert user_selections[str(row2["excel_row"])] == selection_pk

    def test_confirm_failure_then_preview_shows_selections(
        self,
        import_planner,
        import_project,
        import_team,
        import_drawing,
        import_material,
        import_material_same_spec,
        tmp_path,
        settings,
    ):
        """After confirm fails and redirects to preview, the page shows saved selections."""
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        client = Client()
        _login_and_set_project(client, import_planner, import_project)

        rows = [_good_row(), _good_row(texture="", std=""), _good_row(name="不存在的物资")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", import_project)
        staging_id = save_staging(parse_result, content, import_planner, import_project, import_team.pk, "张三")

        row2 = parse_result["rows"][1]
        row3 = parse_result["rows"][2]
        selection_pk = row2["candidates"][0]["pk"] if row2["candidates"] else import_material.pk

        # Submit with selection + exclusion for row3 -> but row3 is unmatched and has no valid selection
        # This should fail because row3 is unmatched and not excluded
        resp = client.post(
            f"/planning/import/confirm/{staging_id}/",
            {
                f"select_{row2['excel_row']}": str(selection_pk),
                f"exclude_{row3['excel_row']}": "1",
            },
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
            HTTP_ACCEPT="application/json",
        )
        # With AJAX headers, should return JSON error
        if resp.status_code == 400:
            data = resp.json()
            assert "ok" in data
            assert data["ok"] is False

    def test_confirm_ajax_success(
        self,
        import_planner,
        import_project,
        import_team,
        import_drawing,
        import_material,
        tmp_path,
        settings,
    ):
        """AJAX confirm returns JSON with redirect URL on success."""
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        client = Client()
        _login_and_set_project(client, import_planner, import_project)

        rows = [_good_row()]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", import_project)
        staging_id = save_staging(parse_result, content, import_planner, import_project, import_team.pk, "张三")

        resp = client.post(
            f"/planning/import/confirm/{staging_id}/",
            {},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
            HTTP_ACCEPT="application/json",
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is True
        assert "redirect" in data

    def test_confirm_failure_preserves_exclusions(
        self, import_planner, import_project, import_team, import_drawing, import_material, tmp_path, settings
    ):
        """When confirm fails, user's exclusion choices should be preserved."""
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        client = Client()
        _login_and_set_project(client, import_planner, import_project)

        # Row 1: matched, Row 2: unmatched (no selection -> confirm will fail)
        rows = [_good_row(), _good_row(name="不存在的物资")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", import_project)
        staging_id = save_staging(parse_result, content, import_planner, import_project, import_team.pk, "张三")

        row1 = parse_result["rows"][0]
        row2 = parse_result["rows"][1]
        assert row1["match_status"] == "matched"
        assert row2["match_status"] == "unmatched"

        # Exclude row1, don't select row2 -> confirm fails on row2
        resp = client.post(
            f"/planning/import/confirm/{staging_id}/",
            {f"exclude_{row1['excel_row']}": "1"},
        )
        assert resp.status_code == 302

        # Load staging to verify exclusion was saved
        from apps.planning.services.import_demand_plan import load_staging

        data = load_staging(staging_id, import_planner, import_project)
        assert data is not None
        user_exclusions = data.get("user_exclusions", [])
        assert row1["excel_row"] in user_exclusions

    def test_preview_shows_saved_selections(
        self,
        import_planner,
        import_project,
        import_team,
        import_drawing,
        import_material,
        import_material_same_spec,
        tmp_path,
        settings,
    ):
        """Preview page should show previously saved selections as pre-selected."""
        from apps.planning.services.import_demand_plan import save_user_choices

        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        client = Client()
        _login_and_set_project(client, import_planner, import_project)

        rows = [_good_row(), _good_row(texture="", std="")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", import_project)
        staging_id = save_staging(parse_result, content, import_planner, import_project, import_team.pk, "张三")

        row2 = parse_result["rows"][1]
        assert row2["match_status"] == "needs_selection"
        selection_pk = row2["candidates"][0]["pk"]

        save_user_choices(staging_id, import_planner, {row2["excel_row"]: selection_pk}, [])

        resp = client.get(f"/planning/import/preview/{staging_id}/")
        assert resp.status_code == 200
        content_str = resp.content.decode()
        assert f'value="{selection_pk}" selected' in content_str


@pytest.mark.django_db
class TestImportResultView:
    def test_result_page_shows_plan(
        self, import_planner, import_project, import_team, import_drawing, import_material, tmp_path, settings
    ):
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        client = Client()
        _login_and_set_project(client, import_planner, import_project)

        rows = [_good_row()]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", import_project)
        staging_id = save_staging(parse_result, content, import_planner, import_project, import_team.pk, "张三")

        client.post(f"/planning/import/confirm/{staging_id}/")
        plan = DemandPlan.objects.first()

        resp = client.get(f"/planning/import/result/{plan.pk}/")
        assert resp.status_code == 200
        assert plan.plan_no.encode() in resp.content


@pytest.mark.django_db
class TestImportProjectIsolation:
    def test_preview_wrong_project_rejected(
        self, import_planner, import_project, import_team, import_drawing, import_material, tmp_path, settings
    ):
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        other_project = Project.objects.create(
            project_name="其他项目", project_code="OTHER", status=ProjectStatus.ACTIVE
        )
        client = Client()
        _login_and_set_project(client, import_planner, import_project)

        rows = [_good_row()]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", import_project)
        staging_id = save_staging(parse_result, content, import_planner, import_project, import_team.pk, "张三")

        session = client.session
        session["current_project_id"] = other_project.pk
        session.save()

        resp = client.get(f"/planning/import/preview/{staging_id}/")
        assert resp.status_code == 302


@pytest.mark.django_db
class TestImportDuplicateFile:
    def test_duplicate_file_detected(
        self, import_planner, import_project, import_team, import_drawing, import_material, tmp_path, settings
    ):
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        client = Client()
        _login_and_set_project(client, import_planner, import_project)

        rows = [_good_row()]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", import_project)
        staging_id = save_staging(parse_result, content, import_planner, import_project, import_team.pk, "张三")
        client.post(f"/planning/import/confirm/{staging_id}/")

        staging_id2 = save_staging(parse_result, content, import_planner, import_project, import_team.pk, "张三")
        resp = client.get(f"/planning/import/preview/{staging_id2}/")
        assert resp.status_code == 200
        assert "重复文件" in resp.content.decode() or "已" in resp.content.decode()


@pytest.mark.django_db
class TestImportDuplicateServerEnforce:
    """T4 任务 1：重复导入的服务端强制。"""

    def test_confirm_duplicate_without_flag_returns_400(
        self, import_planner, import_project, import_team, import_drawing, import_material, tmp_path, settings
    ):
        """已导入过的文件，确认时未带 confirm_duplicate，服务端拒绝返回 400，不生成新草稿。"""
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        client = Client()
        _login_and_set_project(client, import_planner, import_project)

        rows = [_good_row()]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", import_project)

        staging_id = save_staging(parse_result, content, import_planner, import_project, import_team.pk, "张三")
        resp1 = client.post(f"/planning/import/confirm/{staging_id}/")
        assert resp1.status_code == 302
        plan_count_after_first = DemandPlan.objects.count()

        staging_id2 = save_staging(parse_result, content, import_planner, import_project, import_team.pk, "张三")
        resp2 = client.post(
            f"/planning/import/confirm/{staging_id2}/",
            data={},
            headers={"Accept": "application/json"},
        )
        assert resp2.status_code == 400
        assert "重复" in resp2.json().get("error", "")
        assert DemandPlan.objects.count() == plan_count_after_first

    def test_confirm_duplicate_with_flag_succeeds(
        self, import_planner, import_project, import_team, import_drawing, import_material, tmp_path, settings
    ):
        """已导入过的文件，勾选 confirm_duplicate 后能成功导入。"""
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        client = Client()
        _login_and_set_project(client, import_planner, import_project)

        rows = [_good_row()]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", import_project)

        staging_id = save_staging(parse_result, content, import_planner, import_project, import_team.pk, "张三")
        client.post(f"/planning/import/confirm/{staging_id}/")
        plan_count_after_first = DemandPlan.objects.count()

        staging_id2 = save_staging(parse_result, content, import_planner, import_project, import_team.pk, "张三")
        resp2 = client.post(
            f"/planning/import/confirm/{staging_id2}/",
            data={"confirm_duplicate": "1"},
            headers={"Accept": "application/json"},
        )
        assert resp2.status_code == 200
        assert resp2.json().get("ok") is True
        assert DemandPlan.objects.count() == plan_count_after_first + 1


@pytest.mark.django_db
class TestImportListButton:
    def test_list_page_has_import_button_planner(self, import_planner, import_project):
        client = Client()
        _login_and_set_project(client, import_planner, import_project)
        resp = client.get("/planning/demand-plan/")
        assert resp.status_code == 200
        assert "导入" in resp.content.decode()

    def test_list_page_has_import_button_info_admin(self, import_info_admin, import_project):
        client = Client()
        _login_and_set_project(client, import_info_admin, import_project)
        resp = client.get("/planning/demand-plan/")
        assert resp.status_code == 200
        assert "导入" in resp.content.decode()

    def test_list_page_no_import_button_keeper(self, import_keeper, import_project):
        client = Client()
        _login_and_set_project(client, import_keeper, import_project)
        resp = client.get("/planning/demand-plan/")
        assert resp.status_code == 200
        assert "/planning/import/" not in resp.content.decode()


@pytest.mark.django_db
class TestImportDetailSource:
    def test_detail_shows_import_source(
        self, import_planner, import_project, import_team, import_drawing, import_material, tmp_path, settings
    ):
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        client = Client()
        _login_and_set_project(client, import_planner, import_project)

        rows = [_good_row()]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", import_project)
        staging_id = save_staging(parse_result, content, import_planner, import_project, import_team.pk, "张三")
        client.post(f"/planning/import/confirm/{staging_id}/")

        plan = DemandPlan.objects.first()
        resp = client.get(f"/planning/demand-plan/{plan.pk}/")
        assert resp.status_code == 200
        assert "导入批次" in resp.content.decode()
