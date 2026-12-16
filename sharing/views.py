from functools import wraps
from io import BytesIO, TextIOWrapper

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.timezone import now
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET, require_http_methods, require_POST
from PIL import Image

from accounts.services import AttemptDecision, consume_attempts
from core.exceptions import ResourceUnavailable
from audit.models import Event, Result
from audit.services import client_ip, record
from content_safety.models import State
from content_safety.services import ConfirmationRequired, state_for
from drive import services as drive
from drive.validators import IMAGE_FORMATS, PREVIEW_TYPES

from . import services
from .forms import ShareForm, UnlockForm
from .models import ShareAction, ShareLink, SharePermission


def share_page(action=ShareAction.OPEN):
    def decorate(view):
        @never_cache
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            try:
                return view(request, *args, **kwargs)
            except ConfirmationRequired as exc:
                return render(request, "drive/confirm.html", {
                    "file": exc.stored, "confirmation": exc.token, "share_id": kwargs["share_id"],
                })
            except services.ShareLoginRequired as exc:
                return redirect_to_login(reverse("sharing:detail", args=[exc.share_id]))
            except services.ShareDenied as exc:
                if exc.link:
                    services.log_access(request, exc.link, action, Result.DENIED)
                else:
                    record(request, Event.SHARE_ACCESS, Result.DENIED)
                return render(request, "sharing/unavailable.html", {"reason": str(exc)}, status=exc.status)
        return wrapped
    return decorate


@login_required
@never_cache
@sensitive_post_parameters()
@require_http_methods(["GET", "POST"])
def create(request, file_id):
    stored = drive.owned_file(request.user, file_id)
    form = ShareForm(request.POST if request.method == "POST" else None, owner=request.user)
    if request.method == "POST" and form.is_valid():
        try:
            share, token = services.create_link(request, file_id, **form.cleaned_data)
            address = request.build_absolute_uri(reverse("sharing:enter")) + "#" + token
            return render(request, "sharing/created.html", {"share": share, "address": address})
        except ValidationError as exc:
            form.add_error("permission", exc)
    return render(request, "sharing/create.html", {
        "form": form, "file": stored, "risk": State(state_for(stored)),
    })


@login_required
@never_cache
@require_GET
def history(request):
    shares = ShareLink.objects.filter(file__owner=request.user).select_related(
        "file", "recipient", "delivery",
    )
    paginator = Paginator(shares.order_by("-created_at", "-pk"), 25)
    return render(request, "sharing/history.html", {
        "page_obj": paginator.get_page(request.GET.get("page")), "now": now(),
    })


@login_required
@never_cache
@require_GET
def access_log(request, share_id):
    link = ShareLink.objects.filter(pk=share_id, file__owner=request.user).select_related(
        "file__safety", "recipient", "delivery",
    ).first()
    if not link:
        raise ResourceUnavailable("找不到该分享。")
    paginator = Paginator(link.accesses.select_related("user"), 25)
    return render(request, "sharing/access_log.html", {
        "share": link, "page_obj": paginator.get_page(request.GET.get("page")),
        "delivery": getattr(link, "delivery", None), "risk": State(state_for(link.file)), "now": now(),
    })


@login_required
@require_POST
def revoke(request, share_id):
    services.revoke_link(request, share_id)
    messages.success(request, "链接已撤销。")
    if request.POST.get("return_to") == "delivery":
        return redirect("sharing:access_log", share_id=share_id)
    return redirect("sharing:history")


@share_page()
@sensitive_post_parameters()
@require_http_methods(["GET", "POST"])
def enter(request):
    if request.method == "GET":
        return render(request, "sharing/enter.html")
    link = services.enter(request, request.POST.get("token", ""))
    return redirect("sharing:detail", share_id=link.pk)


def detail_context(link, granted, form=None):
    return {
        "share": link, "granted": granted, "form": form or UnlockForm(),
        "delivery": getattr(link, "delivery", None) if granted else None,
        "risk": State(state_for(link.file)) if granted else None,
        "can_preview": link.file.detected_type in PREVIEW_TYPES,
        "can_download": link.permission == SharePermission.DOWNLOAD,
        "downloads_available": link.max_downloads is None or link.download_count < link.max_downloads,
    }


@share_page()
@require_GET
def detail(request, share_id):
    link, granted, _ = services.session_link(request, share_id, require_grant=False)
    return render(request, "sharing/detail.html", detail_context(link, granted))


@share_page(ShareAction.UNLOCK)
@sensitive_post_parameters()
@require_POST
def unlock(request, share_id):
    link, granted, _ = services.session_link(request, share_id, require_grant=False)
    if granted:
        return redirect("sharing:detail", share_id=share_id)

    ip = client_ip(request) or "unknown"
    decision = consume_attempts(("share_ip", ip, 40), ("share_link_ip", f"{share_id}:{ip}", 8))
    if decision is not AttemptDecision.ALLOW:
        if decision is AttemptDecision.FIRST_DENIAL:
            services.log_access(request, link, ShareAction.UNLOCK, Result.LIMITED)
        response = render(request, "sharing/unavailable.html",
                          {"reason": "尝试次数过多，请稍后再试。"}, status=429)
        response["Retry-After"] = "900"
        return response

    form = UnlockForm(request.POST)
    if form.is_valid():
        if services.unlock(request, link, form.cleaned_data["password"]):
            return redirect("sharing:detail", share_id=share_id)
        form.add_error("password", "提取密码不正确。")
    services.log_access(request, link, ShareAction.UNLOCK, Result.DENIED)
    return render(request, "sharing/detail.html", detail_context(link, False, form), status=403)


@share_page(ShareAction.PREVIEW)
@require_GET
def preview(request, share_id):
    stored, handle = services.open_shared_file(request, share_id, ShareAction.PREVIEW)
    if stored.detected_type == "text/plain":
        with TextIOWrapper(handle, encoding="utf-8") as source:
            text = source.read(16_385)
        return render(request, "sharing/text_preview.html", {
            "name": stored.display_name, "text": text[:16_384], "truncated": len(text) > 16_384,
        })

    with handle, Image.open(handle, formats=[IMAGE_FORMATS[stored.detected_type]]) as image:
        output = BytesIO()
        image.thumbnail((1400, 1400))
        image.convert("RGBA").save(output, "PNG")
    return HttpResponse(output.getvalue(), content_type="image/png")


@share_page(ShareAction.RECEIVE)
@require_POST
def receive(request, share_id):
    try:
        services.receive(request, share_id)
    except services.ShareDenied as exc:
        if exc.status != 409:
            raise
        services.log_access(request, exc.link, ShareAction.RECEIVE, Result.DENIED)
        messages.error(request, str(exc))
        return render(request, "sharing/detail.html", detail_context(exc.link, True), status=409)
    return redirect("sharing:detail", share_id=share_id)


@share_page(ShareAction.DOWNLOAD)
@require_POST
def download(request, share_id):
    stored, handle = services.open_shared_file(request, share_id, ShareAction.DOWNLOAD)
    try:
        return drive.attachment(stored, handle)
    except Exception:
        handle.close()
        raise
