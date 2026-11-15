"""T10: 附件存储测试。"""

from __future__ import annotations

from datetime import datetime

from apps.attachments.services.storage import (
    compute_sha256,
    delete_file,
    file_exists,
    generate_stored_path,
    get_full_path,
    read_file,
    save_file,
)


class TestStorage:
    def test_generate_stored_path_format(self):
        now = datetime(2026, 11, 10)
        path = generate_stored_path("pdf", now=now)
        assert path.startswith("2026/11/")
        assert path.endswith(".pdf")
        assert len(path.split("/")) == 3

    def test_generate_stored_path_unique(self):
        path1 = generate_stored_path("pdf")
        path2 = generate_stored_path("pdf")
        assert path1 != path2

    def test_compute_sha256(self):
        content = b"hello world"
        sha = compute_sha256(content)
        assert len(sha) == 64
        assert sha == "b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9"

    def test_save_and_read_file(self, attachment_root):
        stored_path = "2026/11/test.txt"
        content = b"test content"
        save_file(stored_path, content)
        assert file_exists(stored_path)
        assert read_file(stored_path) == content

    def test_delete_file(self, attachment_root):
        stored_path = "2026/11/delete_me.txt"
        save_file(stored_path, b"to delete")
        assert file_exists(stored_path)
        delete_file(stored_path)
        assert not file_exists(stored_path)

    def test_read_nonexistent_file(self, attachment_root):
        assert read_file("nonexistent/file.txt") is None

    def test_file_exists_false(self, attachment_root):
        assert not file_exists("nonexistent/file.txt")

    def test_get_full_path(self, attachment_root):
        full = get_full_path("2026/11/test.pdf")
        assert full == attachment_root / "2026/11/test.pdf"

    def test_save_creates_directories(self, attachment_root):
        stored_path = "2027/01/deep/nested/test.pdf"
        save_file(stored_path, b"nested content")
        assert file_exists(stored_path)
