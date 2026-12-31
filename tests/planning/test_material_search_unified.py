"""T5d 第 6 条：需求计划（含导入预览）和合同的物资搜索接口走同一个搜索函数。

同一个关键词在两个接口必须返回同样的物资；压力等级要能搜到（"PN16" 和 "PN 16"）。
"""

from __future__ import annotations

import pytest
from django.test import Client
from django.urls import reverse

from apps.core.models import (
    DictMaterialTexture,
    DictPressureGrade,
    MaterialMaster,
    MaterialVariety,
    MaterialVarietyAlias,
    StandardReference,
)
from apps.core.services.material import create_concrete_material

pytestmark = pytest.mark.django_db

QUERIES = [
    "PN16",
    "PN 16",
    "pn25",
    "弯头",
    "弯管",
    "219x8",
    "GB 12459",
    "弯头 PN16",
    "20 PN25",
]


@pytest.fixture
def elbow_materials(db):
    std = StandardReference.objects.create(
        standard_family_code="GB 12459",
        standard_no="GB/T 12459-2017",
        standard_name="钢制对焊无缝管件",
    )
    pn16 = DictPressureGrade.objects.create(system="PN", grade="16")
    pn25 = DictPressureGrade.objects.create(system="PN", grade="25")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    variety = MaterialVariety.objects.create(name="弯头", spec_model="Φ219×8", base_unit="个")
    m16 = create_concrete_material(
        variety=variety, material_texture=texture, pressure_grade=pn16, standard_reference=std
    )
    m25 = create_concrete_material(
        variety=variety, material_texture=texture, pressure_grade=pn25, standard_reference=std
    )
    MaterialVarietyAlias.objects.create(name="弯头", alias_name="弯管")
    return {"m16": m16, "m25": m25}


def _planning_ids(client, query):
    response = client.get(reverse("planning:material_search_api"), {"q": query})
    assert response.status_code == 200
    return [item["id"] for item in response.json()]


def _contract_ids(client, query):
    response = client.get(reverse("procurement:contract_material_search_api"), {"q": query})
    assert response.status_code == 200
    return [item["id"] for item in response.json()["results"]]


def _login(client, user, project):
    client.force_login(user)
    session = client.session
    session["current_project_id"] = project.id
    session.save()


class TestPlanningSearchPressureGrade:
    def test_search_pn16_no_space(self, planner_user, elbow_materials):
        client = Client()
        client.force_login(planner_user)
        ids = _planning_ids(client, "PN16")
        assert ids == [elbow_materials["m16"].id]

    def test_search_pn16_with_space(self, planner_user, elbow_materials):
        client = Client()
        client.force_login(planner_user)
        ids = _planning_ids(client, "PN 16")
        assert ids == [elbow_materials["m16"].id]

    def test_search_alias(self, planner_user, elbow_materials):
        client = Client()
        client.force_login(planner_user)
        response = client.get(reverse("planning:material_search_api"), {"q": "弯管"})
        data = response.json()
        assert {item["id"] for item in data} == {elbow_materials["m16"].id, elbow_materials["m25"].id}
        assert all(item["alias_hint"] == "别名：弯管" for item in data)

    def test_result_carries_display_text(self, planner_user, elbow_materials):
        client = Client()
        client.force_login(planner_user)
        data = client.get(reverse("planning:material_search_api"), {"q": "PN16"}).json()
        assert data[0]["display"] == f"{elbow_materials['m16'].material_code} 弯头 Φ219×8 20 PN 16 GB/T 12459-2017"


class TestContractSearchPressureGrade:
    def test_search_pn16_no_space(self, planner_user, project, elbow_materials):
        client = Client()
        _login(client, planner_user, project)
        assert _contract_ids(client, "PN16") == [elbow_materials["m16"].id]

    def test_search_pn16_with_space(self, planner_user, project, elbow_materials):
        client = Client()
        _login(client, planner_user, project)
        assert _contract_ids(client, "PN 16") == [elbow_materials["m16"].id]

    def test_search_texture_and_standard(self, planner_user, project, elbow_materials):
        client = Client()
        _login(client, planner_user, project)
        expected = {elbow_materials["m16"].id, elbow_materials["m25"].id}
        assert set(_contract_ids(client, "20")) == expected
        assert set(_contract_ids(client, "GB/T 12459-2017")) == expected


class TestBothEndpointsAgree:
    """两个接口用同一个搜索函数，同一关键词结果一致。"""

    @pytest.mark.parametrize("query", QUERIES)
    def test_same_results(self, planner_user, project, elbow_materials, query):
        client = Client()
        _login(client, planner_user, project)
        planning_ids = sorted(_planning_ids(client, query))
        contract_ids = sorted(_contract_ids(client, query))
        assert planning_ids == contract_ids
        assert planning_ids, f"关键词 {query} 应该能搜到物资"


class TestMaterialMasterUniqueness:
    def test_no_duplicate_rows(self, planner_user, elbow_materials):
        """一个物资命中多个字段（名称+别名）时只出现一次。"""
        client = Client()
        client.force_login(planner_user)
        data = client.get(reverse("planning:material_search_api"), {"q": "弯"}).json()
        ids = [item["id"] for item in data]
        assert len(ids) == len(set(ids))
        assert MaterialMaster.objects.filter(variety__name="弯头").count() == 2
        assert MaterialVariety.objects.filter(name="弯头").count() == 1
