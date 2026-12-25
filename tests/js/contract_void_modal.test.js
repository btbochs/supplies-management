const { describe, it, beforeEach, afterEach } = require('node:test');
const assert = require('node:assert');
const { JSDOM } = require('jsdom');

function buildHTML() {
  return `<!DOCTYPE html>
<html><head></head><body>
<div class="page-header">
  <button type="button" id="openVoidBtn" onclick="document.getElementById('voidModal').style.display='block'">作废</button>
</div>

<div id="voidModal" style="display:none;position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,0,0,0.5);z-index:1000;">
  <div style="position:absolute;top:50%;left:50%;transform:translate(-50%,-50%);background:#fff;border-radius:6px;padding:20px;max-width:500px;width:90%;">
    <h3 style="margin:0 0 12px;color:#c0392b;">作废合同</h3>
    <form id="voidForm">
      <input type="hidden" name="csrfmiddlewaretoken" value="test-csrf-token">
      <div style="margin-bottom:12px;">
        <label style="display:block;margin-bottom:4px;font-weight:500;">作废原因 *</label>
        <textarea name="void_reason" rows="3" style="width:100%;padding:6px 8px;border:1px solid #ccc;border-radius:3px;box-sizing:border-box;" required></textarea>
      </div>
      <div id="voidError" style="color:#c0392b;font-size:13px;display:none;margin-bottom:8px;"></div>
      <div style="text-align:right;">
        <button type="button" id="cancelBtn" class="btn" onclick="document.getElementById('voidModal').style.display='none'">取消</button>
        <button type="submit" class="btn" style="background:#c0392b;color:#fff;border:none;margin-left:8px;">确认作废</button>
      </div>
    </form>
  </div>
</div>

<script>
document.getElementById('voidForm').addEventListener('submit', function(e) {
    e.preventDefault();
    var reason = this.querySelector('textarea[name="void_reason"]').value.trim();
    var errDiv = document.getElementById('voidError');
    if (!reason) {
        errDiv.textContent = '请填写作废原因';
        errDiv.style.display = 'block';
        return;
    }
    var csrfToken = this.querySelector('[name=csrfmiddlewaretoken]').value;
    fetch('/procurement/contract/1/void/', {
        method: 'POST',
        headers: {'X-CSRFToken': csrfToken, 'Content-Type': 'application/x-www-form-urlencoded'},
        body: 'void_reason=' + encodeURIComponent(reason)
    }).then(function(resp) {
        return resp.json().then(function(data) { return {ok: resp.ok, data: data}; });
    }).then(function(result) {
        if (result.ok) {
            window.location.href = result.data.redirect || window.location.href;
        } else {
            errDiv.textContent = result.data.error || '操作失败';
            errDiv.style.display = 'block';
        }
    }).catch(function() {
        errDiv.textContent = '网络错误，请重试';
        errDiv.style.display = 'block';
    });
});
</script>
</body></html>`;
}

function createDOM() {
  const dom = new JSDOM(buildHTML(), {
    url: 'http://localhost/procurement/contract/1/',
    runScripts: 'dangerously',
    pretendToBeVisual: true,
  });
  return dom;
}

