/**
 * 合同金额计算函数
 * 使用 Decimal.js 进行精确的十进制运算，避免浮点数误差
 */

function decRound2(val) {
  return new Decimal(val).toDecimalPlaces(2, Decimal.ROUND_HALF_UP);
}

function decRound6(val) {
  return new Decimal(val).toDecimalPlaces(6, Decimal.ROUND_HALF_UP);
}

/**
 * 计算单行合同明细的金额
 * @param {number|string} qty - 合同数量
 * @param {number|string} unitPriceInclTax - 含税单价
 * @param {number|string} taxRate - 税率（百分比，如 13 表示 13%）
 * @returns {object} 包含不含税单价、不含税金额、税额、含税金额
 */
function calcItemAmounts(qty, unitPriceInclTax, taxRate) {
  if (!qty || !unitPriceInclTax || !taxRate) {
    return {
      unitPriceExcl: "0.000000",
      exclTax: "0.00",
      taxAmt: "0.00",
      inclTax: "0.00"
    };
  }

  const q = new Decimal(qty);
  const p = new Decimal(unitPriceInclTax);
  const r = new Decimal(taxRate);

  // 不含税单价 = 含税单价 / (1 + 税率/100)，保留 6 位小数
  const unitPriceExcl = decRound6(p.div(new Decimal("1").add(r.div(new Decimal("100")))));

  // 不含税金额 = 合同数量 × 不含税单价，保留 2 位小数
  const exclTax = decRound2(q.mul(unitPriceExcl));

  // 税额 = 不含税金额 × 税率 / 100，保留 2 位小数
  const taxAmt = decRound2(exclTax.mul(r).div(new Decimal("100")));

  // 含税金额 = 不含税金额 + 税额
  const inclTax = exclTax.add(taxAmt);

  return {
    unitPriceExcl: unitPriceExcl.toFixed(6),
    exclTax: exclTax.toFixed(2),
    taxAmt: taxAmt.toFixed(2),
    inclTax: inclTax.toFixed(2)
  };
}

/**
 * 计算合同合计金额
 * @param {Array} items - 合同明细数组，每项包含 {qty, price, taxRate}
 * @returns {object} 包含不含税合计、税额合计、含税合计
 */
function calcContractTotals(items) {
  let totalExcl = new Decimal("0");
  let totalTax = new Decimal("0");
  let totalIncl = new Decimal("0");

  items.forEach(item => {
    const amounts = calcItemAmounts(item.qty, item.price, item.taxRate);
    totalExcl = totalExcl.add(new Decimal(amounts.exclTax));
    totalTax = totalTax.add(new Decimal(amounts.taxAmt));
    totalIncl = totalIncl.add(new Decimal(amounts.inclTax));
  });

  return {
    totalExcl: totalExcl.toFixed(2),
    totalTax: totalTax.toFixed(2),
    totalIncl: totalIncl.toFixed(2)
  };
}

/**
 * 检查是否超出 20%
 * @param {number|string} planQty - 计划数量
 * @param {number|string} contractQty - 合同数量
 * @returns {object} 包含 hasExcess 和 excessPercent
 */
function checkExcess20Percent(planQty, contractQty) {
  if (!planQty || !contractQty) {
    return { hasExcess: false, excessPercent: "0.0" };
  }

  const plan = new Decimal(planQty);
  const contract = new Decimal(contractQty);

  if (plan.lte(0)) {
    return { hasExcess: false, excessPercent: "0.0" };
  }

  const excess = contract.minus(plan);
  const excessPercent = excess.div(plan).mul(new Decimal("100"));

  return {
    hasExcess: excessPercent.gt(new Decimal("20")),
    excessPercent: excessPercent.toDecimalPlaces(1, Decimal.ROUND_HALF_UP).toFixed(1)
  };
}

// 导出函数供测试使用
if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    decRound2,
    decRound6,
    calcItemAmounts,
    calcContractTotals,
    checkExcess20Percent
  };
}
