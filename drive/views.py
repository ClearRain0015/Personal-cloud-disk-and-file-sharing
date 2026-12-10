from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.db.models import Max, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_http_methods, require_POST, require_safe

from . import services
from .forms import RenameForm, ShareForm, SignInForm, SignUpForm, UploadForm
from .models import AuditEvent, ShareLink


class SignInView(LoginView):
    template_name = "drive/login.html"
    authentication_form = SignInForm

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["registration_open"] = settings.PUBLIC_REGISTRATION
        return context

    def post(self, request, *args, **kwargs):
        if not services.allow_auth_attempt(request):
            form = self.get_form_class()(request=request)
            return self.render_to_response(self.get_context_data(form=form, limited=True), status=429)
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        response = super().form_valid(form)
        services.audit(AuditEvent.Action.SIGN_IN, actor=self.request.user, owner=self.request.user)
        return response

    def form_invalid(self, form):
        services.audit(AuditEvent.Action.SIGN_IN, allowed=False)
        return super().form_invalid(form)


class SignOutView(LogoutView):
    def post(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            services.audit(AuditEvent.Action.SIGN_OUT, actor=request.user, owner=request.user)
        return super().post(request, *args, **kwargs)


@require_http_methods(["GET", "POST"])
def register(request):
    if not settings.PUBLIC_REGISTRATION:
        raise Http404
    if request.user.is_authenticated:
        return redirect("files")
    form = SignUpForm(request.POST if request.method == "POST" else None)
    if request.method == "POST":
        if not services.allow_auth_attempt(request, signup=True):
            return render(request, "drive/register.html", {"form": SignUpForm(), "limited": True}, status=429)
        if form.is_valid():
            try:
                form.save()
            except IntegrityError:
                form.add_error("username", "该用户名已被使用。")
            else:
                messages.success(request, "账号已创建，请登录。")
                return redirect("login")
    return render(request, "drive/register.html", {"form": form})


def page_for(request, items):
    return Paginator(items, 20).get_page(request.GET.get("page"))


@login_required
@require_safe
def files(request):
    items = services.owned_files(request.user).order_by("-created_at", "id")
    return render(request, "drive/files.html", {
        "section": "files", "page": page_for(request, items),
        "used": services.bytes_used(request.user), "quota": settings.USER_QUOTA_BYTES,
        "max_file": settings.MAX_FILE_BYTES,
    })


@login_required
@require_POST
def upload(request):
    if not services.allow_requests([(f"upload:{request.user.pk}", 30)]):
        messages.error(request, "上传请求过多，请稍后再试。")
        return redirect("files")
    form = UploadForm(request.POST, request.FILES)
    if getattr(request, "upload_over_limit", False):
        messages.error(request, "文件超过单文件大小限制。")
    elif form.is_valid():
        try:
            services.save_upload(form.cleaned_data["file"], request.user)
        except ValueError as error:
            messages.error(request, str(error))
        else:
            messages.success(request, "文件已上传。")
    else:
        messages.error(request, "请选择一个非空文件。")
    return redirect("files")


def file_context(file, image_url):
    return {
        "file": file,
        "preview_image_url": image_url if file.preview_kind == "image" else "",
        "preview_text": services.text_preview(file) if file.preview_kind == "text" else None,
    }


def file_page(request, file, *, rename_form=None, share_form=None, status=200):
    context = file_context(file, reverse("file-image", args=[file.id]))
    context.update({
        "section": "files",
        "rename_form": rename_form if rename_form is not None else RenameForm(initial={"name": file.name}),
        "share_form": share_form if share_form is not None else ShareForm(owner=request.user),
    })
    return render(request, "drive/file.html", context, status=status)


@login_required
@require_safe
def file_detail(request, file_id):
    return file_page(request, get_object_or_404(services.owned_files(request.user), pk=file_id))


@login_required
@require_GET
def file_download(request, file_id):
    file = get_object_or_404(services.owned_files(request.user), pk=file_id)
    return services.download(file, request.user)


@login_required
@require_safe
def file_image(request, file_id):
    file = get_object_or_404(services.owned_files(request.user), pk=file_id)
    return services.image_preview(file)


@login_required
@require_POST
def file_rename(request, file_id):
    form = RenameForm(request.POST)
    if form.is_valid():
        services.change_file(request.user, file_id, AuditEvent.Action.RENAME, name=form.cleaned_data["name"])
        messages.success(request, "文件名已更新。")
        return redirect("file-detail", file_id=file_id)
    file = get_object_or_404(services.owned_files(request.user), pk=file_id)
    return file_page(request, file, rename_form=form, status=400)


@login_required
@require_POST
def file_trash(request, file_id):
    services.change_file(request.user, file_id, AuditEvent.Action.TRASH)
    messages.success(request, "文件已移入回收站，原分享已失效。")
    return redirect("files")


@login_required
@require_safe
def trash(request):
    items = services.owned_files(request.user, trashed=True).order_by("-trashed_at", "id")
    return render(request, "drive/trash.html", {"section": "trash", "page": page_for(request, items)})


@login_required
@require_POST
def file_restore(request, file_id):
    try:
        services.change_file(request.user, file_id, AuditEvent.Action.RESTORE)
    except ValueError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, "文件已恢复。")
    return redirect("trash")


