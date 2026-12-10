import unicodedata

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView, LogoutView, PasswordChangeView
from django.db import transaction
from django.urls import reverse_lazy
from django.views.decorators.debug import sensitive_post_parameters
from django.views.generic import CreateView, UpdateView
from django.utils.decorators import method_decorator

from audit.models import Event, Result
from audit.services import client_ip, record

from .forms import ProfileForm, RegistrationForm
from .services import AttemptDecision, consume_attempts


@method_decorator(sensitive_post_parameters(), name="dispatch")
class RegisterView(CreateView):
    form_class = RegistrationForm
    template_name = "accounts/form.html"
    extra_context = {"title": "创建账号", "action": "创建账号", "registration": True}
    success_url = reverse_lazy("accounts:login")

    @transaction.atomic
    def form_valid(self, form):
        response = super().form_valid(form)
        record(self.request, Event.REGISTER, actor=self.object)
        messages.success(self.request, "账号已创建，请登录。")
        return response


class AccountLoginView(LoginView):
    template_name = "accounts/form.html"
    extra_context = {"title": "登录网盘", "action": "登录", "login_page": True}

    def post(self, request, *args, **kwargs):
        subject = unicodedata.normalize("NFKC", request.POST.get("username", "")[:150]).casefold()
        decision = consume_attempts(
            ("login_ip", client_ip(request) or "unknown", 40),
            ("login_subject", subject, 10),
        )
        if decision is not AttemptDecision.ALLOW:
            if decision is AttemptDecision.FIRST_DENIAL:
                record(request, Event.LOGIN, Result.LIMITED)
            context = self.get_context_data(form=self.form_class(request=request))
            context["notice"] = "登录尝试次数过多，请稍后再试。"
            return self.render_to_response(context, status=429, headers={"Retry-After": "900"})
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        response = super().form_valid(form)
        record(self.request, Event.LOGIN, actor=form.get_user())
        return response

    def form_invalid(self, form):
        record(self.request, Event.LOGIN, Result.DENIED)
        return super().form_invalid(form)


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
