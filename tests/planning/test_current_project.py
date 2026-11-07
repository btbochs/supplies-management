"""T3a: 当前项目机制测试。"""

from __future__ import annotations

import pytest
from django.contrib.auth.models import User
from django.test import RequestFactory

from apps.core.models import ProjectStatus
from apps.core.utils.project import (
    SESSION_KEY,
    auto_select_if_single_active,
    get_current_project,
    set_current_project,
)
from apps.planning.models import DemandPlan

pytestmark = pytest.mark.django_db


@pytest.fixture
def user(db):
    return User.objects.create_user(username="proj_test_user", password="test123")


@pytest.fixture
def request_factory():
    return RequestFactory()


class TestCurrentProjectUtils:
    def test_get_current_project_from_session(self, request_factory, user, project):
        request = request_factory.get("/")
        request.session = {SESSION_KEY: project.pk}
        request.user = user
        result = get_current_project(request)
        assert result == project

    def test_get_current_project_none(self, request_factory, user):
        request = request_factory.get("/")
        request.session = {}
        request.user = user
        result = get_current_project(request)
        assert result is None

    def test_get_current_project_archived(self, request_factory, user, project):
        project.status = ProjectStatus.ARCHIVED
        project.save()
        request = request_factory.get("/")
        request.session = {SESSION_KEY: project.pk}
        request.user = user
        result = get_current_project(request)
        assert result is None
        assert SESSION_KEY not in request.session

    def test_set_current_project(self, request_factory, user, project):
        request = request_factory.get("/")
        request.session = {}
        set_current_project(request, project)
        assert request.session[SESSION_KEY] == project.pk


class TestAutoSelect:
    def test_auto_select_single_active(self, request_factory, user, project):
        request = request_factory.get("/")
        request.session = {}
        request.user = user
        auto_select_if_single_active(request)
        assert request.session.get(SESSION_KEY) == project.pk

    def test_no_auto_select_multiple_active(self, request_factory, user, project, project2):
        request = request_factory.get("/")
        request.session = {}
        request.user = user
        auto_select_if_single_active(request)
        assert SESSION_KEY not in request.session

    def test_no_override_existing(self, request_factory, user, project, project2):
        request = request_factory.get("/")
        request.session = {SESSION_KEY: project.pk}
        request.user = user
        auto_select_if_single_active(request)
        assert request.session[SESSION_KEY] == project.pk


class TestDataIsolation:
    def test_query_filtered_by_project(self, submitted_plan, project2, team2, drawing2, planner_user, material):
        DemandPlan.objects.create(
            project=project2, team=team2, drawing=drawing2, submitted_by="李四", entered_by=planner_user
        )
        qs_p1 = DemandPlan.objects.filter(project=project2)
        qs_p2 = DemandPlan.objects.filter(project=submitted_plan.project)
        assert qs_p1.count() == 1
        assert qs_p2.count() == 1
        assert qs_p1.first().project == project2
        assert qs_p2.first().project == submitted_plan.project
