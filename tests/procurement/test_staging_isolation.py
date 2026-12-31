"""并行运行测试时，暂存目录必须每个测试独立，不能共用仓库里的 var/import_staging。

原因（node4 e2e 在 -n auto 下反复超时的根因）：
pytest-xdist 的每个 worker 有各自独立的测试数据库，但共用同一个文件系统。
采购计划的暂存数据放在 IMPORT_STAGING_ROOT/procurement/<user.pk>/ 下，
而 save_procurement_staging 保存前会删掉同一 user.pk 下的所有旧目录。
不同 worker 里 n4_planner 的主键会重复（各自的库都从小主键开始），
于是 A worker 刚存的暂存被 B worker 删掉，B 的草稿页拿不到数据就跳回选择页，
e2e 等不到 /procurement/plan/<pk>/edit/ 而超时。

修复：tests/conftest.py 里加了 autouse fixture，把 IMPORT_STAGING_ROOT 指到
每个测试自己的 tmp_path，测试不再写仓库目录。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from apps.procurement.services.procurement_plan import (
    load_procurement_staging,
    save_procurement_staging,
)

pytestmark = pytest.mark.django_db


def _repo_staging_root(settings) -> Path:
    return Path(settings.BASE_DIR) / "var" / "import_staging"


def test_staging_root_is_isolated_per_test(settings, tmp_path):
    root = Path(settings.IMPORT_STAGING_ROOT)
    assert root != _repo_staging_root(settings), "测试不能共用仓库里的 var/import_staging"
    assert root.is_relative_to(tmp_path), "暂存目录应该在本次测试自己的 tmp_path 下"


def test_save_staging_writes_into_isolated_root(settings, planner_user, project, demand_plan_with_items):
    item_ids = list(demand_plan_with_items.items.values_list("id", flat=True))

    staging_id = save_procurement_staging(planner_user, project, item_ids)

    data_path = Path(settings.IMPORT_STAGING_ROOT) / "procurement" / str(planner_user.pk) / staging_id / "data.json"
    assert data_path.exists(), "暂存数据应该写在隔离后的目录里"
    assert json.loads(data_path.read_text(encoding="utf-8"))["demand_item_ids"] == item_ids

    repo_path = _repo_staging_root(settings) / "procurement" / str(planner_user.pk) / staging_id
    assert not repo_path.exists(), "不应该往仓库目录里写暂存数据"

    assert load_procurement_staging(staging_id, planner_user, project)["demand_item_ids"] == item_ids