describe('合同详情 - 作废弹窗交互', function () {
  let dom;
  let originalFetch;

  beforeEach(function () {
    dom = createDOM();
    originalFetch = dom.window.fetch;
  });

  afterEach(function () {
    dom.window.fetch = originalFetch;
    dom.window.close();
  });

  it('点击"作废"按钮显示弹窗', function () {
    const doc = dom.window.document;
    const modal = doc.getElementById('voidModal');
    assert.strictEqual(modal.style.display, 'none');

    doc.getElementById('openVoidBtn').click();
    assert.strictEqual(modal.style.display, 'block');
  });

  it('点击"取消"按钮隐藏弹窗', function () {
    const doc = dom.window.document;
    const modal = doc.getElementById('voidModal');

    doc.getElementById('openVoidBtn').click();
    assert.strictEqual(modal.style.display, 'block');

    doc.getElementById('cancelBtn').click();
    assert.strictEqual(modal.style.display, 'none');
  });

  it('提交空原因显示"请填写作废原因"', async function () {
    const doc = dom.window.document;
    doc.getElementById('openVoidBtn').click();

    const form = doc.getElementById('voidForm');
    const textarea = form.querySelector('textarea[name="void_reason"]');
    textarea.value = '';

    form.dispatchEvent(new dom.window.Event('submit', { cancelable: true }));

    await new Promise(r => setTimeout(r, 50));

    const errDiv = doc.getElementById('voidError');
    assert.strictEqual(errDiv.style.display, 'block');
    assert.strictEqual(errDiv.textContent, '请填写作废原因');
  });

  it('提交纯空白原因显示"请填写作废原因"', async function () {
    const doc = dom.window.document;
    doc.getElementById('openVoidBtn').click();

    const form = doc.getElementById('voidForm');
    const textarea = form.querySelector('textarea[name="void_reason"]');
    textarea.value = '   \t\n  ';

    form.dispatchEvent(new dom.window.Event('submit', { cancelable: true }));

    await new Promise(r => setTimeout(r, 50));

    const errDiv = doc.getElementById('voidError');
    assert.strictEqual(errDiv.style.display, 'block');
    assert.strictEqual(errDiv.textContent, '请填写作废原因');
  });

  it('填写有效原因后发送 POST fetch 请求', async function () {
    const doc = dom.window.document;
    doc.getElementById('openVoidBtn').click();

    let fetchCalled = false;
    let fetchUrl = '';
    let fetchOpts = {};

    dom.window.fetch = function (url, opts) {
      fetchCalled = true;
      fetchUrl = url;
      fetchOpts = opts;
      return new dom.window.Promise(function (resolve) {
        resolve({
          ok: true,
          json: function () {
            return dom.window.Promise.resolve({ redirect: '/procurement/contract/list/' });
          },
        });
      });
    };

    const form = doc.getElementById('voidForm');
    const textarea = form.querySelector('textarea[name="void_reason"]');
    textarea.value = '合同录入有误，需重新签订';

    form.dispatchEvent(new dom.window.Event('submit', { cancelable: true }));

    await new Promise(r => setTimeout(r, 100));

    assert.strictEqual(fetchCalled, true, 'fetch 应该被调用');
    assert.strictEqual(fetchUrl, '/procurement/contract/1/void/');
    assert.strictEqual(fetchOpts.method, 'POST');
    assert.ok(fetchOpts.headers['X-CSRFToken'] === 'test-csrf-token');
    assert.ok(fetchOpts.body.includes('void_reason='));
  });

  it('成功响应后跳转到 redirect URL', async function () {
    dom.window.close();
    const html = buildHTML().replace(
      'window.location.href = result.data.redirect || window.location.href;',
      'window.__voidRedirectUrl = result.data.redirect || window.location.href;'
    );
    dom = new JSDOM(html, {
      url: 'http://localhost/procurement/contract/1/',
      runScripts: 'dangerously',
      pretendToBeVisual: true,
    });

    const doc = dom.window.document;
    doc.getElementById('openVoidBtn').click();

    dom.window.fetch = function () {
      return new dom.window.Promise(function (resolve) {
        resolve({
          ok: true,
          json: function () {
            return dom.window.Promise.resolve({ redirect: '/procurement/contract/list/' });
          },
        });
      });
    };

    const form = doc.getElementById('voidForm');
    form.querySelector('textarea[name="void_reason"]').value = '测试作废';

    form.dispatchEvent(new dom.window.Event('submit', { cancelable: true }));

    await new Promise(r => setTimeout(r, 100));

    assert.strictEqual(dom.window.__voidRedirectUrl, '/procurement/contract/list/');
  });

  it('失败响应显示服务端错误信息', async function () {
    const doc = dom.window.document;
    doc.getElementById('openVoidBtn').click();

    dom.window.fetch = function () {
      return new dom.window.Promise(function (resolve) {
        resolve({
          ok: false,
          json: function () {
            return dom.window.Promise.resolve({ error: '合同已被引用，无法作废' });
          },
        });
      });
    };

    const form = doc.getElementById('voidForm');
    form.querySelector('textarea[name="void_reason"]').value = '测试作废';

    form.dispatchEvent(new dom.window.Event('submit', { cancelable: true }));

    await new Promise(r => setTimeout(r, 100));

    const errDiv = doc.getElementById('voidError');
    assert.strictEqual(errDiv.style.display, 'block');
    assert.strictEqual(errDiv.textContent, '合同已被引用，无法作废');
  });

  it('网络失败时显示"网络错误，请重试"', async function () {
    const doc = dom.window.document;
    doc.getElementById('openVoidBtn').click();

    dom.window.fetch = function () {
      return new dom.window.Promise(function (resolve, reject) {
        reject(new Error('Network failure'));
      });
    };

    const form = doc.getElementById('voidForm');
    form.querySelector('textarea[name="void_reason"]').value = '测试作废';

    form.dispatchEvent(new dom.window.Event('submit', { cancelable: true }));

    await new Promise(r => setTimeout(r, 100));

    const errDiv = doc.getElementById('voidError');
    assert.strictEqual(errDiv.style.display, 'block');
    assert.strictEqual(errDiv.textContent, '网络错误，请重试');
  });

  it('失败响应无 error 字段时显示"操作失败"', async function () {
    const doc = dom.window.document;
    doc.getElementById('openVoidBtn').click();

    dom.window.fetch = function () {
      return new dom.window.Promise(function (resolve) {
        resolve({
          ok: false,
          json: function () {
            return dom.window.Promise.resolve({});
          },
        });
      });
    };

    const form = doc.getElementById('voidForm');
    form.querySelector('textarea[name="void_reason"]').value = '测试作废';

    form.dispatchEvent(new dom.window.Event('submit', { cancelable: true }));

    await new Promise(r => setTimeout(r, 100));

    const errDiv = doc.getElementById('voidError');
    assert.strictEqual(errDiv.style.display, 'block');
    assert.strictEqual(errDiv.textContent, '操作失败');
  });
});
