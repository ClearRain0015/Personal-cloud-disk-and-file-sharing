from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import BaseUserCreationForm, UsernameField
from django.contrib.auth.validators import UnicodeUsernameValidator

from .services import save_registered_user


User = get_user_model()


class RegistrationForm(BaseUserCreationForm):
    username = UsernameField(
        label="用户名", max_length=141, validators=[UnicodeUsernameValidator()],
        help_text="可与他人同名。系统将自动添加随机后缀（如 #1234），登录和接收分享时请使用完整用户名。",
    )
    email = forms.EmailField(label="电子邮箱", required=False)

    class Meta(BaseUserCreationForm.Meta):
        model = User
        fields = ["username", "email"]

    def validate_unique(self):
        # The base name may repeat. Only the final suffixed username must be unique.
        self.instance.validate_unique(exclude=["username"])

    def save(self, commit=True):
        user = super().save(commit=False)
        if commit:
            save_registered_user(user)
        return user


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "email"]
        labels = {"first_name": "名", "last_name": "姓", "email": "电子邮箱"}
