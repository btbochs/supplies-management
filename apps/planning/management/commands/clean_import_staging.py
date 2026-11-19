"""T4: 清理过期的导入临时数据。"""

from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone


class Command(BaseCommand):
    help = "清理过期的需求计划导入临时数据"

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="只列出将要清理的目录，不实际删除",
        )
        parser.add_argument(
            "--hours",
            type=int,
            default=None,
            help="覆盖默认的过期小时数（默认读取 IMPORT_STAGING_HOURS 配置）",
        )

    def handle(self, *args, **options):
        staging_root = Path(
            getattr(settings, "IMPORT_STAGING_ROOT", Path(settings.BASE_DIR) / "var" / "import_staging")
        )
        hours = options["hours"] or getattr(settings, "IMPORT_STAGING_HOURS", 24)
        dry_run = options["dry_run"]
        cutoff = timezone.now() - timezone.timedelta(hours=hours)

        if not staging_root.exists():
            self.stdout.write("临时数据目录不存在，无需清理")
            return

        cleaned = 0
        for user_dir in staging_root.iterdir():
            if not user_dir.is_dir():
                continue
            for staging_dir in user_dir.iterdir():
                if not staging_dir.is_dir():
                    continue
                json_path = staging_dir / "data.json"
                if not json_path.exists():
                    if not dry_run:
                        shutil.rmtree(staging_dir, ignore_errors=True)
                    cleaned += 1
                    continue

                import json

                data = json.loads(json_path.read_text(encoding="utf-8"))
                created_at = datetime.fromisoformat(data.get("created_at", "1970-01-01T00:00:00+00:00"))
                if timezone.is_naive(created_at):
                    created_at = timezone.make_aware(created_at)

                if created_at < cutoff:
                    if dry_run:
                        self.stdout.write(f"将清理：{staging_dir}")
                    else:
                        shutil.rmtree(staging_dir, ignore_errors=True)
                    cleaned += 1

        if dry_run:
            self.stdout.write(f"将清理 {cleaned} 个过期临时目录")
        else:
            self.stdout.write(self.style.SUCCESS(f"已清理 {cleaned} 个过期临时目录"))