@login_required
@require_http_methods(["GET", "POST"])
def file_purge(request, file_id):
    if request.method == "POST":
        services.change_file(request.user, file_id, AuditEvent.Action.PURGE)
        messages.success(request, "文件已永久删除。")
        return redirect("trash")
    file = get_object_or_404(services.owned_files(request.user, trashed=True), pk=file_id)
    return render(request, "drive/purge.html", {"section": "trash", "file": file})


@login_required
@require_safe
def shares(request):
    links = ShareLink.objects.filter(file__owner=request.user).select_related("file", "recipient").annotate(
        last_download=Max("events__created_at", filter=Q(events__action=AuditEvent.Action.SHARE_DOWNLOAD, events__allowed=True)),
    ).order_by("-created_at", "id")
    return render(request, "drive/shares.html", {"section": "shares", "page": page_for(request, links)})


@login_required
@require_POST
def share_create(request, file_id):
    file = get_object_or_404(services.owned_files(request.user), pk=file_id)
    form = ShareForm(request.POST, owner=request.user)
    if not form.is_valid():
        return file_page(request, file, share_form=form, status=400)
    link, token = services.create_share(
        request.user, file_id, request_id=form.cleaned_data["request_id"], hours=form.cleaned_data["hours"],
        recipient=form.cleaned_data.get("recipient"),
    )
    if link is None:
        messages.info(request, "这条分享已创建。")
        return redirect("shares")
    url = request.build_absolute_uri(reverse("share-open", args=[token]))
    return render(request, "drive/share_created.html", {"section": "shares", "link": link, "url": url}, status=201)


@login_required
@require_POST
def share_revoke(request, share_id):
    services.revoke_share(request.user, share_id)
    messages.success(request, "分享已撤销。")
    return redirect("shares")


def share_unavailable(request):
    return render(request, "drive/share_unavailable.html", status=404)


@require_safe
def share_open(request, token):
    link, allowed = services.share_access(token, request.user)
    if not allowed:
        return share_unavailable(request)
    context = file_context(link.file, reverse("share-image", args=[token]))
    context.update({"link": link, "download_url": reverse("share-download", args=[token])})
    return render(request, "drive/share_open.html", context)


@require_GET
def share_download(request, token):
    link, allowed = services.share_access(token, request.user)
    if not allowed:
        if link is not None:
            actor = request.user if request.user.is_authenticated else None
            services.audit(AuditEvent.Action.SHARE_DOWNLOAD, actor=actor, share=link, allowed=False)
        return share_unavailable(request)
    return services.download(link.file, request.user, share=link)


@require_safe
def share_image(request, token):
    link, allowed = services.share_access(token, request.user)
    if not allowed:
        return share_unavailable(request)
    return services.image_preview(link.file)


@login_required
@require_safe
def events(request):
    history = AuditEvent.objects.filter(owner=request.user).select_related("actor").order_by("-created_at", "-id")
    return render(request, "drive/events.html", {"section": "events", "page": page_for(request, history)})


def not_found(request, exception):
    return render(request, "drive/not_found.html", status=404)
