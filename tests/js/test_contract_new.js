const { describe, it } = require('node:test');
const assert = require('node:assert');
const { JSDOM } = require('jsdom');
const Decimal = require('decimal.js');

describe('contract_new.js', () => {
  let dom;
  let window;
  let document;
  let contractNew;

  beforeEach(() => {
    dom = new JSDOM(`
      <!DOCTYPE html>
      <html>
        <head>
          <script>
            // Mock Decimal.js for browser
            window.Decimal = ${Decimal.toString()};
          </script>
        </head>
        <body>
          <form id="contract-form">
            <input type="text" name="contract_no" value="HT-TEST-001">
            <input type="date" name="sign_date" value="2026-12-24">
            <select name="supplier_id">
              <option value="1">测试供应商</option>
            </select>
            <input type="text" name="contact_person" value="张三">
            <input type="text" name="contact_phone" value="13800138000">
            <select name="procurement_source">
              <option value="project_self">项目自采</option>
            </select>
            <select name="contract_type">
              <option value="normal">普通合同</option>
            </select>
            <select name="pricing_method">
              <option value="fixed_unit">固定单价</option>
            </select>
            <input type="text" name="contract_subject" value="测试合同标的">
            <input type="number" name="contract_amount" value="11300.00">
            <input type="text" name="payment_method" value="月结30天">
            <input type="text" name="entrust_info" value="">
            <input type="text" name="remark" value="">
            
            <table id="contract-items-table">
              <thead>
                <tr>
                  <th>序号</th>
                  <th>物资</th>
                  <th>专业</th>
                  <th>单位</th>
                  <th>合同数量</th>
                  <th>含税单价</th>
                  <th>税率</th>
                  <th>不含税金额</th>
                  <th>税额</th>
                  <th>含税金额</th>
                  <th>超量提示</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                <tr data-plan-item-id="1" data-pending-qty="100">
                  <td>1</td>
                  <td>螺纹钢 HRB400 Φ16</td>
                  <td>土建</td>
                  <td>吨</td>
                  <td><input type="number" name="contracted_qty" value="100"></td>
                  <td><input type="number" name="unit_price_incl_tax" value="113.00"></td>
                  <td>
                    <select name="tax_rate">
                      <option value="13" selected>13%</option>
                      <option value="10">10%</option>
                      <option value="9">9%</option>
                      <option value="3">3%</option>
                    </select>
                  </td>
                  <td class="amount-excl-tax">0.00</td>
                  <td class="tax-amount">0.00</td>
                  <td class="amount-incl-tax">0.00</td>
                  <td class="excess-warning"></td>
                  <td><button type="button" class="remove-item">删除</button></td>
                </tr>
              </tbody>
            </table>
            
            <div id="total-contract-amount">0.00</div>
            <div id="amount-diff-hint" style="display: none;"></div>
            <button type="submit" id="save-contract-btn">保存合同</button>
          </form>
          
          <script src="../static/procurement/js/contract_new.js"></script>
        </body>
      </html>
    `, {
      url: 'http://localhost:8000',
      runScripts: 'dangerously',
      resources: 'usable'
    });

    window = dom.window;
    document = window.document;
    contractNew = window.contractNew;
  });

  afterEach(() => {
    dom.window.close();
  });

  it('should calculate item amounts correctly', () => {
    const row = document.querySelector('tbody tr');
    contractNew.calculateItemAmounts(row);

    const amountExclTax = row.querySelector('.amount-excl-tax').textContent;
    const taxAmount = row.querySelector('.tax-amount').textContent;
    const amountInclTax = row.querySelector('.amount-incl-tax').textContent;

    assert.strictEqual(amountExclTax, '10000.00');
    assert.strictEqual(taxAmount, '1300.00');
    assert.strictEqual(amountInclTax, '11300.00');
  });

  it('should calculate total contract amount', () => {
    const row = document.querySelector('tbody tr');
    contractNew.calculateItemAmounts(row);
    contractNew.calculateTotalAmount();

    const totalAmount = document.getElementById('total-contract-amount').textContent;
    assert.strictEqual(totalAmount, '11300.00');
  });

  it('should show amount difference hint when contract_amount differs', () => {
    const row = document.querySelector('tbody tr');
    contractNew.calculateItemAmounts(row);
    contractNew.calculateTotalAmount();

    const hint = document.getElementById('amount-diff-hint');
    assert.strictEqual(hint.style.display, 'none');

    document.querySelector('input[name="contract_amount"]').value = '12000.00';
    contractNew.calculateTotalAmount();

    assert.notStrictEqual(hint.style.display, 'none');
    assert.ok(hint.textContent.includes('差额'));
  });

  it('should detect excess quantity and show warning', () => {
    const row = document.querySelector('tbody tr');
    row.querySelector('input[name="contracted_qty"]').value = '125';
    contractNew.calculateItemAmounts(row);

    const warning = row.querySelector('.excess-warning');
    assert.ok(warning.textContent.includes('超出 25.0%'));
  });

  it('should not show warning when quantity is within 20%', () => {
    const row = document.querySelector('tbody tr');
    row.querySelector('input[name="contracted_qty"]').value = '120';
    contractNew.calculateItemAmounts(row);

    const warning = row.querySelector('.excess-warning');
    assert.strictEqual(warning.textContent, '');
  });

  it('should prevent form submission when excess > 20% without confirmation', async () => {
    const row = document.querySelector('tbody tr');
    row.querySelector('input[name="contracted_qty"]').value = '125';
    contractNew.calculateItemAmounts(row);

    const form = document.getElementById('contract-form');
    let submitted = false;
    form.addEventListener('submit', (e) => {
      e.preventDefault();
      submitted = true;
    });

    const btn = document.getElementById('save-contract-btn');
    btn.click();

    // Should show confirmation dialog instead of submitting
    assert.strictEqual(submitted, false);
    const dialog = document.querySelector('.excess-confirm-dialog');
    assert.ok(dialog);
  });

  it('should submit form after confirming excess dialog', async () => {
    const row = document.querySelector('tbody tr');
    row.querySelector('input[name="contracted_qty"]').value = '125';
    contractNew.calculateItemAmounts(row);

    const form = document.getElementById('contract-form');
    let submitted = false;
    form.addEventListener('submit', (e) => {
      e.preventDefault();
      submitted = true;
    });

    const btn = document.getElementById('save-contract-btn');
    btn.click();

    const confirmBtn = document.querySelector('.excess-confirm-dialog .confirm-btn');
    confirmBtn.click();

    assert.strictEqual(submitted, true);
  });

  it('should remove item row when clicking remove button', () => {
    const tbody = document.querySelector('tbody');
    assert.strictEqual(tbody.children.length, 1);

    const removeBtn = document.querySelector('.remove-item');
    removeBtn.click();

    assert.strictEqual(tbody.children.length, 0);
  });

  it('should recalculate total after removing item', () => {
    const row = document.querySelector('tbody tr');
    contractNew.calculateItemAmounts(row);
    contractNew.calculateTotalAmount();

    let totalAmount = document.getElementById('total-contract-amount').textContent;
    assert.strictEqual(totalAmount, '11300.00');

    const removeBtn = document.querySelector('.remove-item');
    removeBtn.click();

    totalAmount = document.getElementById('total-contract-amount').textContent;
    assert.strictEqual(totalAmount, '0.00');
  });

  it('should round unit_price_excl_tax to 6 decimal places', () => {
    const row = document.querySelector('tbody tr');
    row.querySelector('input[name="unit_price_incl_tax"]').value = '113.123456789';
    contractNew.calculateItemAmounts(row);

    const amountExclTax = row.querySelector('.amount-excl-tax').textContent;
    // 113.123456789 / 1.13 = 100.109253795575... -> rounded to 100.109254
    // 100 * 100.109254 = 10010.9254 -> rounded to 10010.93
    assert.strictEqual(amountExclTax, '10010.93');
  });

  it('should round amounts to 2 decimal places', () => {
    const row = document.querySelector('tbody tr');
    row.querySelector('input[name="unit_price_incl_tax"]').value = '113.005';
    contractNew.calculateItemAmounts(row);

    const amountExclTax = row.querySelector('.amount-excl-tax').textContent;
    const taxAmount = row.querySelector('.tax-amount').textContent;
    const amountInclTax = row.querySelector('.amount-incl-tax').textContent;

    // All should be rounded to 2 decimal places
    assert.ok(amountExclTax.includes('.'));
    assert.ok(taxAmount.includes('.'));
    assert.ok(amountInclTax.includes('.'));
    
    const exclParts = amountExclTax.split('.');
    const taxParts = taxAmount.split('.');
    const inclParts = amountInclTax.split('.');
    
    assert.strictEqual(exclParts[1].length, 2);
    assert.strictEqual(taxParts[1].length, 2);
    assert.strictEqual(inclParts[1].length, 2);
  });

  it('should use ROUND_HALF_UP rounding mode', () => {
    const row = document.querySelector('tbody tr');
    // Set up a scenario that tests ROUND_HALF_UP
    row.querySelector('input[name="contracted_qty"]').value = '1';
    row.querySelector('input[name="unit_price_incl_tax"]').value = '1.005';
    contractNew.calculateItemAmounts(row);

    const amountExclTax = row.querySelector('.amount-excl-tax').textContent;
    // 1.005 / 1.13 = 0.889380530973... -> rounded to 0.889381
    // 1 * 0.889381 = 0.889381 -> rounded to 0.89
    assert.strictEqual(amountExclTax, '0.89');
  });
});
