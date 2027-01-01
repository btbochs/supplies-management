"""T5e：全量 URL 遍历权限测试。

覆盖：两名计划员、两名仓库管理员互不可见；信息管理员采购计划只读；
代办授权的起止；未授权用户对所有写入口的拒绝；列表/详情/筛选取值/导出的可见范围。
新增业务 URL 必须归入本文件的清单之一，否则 TestUrlAccounted 会失败。
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.contrib.auth.models import Group, User
from django.contrib.contenttypes.models import ContentType
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.urls import URLPattern, URLResolver, get_resolver
from django.utils import timezone

from apps.attachments.models import AttachmentType
from apps.attachments.services.attachment import upload_attachment
from apps.core.models import (
    DelegationGrant,
    DelegationRole,
    DrawingInfo,
    MaterialVariety,
    PlannerKeeperLink,
    Project,
    ProjectStatus,
    Supplier,
    SupplierStatus,
    Team,
    TeamDiscipline,
)
from apps.planning.models import DemandPlan, DemandPlanImportBatch, DemandPlanItem, DemandPlanStatus
from apps.planning.services.demand_plan import submit_plan
from apps.procurement.models import (
    ContractStatus,
    ContractType,
    PricingMethod,
    ProcurementPlanStatus,
    ProcurementSource,
)
from apps.procurement.services.contract import create_contract
from apps.procurement.services.procurement_plan import create_procurement_plan_from_demands, mark_reported

pytestmark = pytest.mark.django_db


def _make_user(username, group_name=None):
    user = User.objects.create_user(username=username, password="x", is_staff=True)
    if group_name:
        user.groups.add(Group.objects.get(name=group_name))
    return user


@pytest.fixture
def t_project(db):
    return Project.objects.create(project_name="遍历项目", project_code="TRV", status=ProjectStatus.ACTIVE)


@pytest.fixture
def t_team(t_project):
    return Team.objects.create(project=t_project, team_name="遍历班组", leader="张三", discipline=TeamDiscipline.CIVIL)


@pytest.fixture
def t_drawing(t_project):
    return DrawingInfo.objects.create(project=t_project, drawing_no="DWG-TRV", purpose="主体")


@pytest.fixture
def t_material(db):
    variety = MaterialVariety.objects.create(name="遍历钢管", spec_model="Φ133×5", base_unit="米")
    return variety.concrete_materials.create()


@pytest.fixture
def t_supplier(db):
    return Supplier.objects.create(supplier_name="遍历供应商", status=SupplierStatus.QUALIFIED)


@pytest.fixture
def planner1(db):
    return _make_user("trv_planner1", "计划员")


@pytest.fixture
def planner2(db):
    return _make_user("trv_planner2", "计划员")


@pytest.fixture
def keeper1(db):
    return _make_user("trv_keeper1", "仓库管理员")


@pytest.fixture
def keeper2(db):
    return _make_user("trv_keeper2", "仓库管理员")


@pytest.fixture
def info1(db):
    return _make_user("trv_info1", "信息管理员")


@pytest.fixture
def manager1(db):
    return _make_user("trv_manager1", "部门主管")


@pytest.fixture
def nobody(db):
    return _make_user("trv_nobody")


@pytest.fixture
def attachment_root(tmp_path, settings):
    root = tmp_path / "attachments_trv"
    root.mkdir()
    settings.ATTACHMENT_ROOT = root
    return root


def _make_demand(project, team, drawing, material, owner, status="submitted", qty=100):
    plan = DemandPlan.objects.create(
        project=project,
        team=team,
        drawing=drawing,
        submitted_by="张三",
        usage_location="主体",
        entered_by=owner,
    )
    item = DemandPlanItem.objects.create(
        demand_plan=plan, line_no=1, material=material, qty=Decimal(qty), unit="米", need_date=date(2026, 12, 1)
    )
    if status == "submitted":
        submit_plan(plan, owner)
    return plan, item


@pytest.fixture
def docs1(t_project, t_team, t_drawing, t_material, t_supplier, planner1, attachment_root):
    """planner1 名下：已提交需求计划、草稿、已上报采购计划、有效合同、附件、导入批次。"""
    dp, dp_item = _make_demand(t_project, t_team, t_drawing, t_material, planner1)
    dp_draft, _ = _make_demand(t_project, t_team, t_drawing, t_material, planner1, status="draft", qty=7)

    variety2 = MaterialVariety.objects.create(name="遍历钢板", spec_model="10mm", base_unit="kg")
    mat2 = variety2.concrete_materials.create()
    dp_b, dp_b_item = _make_demand(t_project, t_team, t_drawing, mat2, planner1, qty=50)

    pp = create_procurement_plan_from_demands(t_project, planner1, [dp_item.pk])
    mark_reported(pp, user=planner1)
    pp_item = pp.items.first()

    contract = create_contract(
        project=t_project,
        user=planner1,
        contract_type=ContractType.NORMAL,
        supplier=t_supplier,
        procurement_source=ProcurementSource.PROJECT_SELF,
        contract_subject="遍历合同",
        pricing_method=PricingMethod.FIXED_UNIT,
        items_data=[
            {
                "procurement_plan_item": pp_item,
                "contracted_qty": Decimal("50"),
                "unit_price_incl_tax": Decimal("100"),
                "tax_rate": Decimal("13"),
            }
        ],
    )

    att = upload_attachment(
        obj=dp,
        user=planner1,
        file_content=b"%PDF-1.4 trv",
        filename="trv.pdf",
        attachment_type=AttachmentType.OTHER,
        project=t_project,
    )

    batch = DemandPlanImportBatch.objects.create(
        project=t_project,
        team=t_team,
        applicant="张三",
        source_file_name="trv.xlsx",
        source_sha256="0" * 64,
        imported_by=planner1,
        total_rows=1,
        imported_rows=1,
        excluded_rows=0,
        demand_plan=dp_b,
        report={"excluded": [{"excel_row": 2, "reason": "测试"}]},
    )

    return {
        "dp": dp,
        "dp_draft": dp_draft,
        "pp": pp,
        "contract": contract,
        "att": att,
        "batch": batch,
    }


@pytest.fixture
def docs2(t_project, t_team, t_drawing, t_material, planner2):
    """planner2 名下的单据（用于互斥断言）。"""
    dp, item = _make_demand(t_project, t_team, t_drawing, t_material, planner2)
    pp = create_procurement_plan_from_demands(t_project, planner2, [item.pk])
    mark_reported(pp, user=planner2)
    return {"dp": dp, "pp": pp}


@pytest.fixture
def links(planner1, planner2, keeper1, keeper2):
    PlannerKeeperLink.objects.create(planner=planner1, keeper=keeper1)
    PlannerKeeperLink.objects.create(planner=planner2, keeper=keeper2)


def _client(user, project):
    client = Client()
    client.force_login(user)
    session = client.session
    session["current_project_id"] = project.id
    session.save()
    return client


# ---------------------------------------------------------------------------
# URL 清单（新增业务 URL 必须归类，否则 TestUrlAccounted 失败）
# ---------------------------------------------------------------------------

WRITE_URLS = {
    "planning:demand_plan_edit",
    "planning:demand_plan_update_group_no",
    "planning:demand_plan_cancel",
    "planning:demand_plan_resubmit",
    "planning:demand_plan_delete",
    "planning:demand_plan_new",
    "planning:import_upload",
    "planning:import_preview",
    "planning:import_confirm",
    "procurement:plan_new",
    "procurement:plan_new_draft",
    "procurement:plan_edit",
    "procurement:plan_add",
    "procurement:plan_update_group_no",
    "procurement:plan_report",
    "procurement:plan_complete",
    "procurement:plan_void",
    "procurement:plan_delete",
    "procurement:contract_new",
    "procurement:contract_edit",
    "procurement:contract_void",
    "attachments:upload",
    "attachments:delete",
}

DOC_READ_URLS = {
    "planning:demand_plan_detail",
    "planning:import_result",
    "planning:import_download_excluded",
    "procurement:plan_detail",
    "procurement:plan_export",
    "procurement:plan_source_attachments",
    "procurement:contract_detail",
    "attachments:list",
    "attachments:download",
    "attachments:preview",
}

LIST_AND_FILTER_URLS = {
    "planning:demand_plan_list",
    "planning:demand_filter_options",
    "procurement:plan_list",
    "procurement:plan_filter_options",
    "procurement:contract_list",
    "procurement:contract_filter_options",
    "procurement:contract_plan_items_api",
    "procurement:summary",
    "procurement:summary_export",
    "procurement:summary_filter_options",
}

GLOBAL_OK_URLS = {
    "planning:project_select",
    "planning:material_search_api",
    "planning:import_download_template",
    "planning:import_unit_hint",
    "procurement:contract_supplier_api",
    "procurement:contract_material_search_api",
    "attachments:xxx_placeholder",
}


def _get_all_url_names():
    resolver = get_resolver()
    names = []

    def _collect(res, prefix=""):
        for pattern in res.url_patterns:
            if isinstance(pattern, URLResolver):
                _collect(pattern, prefix + pattern.pattern.describe())
            elif isinstance(pattern, URLPattern) and pattern.name:
                ns = res.namespace
                names.append(f"{ns}:{pattern.name}" if ns else pattern.name)

    _collect(resolver)
    return names


class TestUrlAccounted:
    def test_all_business_urls_classified(self):
        all_names = set(_get_all_url_names())
        business = {n for n in all_names if n.split(":")[0] in {"planning", "procurement", "attachments"}}
        known = WRITE_URLS | DOC_READ_URLS | LIST_AND_FILTER_URLS | GLOBAL_OK_URLS
        known.discard("attachments:xxx_placeholder")
        unaccounted = business - known
        assert not unaccounted, "以下 URL 未在 T5e 遍历测试清单中声明，请归类并补充测试：\n" + "\n".join(
            sorted(unaccounted)
        )


def _write_targets(docs1):
    """返回 (url, method, data) 列表，全部指向 planner1 的单据。"""
    dp = docs1["dp"]
    pp = docs1["pp"]
    c = docs1["contract"]
    att = docs1["att"]
    dp_ct = ContentType.objects.get_for_model(DemandPlan)
    return [
        (f"/planning/demand-plan/{dp.pk}/edit/", "post", {}),
        (f"/planning/demand-plan/{dp.pk}/group-no/", "post", {"group_system_demand_no": "JT-X"}),
        (f"/planning/demand-plan/{dp.pk}/cancel/", "post", {"reason_type": "other", "reason_desc": "x"}),
        (f"/planning/demand-plan/{dp.pk}/resubmit/", "get", None),
        (f"/planning/demand-plan/{dp.pk}/delete/", "post", {"reason": "删除"}),
        (f"/procurement/plan/{pp.pk}/edit/", "post", {}),
        (f"/procurement/plan/{pp.pk}/add/", "post", {"selected_items": []}),
        (f"/procurement/plan/{pp.pk}/group-no/", "post", {"group_system_no": "J"}),
        (f"/procurement/plan/{pp.pk}/report/", "post", {}),
        (f"/procurement/plan/{pp.pk}/complete/", "post", {}),
        (f"/procurement/plan/{pp.pk}/void/", "post", {"reason": "x"}),
        (f"/procurement/plan/{pp.pk}/delete/", "post", {"reason": "x"}),
        (f"/procurement/contract/{c.pk}/edit/", "post", {}),
        (f"/procurement/contract/{c.pk}/void/", "post", {"void_reason": "x"}),
        (
            "/attachments/upload/",
            "post",
            {
                "content_type_id": dp_ct.pk,
                "object_id": dp.pk,
                "attachment_type": AttachmentType.OTHER,
                "files": [SimpleUploadedFile("w.pdf", b"%PDF-1.4 x", content_type="application/pdf")],
            },
        ),
        (f"/attachments/{att.pk}/delete/", "post", {"reason": "x"}),
    ]


def _assert_docs_unchanged(docs1):
    docs1["dp"].refresh_from_db()
    docs1["pp"].refresh_from_db()
    docs1["contract"].refresh_from_db()
    docs1["att"].refresh_from_db()
    assert docs1["dp"].status == DemandPlanStatus.SUBMITTED
    assert docs1["pp"].status == ProcurementPlanStatus.REPORTED
    assert docs1["contract"].status == ContractStatus.ACTIVE
    assert docs1["att"].is_deleted is False


class TestWriteDenied:
    @pytest.mark.parametrize("who", ["planner2", "keeper1", "keeper2", "info1", "manager1", "nobody"])
    def test_all_write_endpoints_denied(self, who, request, t_project, docs1, links):
        user = request.getfixturevalue(who)
        client = _client(user, t_project)
        for url, method, data in _write_targets(docs1):
            resp = client.post(url, data) if method == "post" else client.get(url)
            assert resp.status_code in (403, 404, 405), f"{who} 访问 {url} 得到 {resp.status_code}"
        _assert_docs_unchanged(docs1)

    def test_info_admin_denied_on_procurement_plan_new(self, t_project, info1):
        client = _client(info1, t_project)
        assert client.get("/procurement/plan/new/").status_code == 403
        assert client.post("/procurement/plan/new/", {}).status_code == 403


class TestDocReadScoped:
    def _read_targets(self, docs1):
        dp = docs1["dp"]
        pp = docs1["pp"]
        c = docs1["contract"]
        att = docs1["att"]
        batch = docs1["batch"]
        dp_ct = ContentType.objects.get_for_model(DemandPlan)
        return [
            f"/planning/demand-plan/{dp.pk}/",
            f"/planning/import/result/{dp.pk}/",
            f"/planning/import/excluded/{batch.pk}/",
            f"/procurement/plan/{pp.pk}/",
            f"/procurement/plan/{pp.pk}/export/",
            f"/procurement/plan/{pp.pk}/source-attachments/",
            f"/procurement/contract/{c.pk}/",
            f"/attachments/list/?content_type_id={dp_ct.pk}&object_id={dp.pk}",
            f"/attachments/{att.pk}/download/",
            f"/attachments/{att.pk}/preview/",
        ]

    @pytest.mark.parametrize("who", ["planner2", "keeper2", "nobody"])
    def test_denied_for_unrelated(self, who, request, t_project, docs1, links):
        user = request.getfixturevalue(who)
        client = _client(user, t_project)
        for url in self._read_targets(docs1):
            resp = client.get(url)
            assert resp.status_code in (403, 404), f"{who} 访问 {url} 得到 {resp.status_code}"

    @pytest.mark.parametrize("who", ["keeper1", "info1", "manager1"])
    def test_allowed_for_authorized(self, who, request, t_project, docs1, links):
        user = request.getfixturevalue(who)
        client = _client(user, t_project)
        for url in self._read_targets(docs1):
            resp = client.get(url)
            assert resp.status_code == 200, f"{who} 访问 {url} 得到 {resp.status_code}"

    def test_keeper_cannot_see_draft(self, t_project, docs1, links, keeper1):
        client = _client(keeper1, t_project)
        draft = docs1["dp_draft"]
        assert client.get(f"/planning/demand-plan/{draft.pk}/").status_code == 404
        content = client.get("/planning/demand-plan/").content.decode()
        assert draft.plan_no not in content
        assert docs1["dp"].plan_no in content


class TestListsMutuallyExclusive:
    def test_planners_isolated(self, t_project, docs1, docs2, planner1, planner2):
        c1 = _client(planner1, t_project)
        content = c1.get("/planning/demand-plan/").content.decode()
        assert docs1["dp"].plan_no in content
        assert docs2["dp"].plan_no not in content
        content = c1.get("/procurement/plan/").content.decode()
        assert docs1["pp"].plan_no in content
        assert docs2["pp"].plan_no not in content

        c2 = _client(planner2, t_project)
        content = c2.get("/planning/demand-plan/").content.decode()
        assert docs2["dp"].plan_no in content
        assert docs1["dp"].plan_no not in content
        content = c2.get("/procurement/plan/").content.decode()
        assert docs2["pp"].plan_no in content
        assert docs1["pp"].plan_no not in content

    def test_keepers_isolated(self, t_project, docs1, docs2, keeper1, keeper2, links):
        k1 = _client(keeper1, t_project)
        content = k1.get("/planning/demand-plan/").content.decode()
        assert docs1["dp"].plan_no in content
        assert docs2["dp"].plan_no not in content

        k2 = _client(keeper2, t_project)
        content = k2.get("/planning/demand-plan/").content.decode()
        assert docs2["dp"].plan_no in content
        assert docs1["dp"].plan_no not in content

    def test_contract_list_isolated(self, t_project, docs1, planner1, planner2):
        c2 = _client(planner2, t_project)
        content = c2.get("/procurement/contract/").content.decode()
        assert docs1["contract"].system_no not in content
        c1 = _client(planner1, t_project)
        content = c1.get("/procurement/contract/").content.decode()
        assert docs1["contract"].system_no in content

    def test_summary_isolated(self, t_project, docs1, planner1, planner2, keeper1, keeper2, links):
        c_no = docs1["contract"].system_no
        assert c_no in _client(planner1, t_project).get("/procurement/summary/").content.decode()
        assert c_no not in _client(planner2, t_project).get("/procurement/summary/").content.decode()
        assert c_no in _client(keeper1, t_project).get("/procurement/summary/").content.decode()
        assert c_no not in _client(keeper2, t_project).get("/procurement/summary/").content.decode()

    def test_filter_options_scoped(self, t_project, docs1, docs2, planner2):
        client = _client(planner2, t_project)
        values = client.get("/planning/api/demand-filter-options/?column=plan_no").json()["values"]
        plan_nos = {v["value"] for v in values}
        assert docs1["dp"].plan_no not in plan_nos
        assert docs2["dp"].plan_no in plan_nos

        values = client.get("/procurement/api/plan-filter-options/?column=plan_no").json()["values"]
        plan_nos = {v["value"] for v in values}
        assert docs1["pp"].plan_no not in plan_nos
        assert docs2["pp"].plan_no in plan_nos

        values = client.get("/procurement/api/contract-filter-options/?column=responsible").json()["values"]
        assert values == []

        values = client.get("/procurement/api/summary-filter-options/?column=contract_no").json()["values"]
        assert values == []

    def test_contract_plan_items_api_scoped(self, t_project, docs1, planner2):
        client = _client(planner2, t_project)
        items = client.get("/procurement/api/contract/plan-items/").json()["items"]
        assert all(row["plan_no"] != docs1["pp"].plan_no for row in items)

    def test_summary_export_scoped(self, t_project, docs1, planner2):
        client = _client(planner2, t_project)
        resp = client.get("/procurement/summary/export/")
        assert resp.status_code == 200
        assert docs1["contract"].system_no.encode() not in resp.content

    def test_plan_export_denied(self, t_project, docs1, planner2, keeper2, links):
        url = f"/procurement/plan/{docs1['pp'].pk}/export/"
        assert _client(planner2, t_project).get(url).status_code == 404
        assert _client(keeper2, t_project).get(url).status_code == 404


class TestDelegationTraversal:
    def _grant(self, planner1, planner2, start_offset=0, end_offset=5):
        today = timezone.localdate()
        return DelegationGrant.objects.create(
            delegator=planner1,
            delegate=planner2,
            role=DelegationRole.PLANNER,
            start_date=today + timedelta(days=start_offset),
            end_date=today + timedelta(days=end_offset),
            created_by=planner1,
        )

    def test_active_delegation_full_access(self, t_project, docs1, planner1, planner2):
        self._grant(planner1, planner2)
        client = _client(planner2, t_project)
        assert client.get(f"/planning/demand-plan/{docs1['dp'].pk}/").status_code == 200
        assert client.get(f"/procurement/plan/{docs1['pp'].pk}/").status_code == 200
        assert client.get(f"/procurement/contract/{docs1['contract'].pk}/").status_code == 200
        content = client.get("/planning/demand-plan/").content.decode()
        assert docs1["dp"].plan_no in content
        # 可改：修改集团编号（已提交计划的状态跟踪字段）
        resp = client.post(f"/planning/demand-plan/{docs1['dp'].pk}/group-no/", {"group_system_demand_no": "JT-DEL"})
        assert resp.status_code == 302
        docs1["dp"].refresh_from_db()
        assert docs1["dp"].group_system_demand_no == "JT-DEL"

    def test_not_started_denied(self, t_project, docs1, planner1, planner2):
        self._grant(planner1, planner2, start_offset=1)
        client = _client(planner2, t_project)
        assert client.get(f"/planning/demand-plan/{docs1['dp'].pk}/").status_code == 404

    def test_ended_readonly_if_touched(self, t_project, docs1, planner1, planner2):
        grant = self._grant(planner1, planner2, start_offset=-2, end_offset=5)
        client = _client(planner2, t_project)
        # 代办期内经手
        assert client.get(f"/planning/demand-plan/{docs1['dp'].pk}/").status_code == 200
        from apps.core.services.staff import record_operation

        record_operation(docs1["dp"], planner2, "edit")
        # 提前结束
        grant.end_early(timezone.localdate() - timedelta(days=1))

        client = _client(planner2, t_project)
        # 经手过的仍可见
        assert client.get(f"/planning/demand-plan/{docs1['dp'].pk}/").status_code == 200
        # 但不可改
        resp = client.post(f"/planning/demand-plan/{docs1['dp'].pk}/group-no/", {"group_system_demand_no": "JT-X2"})
        assert resp.status_code == 403
        # 未从未经手、非自己负责的单据不可见
        assert client.get(f"/procurement/contract/{docs1['contract'].pk}/").status_code == 404

    def test_ended_untouched_invisible(self, t_project, docs1, planner1, planner2):
        grant = self._grant(planner1, planner2, start_offset=-2, end_offset=5)
        grant.end_early(timezone.localdate() - timedelta(days=1))
        client = _client(planner2, t_project)
        assert client.get(f"/planning/demand-plan/{docs1['dp'].pk}/").status_code == 404
