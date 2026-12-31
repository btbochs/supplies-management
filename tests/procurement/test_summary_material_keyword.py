"""T5d 第 6 条：采购汇总的物资关键词筛选也走统一搜索函数（能按压力等级筛选）。"""

from __future__ import annotations

from decimal import Decimal

import pytest

from apps.core.models import (
    DictMaterialTexture,
    DictPressureGrade,
    MaterialVariety,
    StandardReference,
    Supplier,
)
from apps.core.services.material import create_concrete_material
from apps.procurement.models import (
    ContractType,
    PricingMethod,
    ProcurementPlan,
    ProcurementPlanItem,
    ProcurementPlanStatus,
    ProcurementSource,
    TeamDiscipline,
)
from apps.procurement.services.contract import create_contract
from apps.procurement.services.summary import build_summary

pytestmark = pytest.mark.django_db


@pytest.fixture
def supplier(db):
    return Supplier.objects.create(supplier_name="汇总筛选供应商")


@pytest.fixture
def elbow_contracts(project, planner_user, supplier):
    """同一品种、不同压力等级的两条合同明细。"""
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

    plan = ProcurementPlan.objects.create(
        project=project, created_by=planner_user, status=ProcurementPlanStatus.REPORTED
    )
    rows = {}
    for line_no, material in ((1, m16), (2, m25)):
        plan_item = ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            line_no=line_no,
            material=material,
            discipline=TeamDiscipline.INSTALLATION,
            qty_needed_total=Decimal("10"),
            qty_from_stock=Decimal("0"),
            qty_to_purchase=Decimal("10"),
            unit="个",
        )
        contract = create_contract(
            project=project,
            user=planner_user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="管件合同",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[
                {
                    "procurement_plan_item": plan_item,
                    "contracted_qty": Decimal("10"),
                    "unit_price_incl_tax": "100.00",
                    "tax_rate": 13,
                }
            ],
        )
        rows[material.material_code] = contract
    return {"m16": m16, "m25": m25}


def _material_codes(result):
    return [row["material_display"].split(" ")[0] for row in result["table_rows"]]


class TestSummaryMaterialKeyword:
    def test_no_keyword_returns_both(self, project, elbow_contracts):
        result = build_summary(project)
        assert len(result["table_rows"]) == 2

    def test_keyword_pn16_without_space(self, project, elbow_contracts):
        result = build_summary(project, material_keyword="PN16")
        assert _material_codes(result) == [elbow_contracts["m16"].material_code]

    def test_keyword_pn16_with_space(self, project, elbow_contracts):
        result = build_summary(project, material_keyword="PN 16")
        assert _material_codes(result) == [elbow_contracts["m16"].material_code]

    def test_keyword_alias_and_texture(self, project, elbow_contracts):
        result = build_summary(project, material_keyword="20")
        assert len(result["table_rows"]) == 2

    def test_keyword_no_match(self, project, elbow_contracts):
        result = build_summary(project, material_keyword="PN100")
        assert result["table_rows"] == []
