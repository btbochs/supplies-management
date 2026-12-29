"""T10b: is_active 停用字段测试。"""

from __future__ import annotations

import pytest

from apps.core.models import (
    DictCategory,
    DictMaterialTexture,
    DictPressurePipeGrade,
    DictWarehouse,
    DrawingInfo,
    MaterialAlias,
    MaterialMaster,
    MaterialUnitConversion,
    MaterialVariety,
    Project,
    ProjectStatus,
    StandardReference,
    Team,
)


@pytest.fixture
def project(db):
    return Project.objects.create(project_name="测试项目", project_code="P001", status=ProjectStatus.ACTIVE)


@pytest.fixture
def std(db):
    return StandardReference.objects.create(
        standard_family_code="GB 8163",
        standard_no="GB/T 8163-2018",
        standard_name="输送流体用无缝钢管",
    )


@pytest.fixture
def material(std):
    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    return MaterialMaster.objects.create(variety=variety, material_texture=texture, standard_reference=std)


@pytest.mark.django_db
class TestIsActiveDefault:
    def test_dict_warehouse_default_active(self, project):
        w = DictWarehouse.objects.create(project=project, warehouse_name="主仓库")
        assert w.is_active is True

    def test_team_default_active(self, project):
        t = Team.objects.create(project=project, team_name="班组A")
        assert t.is_active is True

    def test_drawing_default_active(self, project):
        d = DrawingInfo.objects.create(project=project, drawing_no="DWG-001", drawing_version="v1")
        assert d.is_active is True

    def test_category_default_active(self, db):
        c = DictCategory.objects.create(category_code="01", category_name="钢材")
        assert c.is_active is True

    def test_pressure_pipe_grade_default_active(self, db):
        g = DictPressurePipeGrade.objects.create(grade_code="GC1", grade_name="GC1级")
        assert g.is_active is True

    def test_material_alias_default_active(self, material):
        a = MaterialAlias.objects.create(variety=material.variety, alias_name="别名")
        assert a.is_active is True

    def test_unit_conversion_default_active(self, material):
        u = MaterialUnitConversion.objects.create(
            variety=material.variety, site_unit="米", base_unit="kg", theoretical_weight_per_site_unit="0.0239"
        )
        assert u.is_active is True


@pytest.mark.django_db
class TestIsActiveToggle:
    def test_deactivate_warehouse(self, project):
        w = DictWarehouse.objects.create(project=project, warehouse_name="主仓库")
        w.is_active = False
        w.save()
        w.refresh_from_db()
        assert w.is_active is False

    def test_deactivate_team(self, project):
        t = Team.objects.create(project=project, team_name="班组A")
        t.is_active = False
        t.save()
        t.refresh_from_db()
        assert t.is_active is False

    def test_deactivate_drawing(self, project):
        d = DrawingInfo.objects.create(project=project, drawing_no="DWG-001", drawing_version="v1")
        d.is_active = False
        d.save()
        d.refresh_from_db()
        assert d.is_active is False

    def test_deactivate_category(self, db):
        c = DictCategory.objects.create(category_code="01", category_name="钢材")
        c.is_active = False
        c.save()
        c.refresh_from_db()
        assert c.is_active is False

    def test_deactivate_grade(self, db):
        g = DictPressurePipeGrade.objects.create(grade_code="GC1", grade_name="GC1级")
        g.is_active = False
        g.save()
        g.refresh_from_db()
        assert g.is_active is False

    def test_deactivate_alias(self, material):
        a = MaterialAlias.objects.create(variety=material.variety, alias_name="别名")
        a.is_active = False
        a.save()
        a.refresh_from_db()
        assert a.is_active is False

    def test_deactivate_conversion(self, material):
        u = MaterialUnitConversion.objects.create(
            variety=material.variety, site_unit="米", base_unit="kg", theoretical_weight_per_site_unit="0.0239"
        )
        u.is_active = False
        u.save()
        u.refresh_from_db()
        assert u.is_active is False
