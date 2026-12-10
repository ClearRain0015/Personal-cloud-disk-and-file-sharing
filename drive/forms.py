from uuid import uuid4

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm


User = get_user_model()


class SignInForm(AuthenticationForm):
    username = forms.CharField(max_length=150, label="用户名", widget=forms.TextInput(attrs={"autocomplete": "username", "autofocus": True}))
    password = forms.CharField(max_length=256, strip=False, label="密码", widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))
    error_messages = {
        "invalid_login": "用户名或密码错误。",
        "inactive": "用户名或密码错误。",
    }


class SignUpForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        labels = {"username": "用户名"}
        help_texts = {"username": "可使用字母、数字和 @ . + - _。"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs["autocomplete"] = "username"
        self.fields["password1"].max_length = 256
        self.fields["password1"].help_text = "至少 10 个字符，避免常见口令和纯数字。"
        self.fields["password2"].max_length = 256
        self.fields["password2"].help_text = ""

    def clean_password1(self):
        password = self.cleaned_data["password1"]
        if len(password) > 256:
            raise forms.ValidationError("密码最多 256 个字符。")
        return password

    def clean_password2(self):
        password = self.cleaned_data["password2"]
        if len(password) > 256:
            raise forms.ValidationError("密码最多 256 个字符。")
        return password


class UploadForm(forms.Form):
    file = forms.FileField(label="选择文件")


class RenameForm(forms.Form):
    name = forms.CharField(label="文件名", max_length=180)


class ShareForm(forms.Form):
    PUBLIC = "public"
    ACCOUNT = "account"
    request_id = forms.UUIDField(widget=forms.HiddenInput, initial=uuid4)
    audience = forms.ChoiceField(
        label="可下载的人",
        choices=[(PUBLIC, "持链接的任何人"), (ACCOUNT, "指定账号")],
    )
    username = forms.CharField(label="接收者用户名", max_length=150, required=False)
    hours = forms.TypedChoiceField(
        label="有效期",
        choices=[(1, "1 小时"), (24, "1 天"), (168, "7 天")],
        coerce=int,
        initial=24,
    )

    def __init__(self, *args, owner, **kwargs):
        super().__init__(*args, **kwargs)
        self.owner = owner

    def clean(self):
        data = super().clean()
        if data.get("audience") != self.ACCOUNT:
            return data
        username = data.get("username", "")
        recipient = User.objects.filter(username=username, is_active=True).exclude(pk=self.owner.pk).first()
        if recipient is None:
            self.add_error("username", "请输入其他有效账号的用户名。")
        else:
            data["recipient"] = recipient
        return data
