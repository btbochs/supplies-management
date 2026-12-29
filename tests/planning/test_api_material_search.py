"""T3b: 物资搜索 API 测试。"""

import pytest
from django.test import Client
from django.urls import reverse

from apps.core.models import (
    DictMaterialTexture,
    MaterialAlias,
    MaterialMaster,
    MaterialStatus,
    MaterialVariety,
    StandardReference,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def materials(db):
    """创建测试物资数据。"""
    std1 = StandardReference.objects.create(
        standard_family_code="GB 8163",
        standard_no="GB/T 8163-2018",
        standard_name="输送流体用无缝钢管",
    )
    std2 = StandardReference.objects.create(
        standard_family_code="GB 1499.2",
        standard_no="GB 1499.2-2024",
        standard_name="钢筋混凝土用钢",
    )

    v1 = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
    t1 = DictMaterialTexture.objects.create(texture_name="20")
    m1 = MaterialMaster.objects.create(variety=v1, material_texture=t1, standard_reference=std1)

    v2 = MaterialVariety.objects.create(name="螺纹钢", spec_model="HRB400 Φ16", base_unit="kg")
    t2 = DictMaterialTexture.objects.create(texture_name="HRB400")
    m2 = MaterialMaster.objects.create(variety=v2, material_texture=t2, standard_reference=std2)

    v3 = MaterialVariety.objects.create(name="钢板", spec_model="δ10", base_unit="kg")
    t3 = DictMaterialTexture.objects.create(texture_name="Q235B")
    m3 = MaterialMaster.objects.create(variety=v3, material_texture=t3)

    v4 = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ108×4", base_unit="米")
    t4 = DictMaterialTexture.objects.get(texture_name="20")
    m4 = MaterialMaster.objects.create(
        variety=v4, material_texture=t4, standard_reference=std1, status=MaterialStatus.DISABLED
    )

    MaterialAlias.objects.create(variety=v1, alias_name="钢管")
    MaterialAlias.objects.create(variety=v2, alias_name="钢筋")

    return {"m1": m1, "m2": m2, "m3": m3, "m4": m4}


class TestMaterialSearchAPI:
    """测试物资搜索 API。"""

    def test_search_by_name(self, planner_user, materials):
        """按名称搜索。"""
        client = Client()
        client.force_login(planner_user)
        response = client.get(reverse("planning:material_search_api") + "?q=无缝")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["id"] == materials["m1"].id
        assert data[0]["name"] == "无缝钢管"

    def test_search_by_spec_model(self, planner_user, materials):
        """按规格型号搜索。"""
        client = Client()
        client.force_login(planner_user)
        response = client.get(reverse("planning:material_search_api") + "?q=159")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["id"] == materials["m1"].id

    def test_search_by_material_texture(self, planner_user, materials):
        """按材质搜索。"""
        client = Client()
        client.force_login(planner_user)
        response = client.get(reverse("planning:material_search_api") + "?q=HRB400")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["id"] == materials["m2"].id

    def test_search_by_standard_no(self, planner_user, materials):
        """按标准号搜索。"""
        client = Client()
        client.force_login(planner_user)
        response = client.get(reverse("planning:material_search_api") + "?q=8163")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["id"] == materials["m1"].id

    def test_search_by_material_code(self, planner_user, materials):
        """按物资编码搜索。"""
        client = Client()
        client.force_login(planner_user)
        code = materials["m1"].material_code
        response = client.get(reverse("planning:material_search_api") + f"?q={code}")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["id"] == materials["m1"].id

    def test_search_by_alias(self, planner_user, materials):
        """按别名搜索。"""
        client = Client()
        client.force_login(planner_user)
        response = client.get(reverse("planning:material_search_api") + "?q=钢管")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["id"] == materials["m1"].id

    def test_multi_keyword_search(self, planner_user, materials):
        """多关键词搜索（空格分隔，AND 逻辑）。"""
        client = Client()
        client.force_login(planner_user)
        response = client.get(reverse("planning:material_search_api") + "?q=无缝 159")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["id"] == materials["m1"].id

        # 不匹配的关键词组合
        response = client.get(reverse("planning:material_search_api") + "?q=无缝 钢筋")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 0

    def test_normalization_phi(self, planner_user, materials):
        """Φ/φ/Ø 等价匹配。"""
        client = Client()
        client.force_login(planner_user)

        # 搜索 φ 应该匹配 Φ
        response = client.get(reverse("planning:material_search_api") + "?q=φ159")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["id"] == materials["m1"].id

        # 搜索 Ø 应该匹配 Φ
        response = client.get(reverse("planning:material_search_api") + "?q=Ø159")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["id"] == materials["m1"].id

    def test_normalization_multiply(self, planner_user, materials):
        """×/x/* 等价匹配。"""
        client = Client()
        client.force_login(planner_user)

        # 搜索 x 应该匹配 ×
        response = client.get(reverse("planning:material_search_api") + "?q=159x6")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["id"] == materials["m1"].id

        # 搜索 * 应该匹配 ×
        response = client.get(reverse("planning:material_search_api") + "?q=159*6")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["id"] == materials["m1"].id

    def test_exclude_disabled(self, planner_user, materials):
        """排除停用物资。"""
        client = Client()
        client.force_login(planner_user)
        # 搜索 Φ108 应该匹配 m4，但 m4 是停用状态，不应返回
        response = client.get(reverse("planning:material_search_api") + "?q=108")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 0

    def test_limit_results(self, planner_user, db):
        """限制返回结果数量为 50 条。"""
        from apps.core.models import DictMaterialTexture, MaterialVariety

        std = StandardReference.objects.create(
            standard_family_code="GB 8163",
            standard_no="GB/T 8163-2018",
            standard_name="输送流体用无缝钢管",
        )
        texture = DictMaterialTexture.objects.create(texture_name="Q235")
        for i in range(60):
            variety = MaterialVariety.objects.create(name=f"测试物资{i}", spec_model=f"规格{i}", base_unit="个")
            MaterialMaster.objects.create(
                variety=variety, material_texture=texture, standard_reference=std, status=MaterialStatus.ACTIVE
            )

        client = Client()
        client.force_login(planner_user)
        response = client.get(reverse("planning:material_search_api") + "?q=测试")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 50  # 最多返回 50 条

    def test_require_login(self, db):
        """未登录时返回 302 重定向。"""
        client = Client()
        response = client.get(reverse("planning:material_search_api") + "?q=无缝")
        assert response.status_code == 302  # 重定向到登录页

    def test_empty_query(self, planner_user, materials):
        """空查询返回空结果。"""
        client = Client()
        client.force_login(planner_user)
        response = client.get(reverse("planning:material_search_api") + "?q=")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 0

    def test_no_query_param(self, planner_user, materials):
        """无 q 参数返回空结果。"""
        client = Client()
        client.force_login(planner_user)
        response = client.get(reverse("planning:material_search_api"))
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 0

    def test_response_format(self, planner_user, materials):
        """测试返回数据格式。"""
        client = Client()
        client.force_login(planner_user)
        response = client.get(reverse("planning:material_search_api") + "?q=无缝")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        item = data[0]
        assert "id" in item
        assert "code" in item
        assert "name" in item
        assert "spec" in item
        assert "texture" in item
        assert "standard" in item
        assert "unit" in item
        assert item["code"] == materials["m1"].material_code
        assert item["name"] == "无缝钢管"
        assert item["spec"] == "Φ159×6"
        assert item["texture"] == "20"
        assert item["standard"] == "GB/T 8163-2018"
        assert item["unit"] == "米"
