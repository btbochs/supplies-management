"""T10: 附件校验测试。"""

from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError

from apps.attachments.services.validation import (
    detect_mime_type,
    sanitize_filename,
    validate_content,
    validate_extension,
    validate_file,
    validate_size,
)


class TestSanitizeFilename:
    def test_normal_filename(self):
        assert sanitize_filename("test.pdf") == "test.pdf"

    def test_path_traversal(self):
        assert sanitize_filename("../../etc/passwd") == "passwd"

    def test_hidden_file(self):
        with pytest.raises(ValidationError, match="文件名无效"):
            sanitize_filename(".hidden")

    def test_empty_filename(self):
        with pytest.raises(ValidationError, match="文件名无效"):
            sanitize_filename("")

    def test_chinese_filename(self):
        assert sanitize_filename("设计变更单.pdf") == "设计变更单.pdf"


class TestValidateExtension:
    def test_allowed_pdf(self):
        assert validate_extension("test.pdf") == "pdf"

    def test_allowed_jpg(self):
        assert validate_extension("photo.jpg") == "jpg"

    def test_allowed_jpeg(self):
        assert validate_extension("photo.jpeg") == "jpeg"

    def test_allowed_png(self):
        assert validate_extension("image.png") == "png"

    def test_allowed_gif(self):
        assert validate_extension("anim.gif") == "gif"

    def test_allowed_doc(self):
        assert validate_extension("doc.doc") == "doc"

    def test_allowed_docx(self):
        assert validate_extension("doc.docx") == "docx"

    def test_allowed_xls(self):
        assert validate_extension("sheet.xls") == "xls"

    def test_allowed_xlsx(self):
        assert validate_extension("sheet.xlsx") == "xlsx"

    def test_rejected_exe(self):
        with pytest.raises(ValidationError, match="不允许的文件类型"):
            validate_extension("virus.exe")

    def test_rejected_svg(self):
        with pytest.raises(ValidationError, match="不允许的文件类型"):
            validate_extension("icon.svg")

    def test_rejected_html(self):
        with pytest.raises(ValidationError, match="不允许的文件类型"):
            validate_extension("page.html")

    def test_rejected_js(self):
        with pytest.raises(ValidationError, match="不允许的文件类型"):
            validate_extension("script.js")

    def test_rejected_zip(self):
        with pytest.raises(ValidationError, match="不允许的文件类型"):
            validate_extension("archive.zip")

    def test_case_insensitive(self):
        assert validate_extension("test.PDF") == "pdf"


class TestValidateContent:
    def test_pdf_valid(self):
        validate_content(b"%PDF-1.4 content", "pdf")

    def test_pdf_invalid(self, txt_content):
        with pytest.raises(ValidationError, match="文件内容与扩展名 .* 不符"):
            validate_content(txt_content, "pdf")

    def test_jpg_valid(self, jpg_content):
        validate_content(jpg_content, "jpg")

    def test_jpg_invalid(self, txt_content):
        with pytest.raises(ValidationError, match="文件内容与扩展名 .* 不符"):
            validate_content(txt_content, "jpg")

    def test_png_valid(self, png_content):
        validate_content(png_content, "png")

    def test_png_invalid(self, txt_content):
        with pytest.raises(ValidationError, match="文件内容与扩展名 .* 不符"):
            validate_content(txt_content, "png")

    def test_txt_renamed_to_pdf(self, txt_content):
        with pytest.raises(ValidationError, match="文件内容与扩展名 .* 不符"):
            validate_content(txt_content, "pdf")


class TestValidateSize:
    def test_within_limit(self, settings):
        settings.ATTACHMENT_MAX_SIZE = 1024
        validate_size(512)

    def test_exceeds_limit(self, settings):
        settings.ATTACHMENT_MAX_SIZE = 1024
        with pytest.raises(ValidationError, match="文件大小超过限制"):
            validate_size(2048)

    def test_exactly_at_limit(self, settings):
        settings.ATTACHMENT_MAX_SIZE = 1024
        validate_size(1024)


class TestDetectMimeType:
    def test_pdf(self):
        assert detect_mime_type("test.pdf", b"%PDF-1.4") == "application/pdf"

    def test_jpg(self):
        assert detect_mime_type("photo.jpg", b"\xff\xd8\xff\xe0") == "image/jpeg"

    def test_png(self):
        assert detect_mime_type("image.png", b"\x89PNG\r\n\x1a\n") == "image/png"


class TestValidateFile:
    def test_valid_pdf(self, pdf_content):
        name, ext = validate_file("test.pdf", pdf_content)
        assert name == "test.pdf"
        assert ext == "pdf"

    def test_path_traversal_cleaned(self, pdf_content):
        name, ext = validate_file("../../etc/test.pdf", pdf_content)
        assert name == "test.pdf"

    def test_invalid_extension(self, exe_content):
        with pytest.raises(ValidationError, match="不允许的文件类型"):
            validate_file("virus.exe", exe_content)

    def test_content_mismatch(self, txt_content):
        with pytest.raises(ValidationError, match="文件内容与扩展名 .* 不符"):
            validate_file("fake.pdf", txt_content)
