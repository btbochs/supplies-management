"""T1: 基础模型测试（Project、Team、DictCategory、DictWarehouse、Supplier、DrawingInfo、DictPressurePipeGrade）。"""

from __future__ import annotations

import pytest
from django.db import IntegrityError

from apps.core.models import (
    DictCategory,
    DictPressurePipeGrade,
    DictWarehouse,
    DrawingInfo,
    Project,
    ProjectStatus,
    Supplier,
    SupplierStatus,
    Team,
    TeamDiscipline,
)

pytestmark = pytest.mark.django_db


class TestProject:
    def test_create(self):
        p = Project.objects.create(project_name="测试项目", project_code="P001")
        assert p.pk
        assert p.status == ProjectStatus.ACTIVE

    def test_status_choices(self):
        assert ProjectStatus.ACTIVE.label == "进行中"
        assert ProjectStatus.ARCHIVED.label == "已归档"

    def test_str(self):
        p = Project(project_name="测试项目", project_code="P001")
        assert "测试项目" in str(p)


class TestTeam:
    def test_create(self):
        proj = Project.objects.create(project_name="P", project_code="P001")
        t = Team.objects.create(project=proj, team_name="钢筋班", leader="张三")
        assert t.pk
        assert t.discipline == "" or t.discipline is not None

    def test_discipline_choices(self):
        assert TeamDiscipline.CIVIL.label == "土建"
        assert TeamDiscipline.INSTALLATION.label == "安装"

    def test_project_required(self):
        with pytest.raises(IntegrityError):
            Team.objects.create(team_name="钢筋班")


class TestDictCategory:
    def test_create_root(self):
        cat = DictCategory.objects.create(category_code="01", category_name="钢材")
        assert cat.level == 1

    def test_create_child(self):
        parent = DictCategory.objects.create(category_code="01", category_name="钢材")
        child = DictCategory.objects.create(category_code="0101", category_name="钢筋", parent=parent)
        assert child.level == 2

    def test_str(self):
        cat = DictCategory(category_code="01", category_name="钢材")
        assert "钢材" in str(cat)


class TestDictWarehouse:
    def test_create(self):
        proj = Project.objects.create(project_name="P", project_code="P001")
        w = DictWarehouse.objects.create(project=proj, warehouse_name="主仓库")
        assert w.pk

    def test_project_required(self):
        with pytest.raises(IntegrityError):
            DictWarehouse.objects.create(warehouse_name="主仓库")


class TestSupplier:
    def test_create(self):
        s = Supplier.objects.create(supplier_name="宝钢", status=SupplierStatus.QUALIFIED)
        assert s.pk

    def test_status_choices(self):
        assert SupplierStatus.QUALIFIED.label == "合格"
        assert SupplierStatus.BLACKLIST.label == "黑名单"
        assert SupplierStatus.DISABLED.label == "停用"

    def test_str(self):
        s = Supplier(supplier_name="宝钢")
        assert "宝钢" in str(s)


class TestDrawingInfo:
    def test_create(self):
        proj = Project.objects.create(project_name="P", project_code="P001")
        d = DrawingInfo.objects.create(project=proj, drawing_no="S-001", purpose="基础")
        assert d.pk

    def test_unique_together(self):
        proj = Project.objects.create(project_name="P", project_code="P001")
        DrawingInfo.objects.create(project=proj, drawing_no="S-001", drawing_version="A", purpose="基础")
        with pytest.raises(IntegrityError):
            DrawingInfo.objects.create(project=proj, drawing_no="S-001", drawing_version="A", purpose="基础2")

    def test_different_version_allowed(self):
        proj = Project.objects.create(project_name="P", project_code="P001")
        DrawingInfo.objects.create(project=proj, drawing_no="S-001", drawing_version="A", purpose="基础")
        d2 = DrawingInfo.objects.create(project=proj, drawing_no="S-001", drawing_version="B", purpose="基础")
        assert d2.pk


class TestDictPressurePipeGrade:
    def test_create(self):
        g = DictPressurePipeGrade.objects.create(grade_code="GC1", grade_name="GC1级")
        assert g.pk

    def test_grade_code_unique(self):
        DictPressurePipeGrade.objects.create(grade_code="GC1", grade_name="GC1级")
        with pytest.raises(IntegrityError):
            DictPressurePipeGrade.objects.create(grade_code="GC1", grade_name="GC1级重复")
