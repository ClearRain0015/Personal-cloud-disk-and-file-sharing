import unicodedata
from urllib.parse import unquote, urlsplit

from django.conf import settings
from django.contrib import messages
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView, LogoutView, PasswordChangeView
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import Http404
from django.shortcuts import redirect
from django.urls import reverse, reverse_lazy
from django.views.decorators.debug import sensitive_post_parameters
from django.views.generic import CreateView, UpdateView
from django.utils.decorators import method_decorator

from audit.models import Event, Result
from audit.services import client_ip, record

from .forms import USERNAME_MAX_LENGTH, AccountAuthenticationForm, ProfileForm, RegistrationForm
from .services import AttemptDecision, consume_attempts


@method_decorator(sensitive_post_parameters(), name="dispatch")
class RegisterView(CreateView):
    form_class = RegistrationForm
    template_name = "accounts/form.html"
    extra_context = {"title": "创建账号", "action": "创建账号", "registration": True}
    success_url = reverse_lazy("accounts:login")

    def dispatch(self, request, *args, **kwargs):
        if not settings.PUBLIC_REGISTRATION:
            raise Http404
        if request.user.is_authenticated:
            return redirect("drive:index")
        return super().dispatch(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        decision = consume_attempts(("register_ip", client_ip(request) or "unknown", 10), window_seconds=600)
        if decision is not AttemptDecision.ALLOW:
            if decision is AttemptDecision.FIRST_DENIAL:
                record(request, Event.REGISTER, Result.LIMITED)
            self.object = None
            context = self.get_context_data(form=self.form_class(), notice="注册请求过多，请稍后再试。")
            return self.render_to_response(context, status=429, headers={"Retry-After": "600"})
        return super().post(request, *args, **kwargs)

    @transaction.atomic
    def form_valid(self, form):
        try:
            response = super().form_valid(form)
        except ValidationError as exc:
            form.add_error("username", exc)
            return self.form_invalid(form)
        record(self.request, Event.REGISTER, actor=self.object)
        messages.success(self.request, f"账号已创建。完整用户名为 {self.object.username}，可用于登录和接收分享。")
        return response


class AccountLoginView(LoginView):
    form_class = AccountAuthenticationForm
    template_name = "accounts/form.html"
    audit_scope = ""
    extra_context = {"title": "登录网盘", "action": "登录", "login_page": True}

    def get_login_subject(self, form):
        return form.login_subject

    def post(self, request, *args, **kwargs):
        # Apply the IP limit before resolving any submitted login identifier in the database.
        decision = consume_attempts(("login_ip", client_ip(request) or "unknown", 40))
        if decision is not AttemptDecision.ALLOW:
            return self.rate_limited(decision)
        form = self.get_form()
        decision = consume_attempts(("login_subject", self.get_login_subject(form), 10))
        if decision is not AttemptDecision.ALLOW:
            return self.rate_limited(decision)
        if form.is_valid():
            return self.form_valid(form)
        return self.form_invalid(form)

    def rate_limited(self, decision):
        if decision is AttemptDecision.FIRST_DENIAL:
            record(self.request, Event.LOGIN, Result.LIMITED, object_type=self.audit_scope)
        form = self.get_form_class()(request=self.request)
        context = self.get_context_data(form=form, notice="登录尝试次数过多，请稍后再试。")
        return self.render_to_response(context, status=429, headers={"Retry-After": "900"})

    def form_valid(self, form):
        response = super().form_valid(form)
        record(self.request, Event.LOGIN, actor=form.get_user(), object_type=self.audit_scope)
        return response

    def form_invalid(self, form):
        record(self.request, Event.LOGIN, Result.DENIED, object_type=self.audit_scope)
        return super().form_invalid(form)


class OperationsLoginView(AccountLoginView):
    form_class = AdminAuthenticationForm
    audit_scope = "operations"
    extra_context = {
        "title": "管理员登录", "action": "登录运维后台", "login_page": True, "operator_login": True,
    }

    def get_login_subject(self, form):
        username = form.data.get("username", "")[:USERNAME_MAX_LENGTH].strip()
        return unicodedata.normalize("NFKC", username).casefold()

    def get_redirect_url(self):
        target = super().get_redirect_url()
        path = unquote(urlsplit(target).path)
        if (target.startswith(reverse("operations:index")) and ".." not in path.split("/")
                and "\\" not in path and path != reverse("operations:login")):
            return target
        return ""

    def get_default_redirect_url(self):
        return reverse("operations:index")


class AccountLogoutView(LogoutView):
    def post(self, request, *args, **kwargs):
        actor = request.user if request.user.is_authenticated else None
        response = super().post(request, *args, **kwargs)
        if actor is not None:
            record(request, Event.LOGOUT, actor=actor)
        return response


class AccountPasswordView(PasswordChangeView):
    template_name = "accounts/form.html"
    success_url = reverse_lazy("accounts:profile")
    extra_context = {"title": "修改密码", "action": "保存密码"}

    @transaction.atomic
    def form_valid(self, form):
        response = super().form_valid(form)
        record(self.request, Event.PASSWORD_CHANGE)
        messages.success(self.request, "密码已更新。")
        return response


class ProfileView(LoginRequiredMixin, UpdateView):
    form_class = ProfileForm
    template_name = "accounts/form.html"
    success_url = reverse_lazy("accounts:profile")
    extra_context = {"title": "个人资料", "action": "保存资料", "profile": True}

    def get_object(self, queryset=None):
        return self.request.user

    @transaction.atomic
    def form_valid(self, form):
        response = super().form_valid(form)
        record(self.request, Event.PROFILE_UPDATE)
        messages.success(self.request, "资料已保存。")
        return response
