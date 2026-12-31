"""缺陷修复测试：理论重量换算不依赖 MaterialUnitConversion 记录。

问题：种子导入只在 MaterialVariety.default_theoretical_weight 存理论重量，
不创建 MaterialUnitConversion 记录。但 compute_conversion_hint() 依赖
MaterialUnitConversion，导致导入预览提示"没有换算数据"。

修复后：compute_conversion_hint() 直接通过 get_theoretical_weight() 读取
理论重量，使用 variety.site_unit 作为现场单位，不再依赖 MaterialUnitConversion。
"""

from decimal import Decimal

import pytest

from apps.core.models import (
    DictMaterialTexture,
    MaterialMaster,
    MaterialVariety,
    StandardReference,
)
from apps.core.services.units import compute_conversion_hint, judge_import_row_unit


@pytest.fixture
def std_ref(db):
    return StandardReference.objects.create(
        standard_no="GB/T 8163-2018",
        standard_family_code="GB 8163",
        standard_name="输送流体用无缝钢管",
    )


@pytest.fixture
def seamless_pipe_no_conv_record(std_ref):
    """无缝钢管 Φ159×6，只有 default_theoretical_weight，没有 MaterialUnitConversion。"""
    variety = MaterialVariety.objects.create(
        name="无缝钢管",
        spec_model="Φ159×6",
        base_unit="千克",
        site_unit="米",
        default_theoretical_weight=Decimal("22.6379"),
    )
    texture = DictMaterialTexture.objects.create(texture_name="20")
    m = MaterialMaster(variety=variety, material_texture=texture, standard_reference=std_ref)
    m.save()
    return m


@pytest.fixture
def seamless_pipe_with_override(std_ref):
    """具体物资有 theoretical_weight_override，品种没有 default_theoretical_weight。"""
    variety = MaterialVariety.objects.create(
        name="无缝钢管",
        spec_model="Φ219×8",
        base_unit="千克",
        site_unit="米",
    )
    texture = DictMaterialTexture.objects.create(texture_name="20G")
    m = MaterialMaster(
        variety=variety,
        material_texture=texture,
        standard_reference=std_ref,
        theoretical_weight_override=Decimal("41.1700"),
    )
    m.save()
    return m


@pytest.mark.django_db
class TestConversionWithoutUnitConversionRecord:
    def test_default_theoretical_weight_gives_conversion(self, seamless_pipe_no_conv_record):
        """品种有 default_theoretical_weight 时，应能计算折算值。"""
        result = compute_conversion_hint(Decimal("100"), "米", seamless_pipe_no_conv_record)
        assert result is not None, "有理论重量时应能折算"
        assert result["suggested_qty"] == Decimal("2263.790")
        assert "22.6379" in result["hint"]

    def test_override_weight_gives_conversion(self, seamless_pipe_with_override):
        """具体物资有 theoretical_weight_override 时，应能折算。"""
        result = compute_conversion_hint(Decimal("10"), "米", seamless_pipe_with_override)
        assert result is not None
        assert result["suggested_qty"] == Decimal("411.700")

    def test_judge_import_row_suggests_qty(self, seamless_pipe_no_conv_record):
        """judge_import_row_unit 应返回 suggested_qty 而不是'没有换算数据'。"""
        result = judge_import_row_unit(Decimal("100"), "米", seamless_pipe_no_conv_record)
        assert result["needs_qty_confirm"] is True
        assert result["suggested_qty"] == Decimal("2263.790")
        assert "没有换算数据" not in result["hint"]
        assert "折算约" in result["hint"]

    def test_unit_mismatch_still_no_conversion(self, seamless_pipe_no_conv_record):
        """Excel 单位不是 site_unit 时，仍不折算。"""
        result = compute_conversion_hint(Decimal("100"), "根", seamless_pipe_no_conv_record)
        assert result is None

    def test_no_theoretical_weight_no_conversion(self, std_ref):
        """品种和具体物资都没有理论重量时，不折算。"""
        variety = MaterialVariety.objects.create(
            name="测试物资",
            spec_model="test_spec",
            base_unit="千克",
            site_unit="米",
        )
        texture = DictMaterialTexture.objects.create(texture_name="test_texture")
        m = MaterialMaster(variety=variety, material_texture=texture, standard_reference=std_ref)
        m.save()
        result = compute_conversion_hint(Decimal("100"), "米", m)
        assert result is None
