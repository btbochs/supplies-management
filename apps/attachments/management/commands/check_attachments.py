"""T10: 附件对账管理命令。

核对数据库记录与磁盘文件：每条记录的文件是否存在、sha256 是否匹配；磁盘上有、数据库里没有的"孤儿文件"。
"""

from __future__ import annotations

import sys

from django.core.management.base import BaseCommand

from apps.attachments.models import Attachment
from apps.attachments.services.storage import (
    compute_sha256,
    get_attachment_root,
    get_full_path,
)


class Command(BaseCommand):
    help = "核对附件数据库记录与磁盘文件的一致性"

    def handle(self, *args, **options):
        total = 0
        missing = 0
        hash_mismatch = 0

        attachments = Attachment.objects.all()
        for att in attachments:
            total += 1
            full_path = get_full_path(att.stored_path)
            if not full_path.exists():
                missing += 1
                self.stderr.write(f"缺失文件：{att.stored_path} (ID={att.id}, {att.original_name})")
                continue

            content = full_path.read_bytes()
            actual_sha256 = compute_sha256(content)
            if actual_sha256 != att.sha256:
                hash_mismatch += 1
                self.stderr.write(
                    f"哈希不符：{att.stored_path} (ID={att.id}, 期望={att.sha256[:12]}..., 实际={actual_sha256[:12]}...)"
                )

        root = get_attachment_root()
        db_paths = set(Attachment.objects.values_list("stored_path", flat=True))
        orphan_count = 0
        if root.exists():
            for file_path in root.rglob("*"):
                if file_path.is_file():
                    rel_path = str(file_path.relative_to(root))
                    if rel_path not in db_paths:
                        orphan_count += 1
                        self.stderr.write(f"孤儿文件：{rel_path}")

        self.stdout.write(f"总数：{total}")
        self.stdout.write(f"缺失数：{missing}")
        self.stdout.write(f"哈希不符数：{hash_mismatch}")
        self.stdout.write(f"孤儿数：{orphan_count}")

        if missing > 0 or hash_mismatch > 0 or orphan_count > 0:
            self.stderr.write("对账失败，存在不一致")
            sys.exit(1)

        self.stdout.write(self.style.SUCCESS("对账通过"))
