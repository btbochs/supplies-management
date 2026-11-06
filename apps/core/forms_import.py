"""T2: 物资编码导入表单。"""

from __future__ import annotations

from django import forms


class ImportUploadForm(forms.Form):
    file = forms.FileField(
        label="选择 Excel 文件",
        help_text="只支持 .xlsx 格式，最大 10 MB",
    )
