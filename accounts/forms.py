import unicodedata

from django import forms
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.forms import AuthenticationForm, BaseUserCreationForm, UsernameField
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.utils.functional import cached_property
from django.views.decorators.debug import sensitive_variables

from .services import save_registered_user


User = get_user_model()
USERNAME_MAX_LENGTH = User._meta.get_field(User.USERNAME_FIELD).max_length
EMAIL_MAX_LENGTH = User._meta.get_field("email").max_length


def matching_email_users(email, *, exclude_pk=None):
    candidates = User.objects.filter(email__iexact=email).only("username", "email")
    if exclude_pk is not None:
        candidates = candidates.exclude(pk=exclude_pk)
    # Some database collations also ignore accents. Only accept actual caseless matches.
    key = email.casefold()
    for user in candidates.iterator(chunk_size=32):
        if user.email.casefold() == key:
            yield user


class AccountAuthenticationForm(AuthenticationForm):
    username = forms.CharField(
        label="邮箱或完整用户名",
        widget=forms.TextInput(attrs={"autofocus": True, "autocapitalize": "none"}),
    )
    error_messages = {
        **AuthenticationForm.error_messages,
        "invalid_login": "邮箱、用户名或密码不正确。",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].max_length = EMAIL_MAX_LENGTH
        self.fields["username"].widget.attrs["maxlength"] = EMAIL_MAX_LENGTH

    @cached_property
    def identifier(self):
        return self.fields["username"].to_python(self["username"].value())

    @cached_property
    def login_user(self):
        if not self.identifier or len(self.identifier) > EMAIL_MAX_LENGTH:
            return None

        # Preserve the original username login, even for legacy email-shaped usernames.
        username = unicodedata.normalize("NFKC", self.identifier)
        if len(username) <= USERNAME_MAX_LENGTH:
            try:
                return User.objects.get_by_natural_key(username)
            except User.DoesNotExist:
                pass

        try:
            validate_email(self.identifier)
        except ValidationError:
            return None
        matches = matching_email_users(self.identifier)
        user = next(matches, None)
        return user if next(matches, None) is None else None

    @property
    def login_subject(self):
        user = self.login_user
        value = user.get_username() if user is not None else self.identifier[:EMAIL_MAX_LENGTH]
        return unicodedata.normalize("NFKC", value).casefold()

    @sensitive_variables()
    def clean(self):
        password = self.cleaned_data.get("password")
        if "username" not in self.cleaned_data or not password:
            return self.cleaned_data

        user = self.login_user
        if user is None:
            # Mirror Django's dummy hash for unknown usernames, without trying any account passwords.
            User().set_password(password)
            raise self.get_invalid_login_error()

        authenticated = authenticate(self.request, username=user.get_username(), password=password)
        if authenticated is None or authenticated.pk != user.pk:
            raise self.get_invalid_login_error()
        self.confirm_login_allowed(authenticated)
        self.user_cache = authenticated
        return self.cleaned_data


class LoginEmailFormMixin:
    def clean_email(self):
        email = self.cleaned_data["email"]
        current = self.instance
        if email and not (current.pk and current.email.casefold() == email.casefold()):
            if next(matching_email_users(email, exclude_pk=current.pk), None) is not None:
                raise ValidationError("该邮箱不能用于此账号，请换一个邮箱。", code="unavailable_email")
        return email


class RegistrationForm(LoginEmailFormMixin, BaseUserCreationForm):
    username = UsernameField(
        label="用户名", max_length=141, validators=[UnicodeUsernameValidator()],
        help_text="可与他人同名。系统将自动添加随机后缀（如 #1234），接收指定账号分享时请使用完整用户名。",
    )
    email = forms.EmailField(
        label="电子邮箱", max_length=EMAIL_MAX_LENGTH, required=False,
        help_text="可选。填写后可用邮箱和密码登录。",
    )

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


class ProfileForm(LoginEmailFormMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "email"]
        labels = {"first_name": "名", "last_name": "姓", "email": "电子邮箱"}
        help_texts = {"email": "可选。保存后可用此邮箱和密码登录。"}
