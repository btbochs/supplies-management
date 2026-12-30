"""缺陷修复测试：物资搜索下拉不显示重复、别名匹配正确。

问题：
1. 搜索 API 用 MaterialAlias（种子导入后为空），不用 MaterialVarietyAlias（31 条）。
2. 搜索结果下拉的 renderResults 把物资信息分成两行显示，导致部分物资的
   规格材质标准行看起来显示两遍。

修复后：
1. 搜索 API 同时搜索 MaterialVarietyAlias（按规范化品名匹配）。
2. 匹配到别名时，结果中增加 alias_hint 字段（"别名：xxx"）。
3. 搜索结果保证每个物资只出现一次（.distinct()）。
"""

import json
from decimal import Decimal

import pytest
from django.test import RequestFactory

from apps.core.models import (
    DictMaterialTexture,
    MaterialMaster,
    MaterialVariety,
    MaterialVarietyAlias,
    StandardReference,
)
from apps.planning.views import material_search_api


@pytest.fixture
def std_ref(db):
    return StandardReference.objects.create(
        standard_no="GB/T 8163-2018",
        standard_family_code="GB 8163",
        standard_name="输送流体用无缝钢管",
    )


@pytest.fixture
def variety_seamless(db):
    return MaterialVariety.objects.create(
        name="无缝钢管",
        spec_model="Φ159×6",
        base_unit="千克",
        site_unit="米",
        default_theoretical_weight=Decimal("22.6379"),
    )


@pytest.fixture
def material_seamless(variety_seamless, std_ref):
    texture = DictMaterialTexture.objects.create(texture_name="20")
    m = MaterialMaster(variety=variety_seamless, material_texture=texture, standard_reference=std_ref)
    m.save()
    return m


@pytest.fixture
def alias_seamless(variety_seamless):
    return MaterialVarietyAlias.objects.create(name="无缝钢管", alias_name="无缝管")


@pytest.fixture
def user(db):
    from django.contrib.auth.models import User

    u = User.objects.create_user(username="test_search_user", password="test")
    return u


def _search(user, query):
    factory = RequestFactory()
    req = factory.get(f"/api/?q={query}")
    req.user = user
    resp = material_search_api(req)
    return json.loads(resp.content)


@pytest.mark.django_db
class TestMaterialSearchNoDuplicates:
    def test_no_duplicate_results(self, user, material_seamless):
        results = _search(user, "无缝")
        codes = [r["code"] for r in results]
        assert len(codes) == len(set(codes)), "搜索结果不应包含重复物资"

    def test_single_result_per_material(self, user, material_seamless, std_ref):
        variety = material_seamless.variety
        texture = DictMaterialTexture.objects.get(texture_name="20")
        std2 = StandardReference.objects.create(
            standard_no="GB/T 8162-2018",
            standard_family_code="GB 8162",
            standard_name="结构用无缝钢管",
        )
        m2 = MaterialMaster(variety=variety, material_texture=texture, standard_reference=std2)
        m2.save()

        results = _search(user, "无缝")
        codes = [r["code"] for r in results]
        assert len(codes) == len(set(codes)), "同品种不同标准的物资不应重复"
        assert len(results) == 2


@pytest.mark.django_db
class TestMaterialSearchAlias:
    def test_alias_search_uses_variety_alias(self, user, material_seamless, alias_seamless):
        results = _search(user, "无缝管")
        assert len(results) >= 1, "搜索别名应能找到物资"
        assert results[0]["code"] == material_seamless.material_code

    def test_alias_match_adds_hint(self, user, material_seamless, alias_seamless):
        results = _search(user, "无缝管")
        assert len(results) >= 1
        matched = [r for r in results if r["code"] == material_seamless.material_code]
        assert len(matched) == 1
        assert matched[0].get("alias_hint") == "别名：无缝管"

    def test_direct_match_no_alias_hint(self, user, material_seamless, alias_seamless):
        results = _search(user, "无缝钢管")
        matched = [r for r in results if r["code"] == material_seamless.material_code]
        assert len(matched) == 1
        assert matched[0].get("alias_hint", "") == ""

    def test_alias_and_direct_match_same_material_no_duplicate(self, user, material_seamless, alias_seamless):
        results = _search(user, "无缝")
        codes = [r["code"] for r in results]
        assert codes.count(material_seamless.material_code) == 1
