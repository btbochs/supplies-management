"""Register default business objects for attachment support.

This module is called from apps.py ready() to register business objects
that support attachments with their allowed types and permissions.
"""

from apps.attachments.models import AttachmentType
from apps.attachments.registry import register
from apps.planning.models import DemandPlan, DemandPlanImportBatch
from apps.procurement.models import ProcurementContract, ProcurementPlan


def register_defaults():
    """Register default business objects for attachment support."""
    register(
        DemandPlan,
        allowed_types=[
            AttachmentType.CHANGE_EVIDENCE,
            AttachmentType.WECHAT_RECORD,
            AttachmentType.OTHER,
        ],
        upload_groups=["计划员", "信息管理员"],
        delete_groups=["计划员", "信息管理员"],
        view_groups=["计划员", "信息管理员", "仓库管理员", "部门主管"],
    )
    register(
        DemandPlanImportBatch,
        allowed_types=[AttachmentType.IMPORT_SOURCE],
        upload_groups=[],
        delete_groups=[],
        view_groups=["计划员", "信息管理员", "仓库管理员", "部门主管"],
    )
    register(
        ProcurementPlan,
        allowed_types=[AttachmentType.OTHER],
        upload_groups=["计划员", "信息管理员"],
        delete_groups=["计划员", "信息管理员"],
        view_groups=["计划员", "信息管理员", "仓库管理员", "部门主管"],
    )
    register(
        ProcurementContract,
        allowed_types=[AttachmentType.CONTRACT, AttachmentType.OTHER],
        upload_groups=["计划员", "信息管理员"],
        delete_groups=["计划员", "信息管理员"],
        view_groups=["计划员", "信息管理员", "仓库管理员", "部门主管"],
    )
