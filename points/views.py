from uuid import uuid4

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.forms import UUIDField
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from drive.services import ensure_space

from . import services


@login_required
@never_cache
@require_GET
def index(request):
    return render(request, "points/index.html", {
        "summary": services.overview(request.user),
        "space": ensure_space(request.user),
        "page_obj": services.history(request.user, request.GET.get("page")),
        "request_id": uuid4(),
    })


@login_required
@require_POST
def check_in(request):
    entry, created = services.check_in(request)
    messages.success(request, f"签到成功，获得 {entry.points} 积分。" if created else "今天已签到。")
    return redirect("points:index")


@login_required
@require_POST
def redeem(request):
    try:
        request_id = UUIDField().clean(request.POST.get("request_id"))
        _, created = services.redeem(request, request_id)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    else:
        messages.success(request, "兑换成功，网盘容量已增加。" if created else "这笔兑换已完成。")
    return redirect("points:index")
