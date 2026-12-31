"""T4d-0: 确认导入的服务端校验与错误响应测试。

现象：预览页有"需修正"的行没处理，点"确认导入"，
服务端抛 IntegrityError 返回 HTML 500，JS 解析失败显示
"Unexpected token 'I', 'IntegrityE'... is not valid JSON"。

本文件覆盖：
 a. 服务层：需用日期为空时，在写库之前抛出业务校验错误
 b. 视图：AJAX 确认遇到校验错误返回 400 + JSON
 c. 视图：未预料的异常返回 500 + JSON 并记录日志
"""

from __future__ import annotations

import io
import json
from unittest.mock import patch

import pytest
from django.contrib.auth.models import Group, User
from django.core.exceptions import ValidationError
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
from apps.planning.services.import_demand_plan import (
    confirm_import,
    parse_import_excel,
    save_staging,
)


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
def cv_project(db):
    return Project.objects.create(project_name="校验测试项目", project_code="CV", status=ProjectStatus.ACTIVE)


@pytest.fixture
def cv_team(cv_project):
    return Team.objects.create(project=cv_project, team_name="安装一班")


@pytest.fixture
def cv_drawing(cv_project):
    return DrawingInfo.objects.create(project=cv_project, drawing_no="J1001", purpose="主体结构")


@pytest.fixture
def cv_std(db):
    return StandardReference.objects.create(
        standard_family_code="GB 8163",
        standard_no="GB/T 8163-2018",
        standard_name="输送流体用无缝钢管",
        status=StandardStatus.ACTIVE,
    )


@pytest.fixture
def cv_material(cv_std):
    from apps.core.models import DictMaterialTexture, MaterialVariety

    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    m = MaterialMaster(variety=variety, material_texture=texture, standard_reference=cv_std)
    m.save()
    return m


@pytest.fixture
def cv_user(db):
    return User.objects.create_user(username="cv_test_user", password="test123")


@pytest.fixture
def cv_planner(db):
    user = User.objects.create_user(username="cv_planner", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="计划员"))
    return user


def _login_and_set_project(client, user, project):
    client.force_login(user)
    session = client.session
    session["current_project_id"] = project.pk
    session.save()


def _make_staging_with_empty_need_date(cv_user, cv_project, cv_team, tmp_path, settings):
    """创建一份 staging 数据，然后用 JSON 操作将 need_date 清空、errors 清空，
    模拟"需修正"的行在确认时没有 errors 标记但 need_date 为 None 的场景。
    """
    settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
    rows = [_good_row()]
    content = _make_workbook(rows, DEFAULT_HEADERS)
    parse_result = parse_import_excel(content, "test.xlsx", cv_project)
    staging_id = save_staging(parse_result, content, cv_user, cv_project, cv_team.pk, "张三")

    from apps.planning.services.import_demand_plan import _get_staging_dir

    staging_dir = _get_staging_dir() / str(cv_user.pk) / staging_id
    json_path = staging_dir / "data.json"
    data = json.loads(json_path.read_text(encoding="utf-8"))

    data["parse_result"]["rows"][0]["need_date"] = None
    data["parse_result"]["rows"][0]["errors"] = []

    json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return staging_id


@pytest.mark.django_db
class TestConfirmServiceValidation:
    def test_empty_need_date_raises_validation_not_integrity(
        self, cv_project, cv_team, cv_drawing, cv_material, cv_user, tmp_path, settings
    ):
        """(a) 服务层：需用日期为空时，confirm_import 应在校验阶段抛出 ValidationError，
        而不是 IntegrityError。信息应写明"序号 N（Excel 第 M 行）：需用日期不能为空"。
        """
        staging_id = _make_staging_with_empty_need_date(cv_user, cv_project, cv_team, tmp_path, settings)

        with pytest.raises(ValidationError, match="需用日期不能为空"):
            confirm_import(staging_id, cv_user, cv_project, [], {})

        assert DemandPlan.objects.count() == 0
        assert DemandPlanImportBatch.objects.count() == 0


@pytest.mark.django_db
class TestConfirmViewErrorResponse:
    def test_ajax_empty_need_date_returns_400_json(
        self, cv_planner, cv_project, cv_team, cv_drawing, cv_material, tmp_path, settings
    ):
        """(b) 视图：AJAX 确认请求遇到需用日期为空，应返回 400 + JSON {ok:false, error:...}，
        而不是 HTML 500 页面。
        """
        staging_id = _make_staging_with_empty_need_date(cv_planner, cv_project, cv_team, tmp_path, settings)

        client = Client()
        _login_and_set_project(client, cv_planner, cv_project)

        resp = client.post(
            f"/planning/import/confirm/{staging_id}/",
            {},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
            HTTP_ACCEPT="application/json",
        )
        assert resp.status_code == 400
        assert "application/json" in resp["Content-Type"]
        data = resp.json()
        assert data["ok"] is False
        assert "需用日期不能为空" in data["error"]

    def test_ajax_unexpected_exception_returns_500_json(
        self, cv_planner, cv_project, cv_team, cv_drawing, cv_material, tmp_path, settings
    ):
        """(c) 视图：当 confirm_import 抛出未预料的异常时，AJAX 请求应返回 500 +
        JSON {ok:false, error:"服务器内部错误，请联系管理员（错误编号 xxxx）"}，
        并记录日志，事务回滚。
        """
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        rows = [_good_row()]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", cv_project)
        staging_id = save_staging(parse_result, content, cv_planner, cv_project, cv_team.pk, "张三")

        client = Client()
        _login_and_set_project(client, cv_planner, cv_project)

        with patch(
            "apps.planning.services.import_demand_plan.confirm_import",
            side_effect=RuntimeError("unexpected db failure"),
        ):
            resp = client.post(
                f"/planning/import/confirm/{staging_id}/",
                {},
                HTTP_X_REQUESTED_WITH="XMLHttpRequest",
                HTTP_ACCEPT="application/json",
            )

        assert resp.status_code == 500
        assert "application/json" in resp["Content-Type"]
        data = resp.json()
        assert data["ok"] is False
        assert "服务器内部错误" in data["error"]
        assert "错误编号" in data["error"]

        assert DemandPlan.objects.count() == 0
        assert DemandPlanImportBatch.objects.count() == 0
