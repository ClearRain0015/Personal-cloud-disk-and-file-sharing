from uuid import uuid4

from django import forms
from django.contrib.auth import get_user_model

from .models import SharePermission


class ShareForm(forms.Form):
    request_id = forms.UUIDField(widget=forms.HiddenInput, initial=uuid4, required=False)
    permission = forms.ChoiceField(label="访问权限", choices=SharePermission.choices,
                                   initial=SharePermission.DOWNLOAD)
    expires_hours = forms.IntegerField(label="有效期（小时）", min_value=1, max_value=720, initial=24)
    password = forms.CharField(label="提取密码", widget=forms.PasswordInput, strip=False,
                               min_length=6, max_length=128, required=False)
    max_downloads = forms.IntegerField(label="下载次数上限", min_value=1, max_value=1_000_000,
                                       required=False, help_text="留空表示不限次。")

    recipient = forms.CharField(label="指定接收账号", max_length=150, required=False,
                                help_text="填写完整用户名（含已有的 # 后缀）。留空时开放给持有链接的访客。")

    require_receipt = forms.BooleanField(
        label="创建交付单，要求接收人签收", required=False,
        help_text="请指定接收账号并允许下载。接收人下载原件后可确认收到。",
    )

    def __init__(self, *args, owner=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.owner = owner

    def clean_recipient(self):
        username = self.cleaned_data["recipient"]
        if not username:
            return None
        accounts = get_user_model().objects.filter(username=username, is_active=True)
        recipient = accounts.exclude(pk=self.owner.pk).first() if self.owner else accounts.first()
        if recipient is None:
            raise forms.ValidationError("请填写可用的其他账号。")
        return recipient

    def clean(self):
        cleaned = super().clean()
        if {"hours", "audience", "username"}.intersection(self.data):
            raise forms.ValidationError("请使用新版分享字段，指定账号填入 recipient。")
        if cleaned.get("permission") == SharePermission.VIEW and cleaned.get("max_downloads"):
            self.add_error("max_downloads", "仅查看链接无需设置下载次数。")
        if cleaned.get("require_receipt"):
            if "recipient" in cleaned and not cleaned["recipient"]:
                self.add_error("recipient", "交付单需要指定接收账号。")
            if cleaned.get("permission") == SharePermission.VIEW:
                self.add_error("permission", "交付单需要允许下载原件。")
        return cleaned


class ClassicShareForm(forms.Form):
    """The original develop form has a smaller, download-only contract."""
    request_id = forms.UUIDField(widget=forms.HiddenInput, initial=uuid4)
    audience = forms.ChoiceField(label="接收范围", choices=[("public", "持链接的访客"), ("account", "指定账号")])
    username = forms.CharField(label="接收账号", required=False, max_length=150)
    hours = forms.TypedChoiceField(label="有效期", coerce=int, initial=24,
                                   choices=[(1, "1 小时"), (24, "1 天"), (168, "7 天")])

    def clean(self):
        data = super().clean()
        if (ShareForm.base_fields.keys() - {"request_id"}).intersection(self.data):
            raise forms.ValidationError("高级分享选项请通过新版分享表单提交。")
        if data.get("audience") == "account" and not data.get("username"):
            self.add_error("username", "请填写接收账号。")
        return data

    def share_data(self):
        data = self.cleaned_data
        return {
            "request_id": data["request_id"], "expires_hours": data["hours"],
            "permission": SharePermission.DOWNLOAD,
            "recipient": data["username"] if data["audience"] == "account" else "",
        }


class UnlockForm(forms.Form):
    password = forms.CharField(label="提取密码", widget=forms.PasswordInput, max_length=128, strip=False)
