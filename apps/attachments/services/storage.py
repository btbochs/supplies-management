"""T10: 附件存储。

文件保存、路径生成、SHA256 计算。
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime
from pathlib import Path

from django.conf import settings


def get_attachment_root() -> Path:
    """获取附件根目录。"""
    root = getattr(settings, "ATTACHMENT_ROOT", Path(settings.MEDIA_ROOT))
    return Path(root)


def generate_stored_path(extension: str, now: datetime | None = None) -> str:
    """生成存储路径（相对附件根目录），格式：YYYY/MM/<uuid>.<ext>"""
    if now is None:
        now = datetime.now()
    subdir = now.strftime("%Y/%m")
    filename = f"{uuid.uuid4().hex}.{extension}"
    return f"{subdir}/{filename}"


def compute_sha256(file_content: bytes) -> str:
    """计算文件内容的 SHA256 哈希。"""
    return hashlib.sha256(file_content).hexdigest()


def save_file(stored_path: str, file_content: bytes) -> Path:
    """保存文件到磁盘，返回完整路径。"""
    root = get_attachment_root()
    full_path = root / stored_path
    full_path.parent.mkdir(parents=True, exist_ok=True)
    full_path.write_bytes(file_content)
    return full_path


def delete_file(stored_path: str) -> None:
    """从磁盘删除文件（用于事务失败清理）。"""
    root = get_attachment_root()
    full_path = root / stored_path
    if full_path.exists():
        full_path.unlink()


def file_exists(stored_path: str) -> bool:
    """检查文件是否存在。"""
    root = get_attachment_root()
    full_path = root / stored_path
    return full_path.exists()


def read_file(stored_path: str) -> bytes | None:
    """读取文件内容，不存在返回 None。"""
    root = get_attachment_root()
    full_path = root / stored_path
    if not full_path.exists():
        return None
    return full_path.read_bytes()


def get_full_path(stored_path: str) -> Path:
    """获取文件的完整路径。"""
    root = get_attachment_root()
    return root / stored_path
