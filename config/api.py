import json
from functools import wraps
from uuid import UUID

from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.urls import path
from django.views.decorators.cache import never_cache

from audit.middleware import ResourceUnavailable
from audit.models import Event, Result
from audit.services import record
from drive.listing import directory_listing
from drive.services import ensure_space
from points import services as points


def error(code, message, status):
    return JsonResponse({"error": {"code": code, "message": message}}, status=status)


def endpoint(method="GET", *, public=False):
    def decorate(view):
        @never_cache
        @wraps(view)
        def wrapped(request):
            if request.method != method:
                response = error("method_not_allowed", f"请使用 {method} 请求。", 405)
                response["Allow"] = method
                return response
            if not public and not request.user.is_authenticated:
                return error("login_required", "请先登录。", 401)
            return view(request)
        return wrapped
    return decorate


@endpoint(public=True)
def session(request):
    user = request.user
    return JsonResponse({
        "authenticated": user.is_authenticated,
        "user": {"id": user.pk, "username": user.get_username()} if user.is_authenticated else None,
    })


@endpoint()
def space(request):
    current = ensure_space(request.user)
    return JsonResponse({
        "root_folder_id": current.root_folder_id,
        "quota_bytes": current.quota_bytes,
        "used_bytes": current.used_bytes,
        "available_bytes": current.quota_bytes - current.used_bytes,
    })


def folder_info(folder):
    return {"id": folder.pk, "name": folder.name, "parent_id": folder.parent_id}


def page_info(page, items):
    return {"items": items, "page": page.number, "pages": page.paginator.num_pages,
            "total": page.paginator.count}


@endpoint()
def folders(request):
    folder_id = request.GET.get("folder_id")
    if folder_id is not None:
        try:
            folder_id = UUID(folder_id)
        except ValueError:
            return error("invalid_folder_id", "目录编号应为 UUID。", 400)
    try:
        listing = directory_listing(request.user, folder_id, request.GET)
    except ResourceUnavailable:
        record(request, Event.ACCESS_DENIED, Result.DENIED)
        return error("folder_not_found", "找不到该文件夹。", 404)

    children = listing["folder_page"]
    files = listing["page_obj"]
    return JsonResponse({
        "folder": folder_info(listing["folder"]),
        "trail": [folder_info(item) for item in listing["trail"]],
        "query": listing["query"],
        "folders": page_info(children, [folder_info(item) for item in children]),
        "files": page_info(files, [
            {"id": item.pk, "name": item.display_name, "folder_id": item.folder_id,
             "size_bytes": item.size_bytes, "content_type": item.detected_type, "created_at": item.created_at}
            for item in files
        ]),
    })


@endpoint()
def points_summary(request):
    return JsonResponse({**points.overview(request.user), "csrf_token": get_token(request)})


def entry_info(entry):
    return {
        "id": entry.pk, "points": entry.points, "balance_after": entry.balance_after,
        "granted_bytes": entry.granted_bytes, "request_id": entry.request_id,
        "checkin_date": entry.checkin_date, "created_at": entry.created_at,
    }


@endpoint()
def points_history(request):
    page = points.history(request.user, request.GET.get("page"))
    return JsonResponse(page_info(page, [entry_info(item) for item in page]))


@endpoint("POST")
def check_in(request):
    entry, created = points.check_in(request)
    return JsonResponse({"created": created, "entry": entry_info(entry)})


@endpoint("POST")
def redeem(request):
    if request.content_type != "application/json":
        return error("invalid_content_type", "请提交 JSON。", 415)
    try:
        payload = json.loads(request.body)
        request_id = UUID(str(payload["request_id"]))
    except (KeyError, TypeError, ValueError):
        return error("invalid_request_id", "请提供有效的兑换请求 UUID。", 400)
    try:
        entry, created = points.redeem(request, request_id)
    except ValidationError as exc:
        return error(exc.code, exc.message, 409)
    return JsonResponse({"created": created, "entry": entry_info(entry)})


app_name = "api"
urlpatterns = [
    path("points/", points_summary, name="points"),
    path("points/history/", points_history, name="points_history"),
    path("points/check-in/", check_in, name="check_in"),
    path("points/redeem/", redeem, name="redeem"),
    path("session/", session, name="session"),
    path("drive/space/", space, name="space"),
    path("drive/folders/", folders, name="folders"),
]
