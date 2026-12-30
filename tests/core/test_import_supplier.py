"""供应商 Excel 导入测试（服务层 + 视图层）。"""

from __future__ import annotations

import tempfile
from io import BytesIO
from pathlib import Path

import openpyxl
import pytest
from django.contrib.auth.models import Group, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from apps.core.models import Supplier, SupplierStatus
from apps.core.services.import_supplier import (
    SUPPLIER_HEADER,
    SupplierImportValidationError,
    compute_supplier_stats,
    confirm_supplier_import,
    normalize_supplier_name,
    serialize_supplier_result,
    validate_supplier_file,
)
from apps.core.services.roles import ensure_roles

pytestmark = pytest.mark.django_db


def _create_excel_file(rows: list[tuple], sheet_name: str = "供应商") -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_name
    for row in rows:
        ws.append(row)
    with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as f:
        wb.save(f.name)
        f.seek(0)
        return Path(f.name).read_bytes()


def _create_uploaded_file(content: bytes, name: str = "test.xlsx") -> SimpleUploadedFile:
    return SimpleUploadedFile(
        name,
        content,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


def _valid_rows():
    return [
        SUPPLIER_HEADER,
        ("宝钢集团", "91310000132100012B", "张经理", "13800000001", "合格", ""),
        ("鞍钢股份", "91210000118765432A", "李经理", "13900000002", "合格", "重点供应商"),
    ]


class TestNormalizeSupplierName:
    def test_strip_spaces(self):
        assert normalize_supplier_name("  宝钢  ") == "宝钢"

    def test_lowercase(self):
        assert normalize_supplier_name("ABC Corp") == "abc corp"

    def test_full_width_to_half_width(self):
        assert normalize_supplier_name("宝钢集团") == normalize_supplier_name("宝钢集团")
        assert normalize_supplier_name("ＡＢＣ") == "abc"

    def test_combined(self):
        assert normalize_supplier_name("  ＢａｏＳｔｅｅｌ  ") == "baosteel"

    def test_none(self):
        assert normalize_supplier_name(None) == ""

    def test_empty(self):
        assert normalize_supplier_name("") == ""


class TestValidateSupplierFile:
    def test_reject_non_xlsx(self):
        content = b"not an excel file"
        uploaded = SimpleUploadedFile("test.xls", content, content_type="application/vnd.ms-excel")
        with pytest.raises(SupplierImportValidationError, match="只支持 .xlsx 格式"):
            validate_supplier_file(uploaded)

    def test_reject_oversized_file(self):
        content = b"x" * (11 * 1024 * 1024)
        uploaded = _create_uploaded_file(content)
        with pytest.raises(SupplierImportValidationError, match="文件大小超过限制"):
            validate_supplier_file(uploaded)

    def test_missing_sheet(self):
        content = _create_excel_file([("header",)], sheet_name="错误表名")
        uploaded = _create_uploaded_file(content)
        with pytest.raises(SupplierImportValidationError, match="缺少工作表"):
            validate_supplier_file(uploaded)

    def test_header_mismatch(self):
        content = _create_excel_file([("错误表头",)])
        uploaded = _create_uploaded_file(content)
        result = validate_supplier_file(uploaded)
        assert result["has_errors"]
        assert "表头不匹配" in result["rows"][0]["errors"][0]

    def test_valid_file_new_suppliers(self):
        content = _create_excel_file(_valid_rows())
        uploaded = _create_uploaded_file(content)
        result = validate_supplier_file(uploaded)
        assert not result["has_errors"]
        new_rows = [r for r in result["rows"] if r["status"] == "new"]
        assert len(new_rows) == 2

    def test_empty_name_rejected(self):
        rows = [SUPPLIER_HEADER, ("", "91310000", "张三", "138", "合格", "")]
        content = _create_excel_file(rows)
        uploaded = _create_uploaded_file(content)
        result = validate_supplier_file(uploaded)
        error_rows = [r for r in result["rows"] if r["status"] == "error"]
        assert len(error_rows) == 1
        assert "供应商名称不能为空" in error_rows[0]["errors"][0]

    def test_duplicate_name_case_insensitive(self):
        Supplier.objects.create(supplier_name="宝钢集团", status=SupplierStatus.QUALIFIED)
        rows = [SUPPLIER_HEADER, ("宝钢集团", "", "", "", "合格", "")]
        content = _create_excel_file(rows)
        uploaded = _create_uploaded_file(content)
        result = validate_supplier_file(uploaded)
        existing_rows = [r for r in result["rows"] if r["status"] == "existing"]
        assert len(existing_rows) == 1

    def test_duplicate_name_with_spaces(self):
        Supplier.objects.create(supplier_name="宝钢集团", status=SupplierStatus.QUALIFIED)
        rows = [SUPPLIER_HEADER, ("  宝钢集团  ", "", "", "", "合格", "")]
        content = _create_excel_file(rows)
        uploaded = _create_uploaded_file(content)
        result = validate_supplier_file(uploaded)
        existing_rows = [r for r in result["rows"] if r["status"] == "existing"]
        assert len(existing_rows) == 1

    def test_duplicate_name_full_width(self):
        Supplier.objects.create(supplier_name="ABC Corp", status=SupplierStatus.QUALIFIED)
        rows = [SUPPLIER_HEADER, ("ＡＢＣ　ＣＯＲＰ", "", "", "", "合格", "")]
        content = _create_excel_file(rows)
        uploaded = _create_uploaded_file(content)
        result = validate_supplier_file(uploaded)
        existing_rows = [r for r in result["rows"] if r["status"] == "existing"]
        assert len(existing_rows) == 1

    def test_intra_file_duplicate_reports_line_numbers(self):
        rows = [
            SUPPLIER_HEADER,
            ("重复供应商", "", "", "", "合格", ""),
            ("其他供应商", "", "", "", "合格", ""),
            ("重复供应商", "", "", "", "合格", ""),
        ]
        content = _create_excel_file(rows)
        uploaded = _create_uploaded_file(content)
        result = validate_supplier_file(uploaded)
        error_rows = [r for r in result["rows"] if r["status"] == "error"]
        assert len(error_rows) == 2
        for er in error_rows:
            assert any("文件内名称重复" in e for e in er["errors"])
        row_nums = {r["row_num"] for r in error_rows}
        assert row_nums == {2, 4}
        row2_errors = next(r for r in error_rows if r["row_num"] == 2)["errors"]
        row4_errors = next(r for r in error_rows if r["row_num"] == 4)["errors"]
        assert any("4" in e for e in row2_errors)
        assert any("2" in e for e in row4_errors)

    def test_formula_injection_rejected(self):
        rows = [SUPPLIER_HEADER, ("=SUM(A1:A2)", "", "", "", "合格", "")]
        content = _create_excel_file(rows)
        uploaded = _create_uploaded_file(content)
        result = validate_supplier_file(uploaded)
        error_rows = [r for r in result["rows"] if r["status"] == "error"]
        assert len(error_rows) == 1
        assert any("公式" in e for e in error_rows[0]["errors"])

    def test_formula_in_phone_rejected(self):
        rows = [SUPPLIER_HEADER, ("测试供应商", "", "", "=SUM(1+1)", "合格", "")]
        content = _create_excel_file(rows)
        uploaded = _create_uploaded_file(content)
        result = validate_supplier_file(uploaded)
        error_rows = [r for r in result["rows"] if r["status"] == "error"]
        assert len(error_rows) == 1
        assert any("公式" in e for e in error_rows[0]["errors"])

    def test_phone_as_text_not_scientific(self):
        rows = [SUPPLIER_HEADER, ("测试供应商", "", "", "13800138000", "合格", "")]
        content = _create_excel_file(rows)
        uploaded = _create_uploaded_file(content)
        result = validate_supplier_file(uploaded)
        assert not result["has_errors"]
        assert result["rows"][0]["data"]["contact_phone"] == "13800138000"

    def test_phone_as_number_preserved(self):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "供应商"
        ws.append(list(SUPPLIER_HEADER))
        ws.append(["测试供应商", "", "", 13800138000, "合格", ""])
        buf = BytesIO()
        wb.save(buf)
        content = buf.getvalue()
        uploaded = _create_uploaded_file(content)
        result = validate_supplier_file(uploaded)
        assert not result["has_errors"]
        phone = result["rows"][0]["data"]["contact_phone"]
        assert phone == "13800138000"
        assert "e" not in phone.lower()

    def test_valid_status_labels(self):
        rows = [
            SUPPLIER_HEADER,
            ("供应商A", "", "", "", "合格", ""),
            ("供应商B", "", "", "", "黑名单", ""),
            ("供应商C", "", "", "", "停用", ""),
        ]
        content = _create_excel_file(rows)
        uploaded = _create_uploaded_file(content)
        result = validate_supplier_file(uploaded)
        assert not result["has_errors"]

    def test_invalid_status_rejected(self):
        rows = [SUPPLIER_HEADER, ("供应商A", "", "", "", "未知状态", "")]
        content = _create_excel_file(rows)
        uploaded = _create_uploaded_file(content)
        result = validate_supplier_file(uploaded)
        error_rows = [r for r in result["rows"] if r["status"] == "error"]
        assert len(error_rows) == 1
        assert any("状态值无效" in e for e in error_rows[0]["errors"])

    def test_default_status_when_empty(self):
        rows = [SUPPLIER_HEADER, ("供应商A", "", "", "", "", "")]
        content = _create_excel_file(rows)
        uploaded = _create_uploaded_file(content)
        result = validate_supplier_file(uploaded)
        assert not result["has_errors"]
        assert result["rows"][0]["data"]["status_value"] is None


class TestConfirmSupplierImport:
    def test_create_new_suppliers(self):
        rows = [
            SUPPLIER_HEADER,
            ("宝钢集团", "91310000", "张经理", "138", "合格", "备注"),
            ("鞍钢股份", "91210000", "李经理", "139", "黑名单", ""),
        ]
        content = _create_excel_file(rows)
        uploaded = _create_uploaded_file(content)
        result = validate_supplier_file(uploaded)
        confirm_supplier_import(result)
        assert Supplier.objects.filter(supplier_name="宝钢集团").exists()
        assert Supplier.objects.filter(supplier_name="鞍钢股份").exists()
        baosteel = Supplier.objects.get(supplier_name="宝钢集团")
        assert baosteel.credit_code == "91310000"
        assert baosteel.contact_person == "张经理"
        assert baosteel.contact_phone == "138"
        assert baosteel.status == SupplierStatus.QUALIFIED
        assert baosteel.remark == "备注"
        angang = Supplier.objects.get(supplier_name="鞍钢股份")
        assert angang.status == SupplierStatus.BLACKLIST

    def test_skip_existing_by_default(self):
        Supplier.objects.create(
            supplier_name="宝钢集团",
            credit_code="OLD_CODE",
            contact_person="旧联系人",
            status=SupplierStatus.QUALIFIED,
        )
        rows = [SUPPLIER_HEADER, ("宝钢集团", "NEW_CODE", "新联系人", "138", "黑名单", "")]
        content = _create_excel_file(rows)
        uploaded = _create_uploaded_file(content)
        result = validate_supplier_file(uploaded)
        confirm_supplier_import(result)
        supplier = Supplier.objects.get(supplier_name="宝钢集团")
        assert supplier.credit_code == "OLD_CODE"
        assert supplier.contact_person == "旧联系人"
        assert supplier.status == SupplierStatus.QUALIFIED

    def test_update_existing_when_selected(self):
        existing = Supplier.objects.create(
            supplier_name="宝钢集团",
            credit_code="OLD_CODE",
            contact_person="旧联系人",
            contact_phone="111",
            status=SupplierStatus.QUALIFIED,
            remark="旧备注",
        )
        rows = [SUPPLIER_HEADER, ("宝钢集团", "NEW_CODE", "新联系人", "138", "黑名单", "新备注")]
        content = _create_excel_file(rows)
        uploaded = _create_uploaded_file(content)
        result = validate_supplier_file(uploaded)
        confirm_supplier_import(result, update_pks={existing.pk})
        supplier = Supplier.objects.get(pk=existing.pk)
        assert supplier.credit_code == "NEW_CODE"
        assert supplier.contact_person == "新联系人"
        assert supplier.contact_phone == "138"
        assert supplier.status == SupplierStatus.BLACKLIST
        assert supplier.remark == "新备注"

    def test_empty_cells_dont_overwrite(self):
        existing = Supplier.objects.create(
            supplier_name="宝钢集团",
            credit_code="OLD_CODE",
            contact_person="旧联系人",
            contact_phone="111",
            status=SupplierStatus.QUALIFIED,
            remark="旧备注",
        )
        rows = [SUPPLIER_HEADER, ("宝钢集团", "", "新联系人", "", "", "")]
        content = _create_excel_file(rows)
        uploaded = _create_uploaded_file(content)
        result = validate_supplier_file(uploaded)
        confirm_supplier_import(result, update_pks={existing.pk})
        supplier = Supplier.objects.get(pk=existing.pk)
        assert supplier.credit_code == "OLD_CODE"
        assert supplier.contact_person == "新联系人"
        assert supplier.contact_phone == "111"
        assert supplier.status == SupplierStatus.QUALIFIED
        assert supplier.remark == "旧备注"

    def test_error_rows_block_import(self):
        rows = [SUPPLIER_HEADER, ("", "code", "", "", "合格", "")]
        content = _create_excel_file(rows)
        uploaded = _create_uploaded_file(content)
        result = validate_supplier_file(uploaded)
        with pytest.raises(SupplierImportValidationError, match="存在错误行"):
            confirm_supplier_import(result)
        assert Supplier.objects.count() == 0

    def test_reimport_marks_existing(self):
        rows = [SUPPLIER_HEADER, ("宝钢集团", "", "", "", "合格", "")]
        content = _create_excel_file(rows)
        uploaded = _create_uploaded_file(content)
        result1 = validate_supplier_file(uploaded)
        confirm_supplier_import(result1)
        assert Supplier.objects.count() == 1
        uploaded2 = _create_uploaded_file(content)
        result2 = validate_supplier_file(uploaded2)
        existing_rows = [r for r in result2["rows"] if r["status"] == "existing"]
        assert len(existing_rows) == 1
        new_rows = [r for r in result2["rows"] if r["status"] == "new"]
        assert len(new_rows) == 0
        confirm_supplier_import(result2)
        assert Supplier.objects.count() == 1

    def test_transaction_rollback(self):
        rows = [
            SUPPLIER_HEADER,
            ("正常供应商", "", "", "", "合格", ""),
            ("", "code", "", "", "合格", ""),
        ]
        content = _create_excel_file(rows)
        uploaded = _create_uploaded_file(content)
        result = validate_supplier_file(uploaded)
        with pytest.raises(SupplierImportValidationError):
            confirm_supplier_import(result)
        assert Supplier.objects.filter(supplier_name="正常供应商").count() == 0


class TestComputeStats:
    def test_counts(self):
        result = {
            "rows": [
                {"row_num": 2, "status": "new", "data": {}},
                {"row_num": 3, "status": "new", "data": {}},
                {"row_num": 4, "status": "existing", "data": {}},
                {"row_num": 5, "status": "error", "data": {}, "errors": ["err"]},
            ]
        }
        stats = compute_supplier_stats(result)
        assert stats == {"new": 2, "existing": 1, "error": 1}


class TestSerializeResult:
    def test_round_trip(self):
        result = {
            "rows": [
                {
                    "row_num": 2,
                    "status": "existing",
                    "data": {"supplier_name": "test"},
                    "existing_supplier_pk": 999,
                    "existing_data": {"supplier_name": "test"},
                }
            ],
            "has_errors": False,
        }
        serialized = serialize_supplier_result(result)
        assert serialized["rows"][0]["existing_supplier_pk"] == 999


@pytest.fixture
def role_groups():
    ensure_roles()
    return {
        "planner": Group.objects.get(name="计划员"),
        "info": Group.objects.get(name="信息管理员"),
        "keeper": Group.objects.get(name="仓库管理员"),
        "manager": Group.objects.get(name="部门主管"),
    }


def _make_user(username, group=None, is_superuser=False):
    user = User.objects.create_user(username=username, password="test123", is_staff=True)
    if group:
        user.groups.add(group)
    if is_superuser:
        user.is_superuser = True
        user.save()
    return user


def _login_client(user):
    client = Client()
    client.login(username=user.username, password="test123")
    return client


class TestViewPermissions:
    def test_planner_can_access_upload(self, role_groups):
        user = _make_user("perm_planner", role_groups["planner"])
        client = _login_client(user)
        resp = client.get("/core/supplier/import/")
        assert resp.status_code == 200

    def test_info_admin_can_access_upload(self, role_groups):
        user = _make_user("perm_info", role_groups["info"])
        client = _login_client(user)
        resp = client.get("/core/supplier/import/")
        assert resp.status_code == 200

    def test_superuser_can_access_upload(self):
        user = _make_user("perm_su", is_superuser=True)
        client = _login_client(user)
        resp = client.get("/core/supplier/import/")
        assert resp.status_code == 200

    def test_keeper_cannot_access_upload(self, role_groups):
        user = _make_user("perm_keeper", role_groups["keeper"])
        client = _login_client(user)
        resp = client.get("/core/supplier/import/")
        assert resp.status_code in (302, 403) or "权限" in resp.content.decode()

    def test_dept_manager_cannot_access_upload(self, role_groups):
        user = _make_user("perm_mgr", role_groups["manager"])
        client = _login_client(user)
        resp = client.get("/core/supplier/import/")
        assert resp.status_code in (302, 403) or "权限" in resp.content.decode()

    def test_dept_manager_can_export(self, role_groups):
        user = _make_user("perm_mgr_export", role_groups["manager"])
        client = _login_client(user)
        resp = client.get("/core/supplier/export/")
        assert resp.status_code == 200

    def test_dept_manager_can_download_template(self, role_groups):
        user = _make_user("perm_mgr_tpl", role_groups["manager"])
        client = _login_client(user)
        resp = client.get("/core/supplier/template/")
        assert resp.status_code == 200


class TestViewFlow:
    def test_upload_get_shows_form(self, role_groups):
        user = _make_user("flow_planner", role_groups["planner"])
        client = _login_client(user)
        resp = client.get("/core/supplier/import/")
        assert resp.status_code == 200
        assert b"\xe4\xb8\x8a\xe4\xbc\xa0\xe5\xb9\xb6\xe6\xa0\xa1\xe9\xaa\x8c" in resp.content

    def test_upload_post_shows_preview(self, role_groups):
        user = _make_user("flow_planner2", role_groups["planner"])
        client = _login_client(user)
        content = _create_excel_file(_valid_rows())
        from django.core.files.uploadedfile import SimpleUploadedFile

        f = SimpleUploadedFile(
            "test.xlsx", content, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        resp = client.post("/core/supplier/import/", {"file": f})
        assert resp.status_code == 200
        assert b"\xe4\xbe\x9b\xe5\xba\x94\xe5\x95\x86\xe5\xaf\xbc\xe5\x85\xa5\xe9\xa2\x84\xe8\xa7\x88" in resp.content

    def test_confirm_post_creates_suppliers(self, role_groups):
        user = _make_user("flow_planner3", role_groups["planner"])
        client = _login_client(user)
        content = _create_excel_file(_valid_rows())
        from django.core.files.uploadedfile import SimpleUploadedFile

        f = SimpleUploadedFile(
            "test.xlsx", content, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        resp = client.post("/core/supplier/import/", {"file": f})
        assert resp.status_code == 200
        resp2 = client.post("/core/supplier/import/confirm/", {})
        assert resp2.status_code == 200
        assert Supplier.objects.filter(supplier_name="宝钢集团").exists()
        assert Supplier.objects.filter(supplier_name="鞍钢股份").exists()

    def test_confirm_without_session_redirects(self, role_groups):
        user = _make_user("flow_planner4", role_groups["planner"])
        client = _login_client(user)
        resp = client.post("/core/supplier/import/confirm/", {})
        assert resp.status_code == 302

    def test_export_generates_excel(self, role_groups):
        Supplier.objects.create(supplier_name="导出测试供应商")
        user = _make_user("flow_export", role_groups["planner"])
        client = _login_client(user)
        resp = client.get("/core/supplier/export/")
        assert resp.status_code == 200
        assert resp["Content-Type"] == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        wb = openpyxl.load_workbook(BytesIO(resp.content))
        assert "供应商" in wb.sheetnames
        ws = wb["供应商"]
        data = list(ws.iter_rows(values_only=True))
        assert len(data) >= 2
        names = [r[0] for r in data[1:]]
        assert "导出测试供应商" in names

    def test_template_download(self, role_groups):
        user = _make_user("flow_tpl", role_groups["planner"])
        client = _login_client(user)
        resp = client.get("/core/supplier/template/")
        assert resp.status_code == 200
        wb = openpyxl.load_workbook(BytesIO(resp.content))
        ws = wb["供应商"]
        header = [c.value for c in ws[1]]
        assert tuple(header) == SUPPLIER_HEADER

    def test_update_checkbox_updates_existing(self, role_groups):
        existing = Supplier.objects.create(
            supplier_name="宝钢集团",
            credit_code="OLD",
            contact_person="旧",
            status=SupplierStatus.QUALIFIED,
        )
        user = _make_user("flow_update", role_groups["planner"])
        client = _login_client(user)
        rows = [SUPPLIER_HEADER, ("宝钢集团", "NEW", "新", "138", "黑名单", "新备注")]
        content = _create_excel_file(rows)
        from django.core.files.uploadedfile import SimpleUploadedFile

        f = SimpleUploadedFile(
            "test.xlsx", content, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        resp = client.post("/core/supplier/import/", {"file": f})
        assert resp.status_code == 200
        resp2 = client.post("/core/supplier/import/confirm/", {f"update_{existing.pk}": "1"})
        assert resp2.status_code == 200
        supplier = Supplier.objects.get(pk=existing.pk)
        assert supplier.credit_code == "NEW"
        assert supplier.contact_person == "新"
        assert supplier.contact_phone == "138"
        assert supplier.status == SupplierStatus.BLACKLIST
