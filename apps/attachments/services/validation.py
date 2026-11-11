"""T10: 附件校验。

校验扩展名、文件内容、大小。
"""

from __future__ import annotations

import mimetypes
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError

ALLOWED_EXTENSIONS = {"pdf", "jpg", "jpeg", "png", "gif", "doc", "docx", "xls", "xlsx"}

MAGIC_BYTES = {
    "pdf": [b"%PDF"],
    "jpg": [b"\xff\xd8\xff"],
    "jpeg": [b"\xff\xd8\xff"],
    "png": [b"\x89PNG\r\n\x1a\n"],
    "gif": [b"GIF87a", b"GIF89a"],
    "doc": [b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"],
    "docx": [b"PK\x03\x04"],
    "xls": [b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"],
    "xlsx": [b"PK\x03\x04"],
}


def sanitize_filename(filename: str) -> str:
    """清理文件名，防止路径穿越。"""
    name = Path(filename).name
    if not name or name.startswith("."):
        raise ValidationError("文件名无效")
    return name


def validate_extension(filename: str) -> str:
    """校验扩展名是否在允许列表，返回小写扩展名（不含点）。"""
    ext = Path(filename).suffix.lower().lstrip(".")
    if ext not in ALLOWED_EXTENSIONS:
        raise ValidationError(f"不允许的文件类型：.{ext}，允许的类型：{', '.join(sorted(ALLOWED_EXTENSIONS))}")
    return ext


def validate_content(file_content: bytes, extension: str) -> None:
    """校验文件内容与扩展名是否相符（检查文件头）。"""
    magic_list = MAGIC_BYTES.get(extension)
    if magic_list is None:
        return
    if not any(file_content.startswith(magic) for magic in magic_list):
        raise ValidationError(f"文件内容与扩展名 .{extension} 不符")


def validate_size(file_size: int) -> None:
    """校验文件大小是否超过限制。"""
    max_size = getattr(settings, "ATTACHMENT_MAX_SIZE", 20 * 1024 * 1024)
    if file_size > max_size:
        max_mb = max_size / (1024 * 1024)
        raise ValidationError(f"文件大小超过限制（最大 {max_mb:.0f} MB）")


def detect_mime_type(filename: str, file_content: bytes) -> str:
    """服务端识别 MIME 类型，不信任浏览器提交的值。"""
    content_type, _ = mimetypes.guess_type(filename)
    if content_type:
        return content_type
    if file_content.startswith(b"%PDF"):
        return "application/pdf"
    if file_content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if file_content.startswith(b"\x89PNG"):
        return "image/png"
    if file_content.startswith(b"GIF"):
        return "image/gif"
    if file_content.startswith(b"PK\x03\x04"):
        return "application/zip"
    if file_content.startswith(b"\xd0\xcf\x11\xe0"):
        return "application/msword"
    return "application/octet-stream"


def validate_file(filename: str, file_content: bytes) -> tuple[str, str]:
    """完整校验：文件名清理、扩展名、内容、大小。

    返回 (sanitized_name, extension)。
    """
    sanitized = sanitize_filename(filename)
    ext = validate_extension(sanitized)
    validate_content(file_content, ext)
    validate_size(len(file_content))
    return sanitized, ext
