"""T1: 全量重建物资的 lineage_group_id。"""

from __future__ import annotations

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.core.models import MaterialMaster
from apps.core.services.material import compute_lineage_group_id


class Command(BaseCommand):
    help = "全量重建所有物资的 lineage_group_id（规范化规则调整后使用）"

    def handle(self, *args, **options):
        count = 0
        with transaction.atomic():
            for m in MaterialMaster.objects.select_related(
                "variety", "standard_reference", "material_texture", "pressure_grade"
            ).all():
                new_id = compute_lineage_group_id(m)
                if m.lineage_group_id != new_id:
                    m.lineage_group_id = new_id
                    m.save(update_fields=["lineage_group_id"])
                count += 1
        self.stdout.write(self.style.SUCCESS(f"已重建 {count} 条物资的 lineage_group_id"))
