from django import forms

from .models import SharePermission


class ShareForm(forms.Form):
    permission = forms.ChoiceField(label="访问权限", choices=SharePermission.choices,
                                   initial=SharePermission.DOWNLOAD)
    expires_hours = forms.IntegerField(label="有效期（小时）", min_value=1, max_value=720, initial=24)
    password = forms.CharField(label="提取密码", widget=forms.PasswordInput, strip=False,
                               min_length=6, max_length=128, required=False)
    max_downloads = forms.IntegerField(label="下载次数上限", min_value=1, max_value=1_000_000,
                                       required=False, help_text="留空表示不限次。")

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("permission") == SharePermission.VIEW and cleaned.get("max_downloads"):
            self.add_error("max_downloads", "仅查看链接无需设置下载次数。")
        return cleaned


class UnlockForm(forms.Form):
    password = forms.CharField(label="提取密码", widget=forms.PasswordInput, max_length=128, strip=False)
