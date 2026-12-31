"""合同列表页：没填合同号、没填集团系统采购编号的合同也要能筛选。

和采购汇总同一个毛病：筛选选项来自 distinct 值并丢掉空值，页面上显示"—"的行
在下拉里没有选项；即使传值进去也是按 __in 过滤，空值行永远匹配不上。
约定用哨兵值 EMPTY_FILTER_VALUE 表示"空"，下拉里显示中文标签。
"""

from __future__ import annotations

import pytest

from apps.core.models import Supplier
from apps.procurement.models import (
    ContractType,
    PricingMethod,
    ProcurementContract,
    ProcurementSource,
)
from apps.procurement.services.column_filters import (
    EMPTY_CONTRACT_NO_LABEL,
    EMPTY_FILTER_VALUE,
    EMPTY_GROUP_NO_LABEL,
)

pytestmark = pytest.mark.django_db

LIST_URL = "/procurement/contract/"
OPTIONS_URL = "/procurement/api/contract-filter-options/"


def _make_contract(project, user, supplier, *, contract_no=None, group_no=None, subject="测试合同"):
    return ProcurementContract.objects.create(
        project=project,
        created_by=user,
        contract_type=ContractType.NORMAL,
        supplier=supplier,
        procurement_source=ProcurementSource.PROJECT_SELF,
        contract_subject=subject,
        pricing_method=PricingMethod.FIXED_UNIT,
        contract_no=contract_no,
        group_system_purchase_no=group_no,
    )


@pytest.fixture
def contracts(project, planner_user):
    supplier_a = Supplier.objects.create(supplier_name="供应商A")
    supplier_b = Supplier.objects.create(supplier_name="供应商B")
    full = _make_contract(
        project,
        planner_user,
        supplier_a,
        contract_no="HT-001",
        group_no="JT-001",
        subject="合同号集团号都填了",
    )
    no_group = _make_contract(
        project, planner_user, supplier_b, contract_no="HT-002", group_no=None, subject="只有合同号"
    )
    empty = _make_contract(project, planner_user, supplier_b, contract_no=None, group_no=None, subject="两个都没填")
    return {"full": full, "no_group": no_group, "empty": empty, "supplier_a": supplier_a, "supplier_b": supplier_b}


def _login(client, user, project):
    client.force_login(user)
    session = client.session
    session["current_project_id"] = project.pk
    session.save()


def _subjects(response) -> set[str]:
    return {c.contract_subject for c in response.context["contracts"]}


def _options(client, column, **params):
    resp = client.get(OPTIONS_URL, {"column": column, **params})
    assert resp.status_code == 200
    return resp.json()["values"]


class TestContractListEmptyFilters:
    def test_filter_by_no_group_no(self, client, planner_user, project, contracts):
        _login(client, planner_user, project)
        resp = client.get(LIST_URL, {"group_system_purchase_no": EMPTY_FILTER_VALUE})
        assert _subjects(resp) == {"只有合同号", "两个都没填"}

    def test_filter_by_real_group_no_still_works(self, client, planner_user, project, contracts):
        _login(client, planner_user, project)
        resp = client.get(LIST_URL, {"group_system_purchase_no": "JT-001"})
        assert _subjects(resp) == {"合同号集团号都填了"}

    def test_filter_by_mixed_group_nos(self, client, planner_user, project, contracts):
        _login(client, planner_user, project)
        resp = client.get(
            LIST_URL,
            [("group_system_purchase_no", "JT-001"), ("group_system_purchase_no", EMPTY_FILTER_VALUE)],
        )
        assert len(_subjects(resp)) == 3

    def test_filter_by_no_contract_no(self, client, planner_user, project, contracts):
        _login(client, planner_user, project)
        resp = client.get(LIST_URL, {"contract_no": EMPTY_FILTER_VALUE})
        assert _subjects(resp) == {"两个都没填"}

    def test_filter_by_no_contract_no_and_real_value(self, client, planner_user, project, contracts):
        _login(client, planner_user, project)
        resp = client.get(LIST_URL, [("contract_no", "HT-001"), ("contract_no", EMPTY_FILTER_VALUE)])
        assert _subjects(resp) == {"合同号集团号都填了", "两个都没填"}


class TestContractFilterOptions:
    def test_group_no_options_include_empty(self, client, planner_user, project, contracts):
        _login(client, planner_user, project)
        values = _options(client, "group_system_purchase_no")
        assert {"value": "JT-001", "label": "JT-001"} in values
        assert {"value": EMPTY_FILTER_VALUE, "label": EMPTY_GROUP_NO_LABEL} in values

    def test_contract_no_options_include_empty(self, client, planner_user, project, contracts):
        _login(client, planner_user, project)
        values = _options(client, "contract_no")
        assert {"value": "HT-001", "label": "HT-001"} in values
        assert {"value": EMPTY_FILTER_VALUE, "label": EMPTY_CONTRACT_NO_LABEL} in values

    def test_no_empty_option_when_all_filled(self, client, planner_user, project, contracts):
        _login(client, planner_user, project)
        contracts["no_group"].group_system_purchase_no = "JT-002"
        contracts["no_group"].save()
        contracts["empty"].group_system_purchase_no = "JT-003"
        contracts["empty"].contract_no = "HT-003"
        contracts["empty"].save()

        assert all(v["value"] != EMPTY_FILTER_VALUE for v in _options(client, "group_system_purchase_no"))
        assert all(v["value"] != EMPTY_FILTER_VALUE for v in _options(client, "contract_no"))

    def test_other_column_options_follow_empty_filter(self, client, planner_user, project, contracts):
        """联动：选了"无集团系统采购编号"后，供方列只剩这两份合同的供应商。"""
        _login(client, planner_user, project)
        labels = [v["label"] for v in _options(client, "supplier", group_system_purchase_no=EMPTY_FILTER_VALUE)]
        assert labels == ["供应商B"]


class TestContractListPage:
    def test_page_options_include_empty(self, client, planner_user, project, contracts):
        _login(client, planner_user, project)
        resp = client.get(LIST_URL)
        assert {"value": EMPTY_FILTER_VALUE, "label": EMPTY_GROUP_NO_LABEL} in resp.context["options"]["group_nos"]
        assert {"value": EMPTY_FILTER_VALUE, "label": EMPTY_CONTRACT_NO_LABEL} in resp.context["options"][
            "contract_nos"
        ]
        content = resp.content.decode()
        assert f'value="{EMPTY_FILTER_VALUE}"' in content
        assert EMPTY_GROUP_NO_LABEL in content
        assert EMPTY_CONTRACT_NO_LABEL in content

    def test_active_filter_tag_shows_label(self, client, planner_user, project, contracts):
        _login(client, planner_user, project)
        resp = client.get(LIST_URL, {"group_system_purchase_no": EMPTY_FILTER_VALUE})
        assert f"集团编号: {EMPTY_GROUP_NO_LABEL}" in resp.content.decode()
