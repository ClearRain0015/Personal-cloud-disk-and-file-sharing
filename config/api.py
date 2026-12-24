import json
from functools import wraps
from uuid import UUID

from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.urls import path
from django.views.decorators.cache import never_cache

from core.exceptions import FolderUnavailable, ResourceUnavailable
from audit.models import Event, Result
from audit.services import record
from content_safety import policy, services as safety
from content_safety.models import State
from drive.listing import directory_listing
from drive.models import FileStatus, StoredFile
from drive.services import ensure_space
from points import services as points


def error(code, message, status):
    return JsonResponse({"error": {"code": code, "message": message}}, status=status)


def endpoint(method="GET", *, public=False):
    def decorate(view):
        @never_cache
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if request.method != method:
                response = error("method_not_allowed", f"请使用 {method} 请求。", 405)
                response["Allow"] = method
                return response
            if not public and not request.user.is_authenticated:
                return error("login_required", "请先登录。", 401)
            try:
                return view(request, *args, **kwargs)
            except ResourceUnavailable as exc:
                record(request, Event.ACCESS_DENIED, Result.DENIED, reason=str(exc))
                code = "folder_not_found" if isinstance(exc, FolderUnavailable) else "file_not_found"
                return error(code, str(exc), 404)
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
    listing = directory_listing(request.user, folder_id, request.GET)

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


@endpoint()
def scan_statuses(request):
    ids = request.GET.getlist("file")
    if not 1 <= len(ids) <= 25:
        return error("invalid_count", "每次查询 1 至 25 个文件。", 400)
    try:
        ids = [UUID(value) for value in ids]
    except ValueError:
        return error("invalid_file_id", "文件编号应为 UUID。", 400)
    files = StoredFile.objects.select_related("safety").filter(
        pk__in=ids, owner=request.user, status=FileStatus.READY,
    )
    rules = policy.current()
    return JsonResponse({str(file.pk): safety.scan_status(file, rules) for file in files})


@endpoint()
def file_safety(request, file_id):
    stored = StoredFile.objects.select_related("safety").filter(
        pk=file_id, owner=request.user, status__in=[FileStatus.READY, FileStatus.TRASHED],
    ).first()
    if not stored:
        raise ResourceUnavailable("找不到该文件。")
    rules = policy.current()
    state = safety.state_for(stored, rules)
    scan = getattr(stored, "safety", None)
    return JsonResponse({
        "state": state,
        "checked_at": scan.checked_at if scan else None,
        "findings": scan.findings if scan and scan.policy == rules.version else {},
        "name_findings": rules.inspect(stored.display_name, name=True)[1],
        "requires_confirmation": state in (State.WARN, State.PRIVATE),
        "duplicate": bool(scan and scan.sha256 and StoredFile.objects.filter(
            owner=request.user, status=FileStatus.READY, safety__sha256=scan.sha256,
        ).exclude(pk=stored.pk).exists()),
    })


app_name = "api"
urlpatterns = [
    path("drive/files/statuses/", scan_statuses, name="scan_statuses"),
    path("drive/files/<uuid:file_id>/safety/", file_safety, name="file_safety"),
    path("points/", points_summary, name="points"),
    path("points/history/", points_history, name="points_history"),
    path("points/check-in/", check_in, name="check_in"),
    path("points/redeem/", redeem, name="redeem"),
    path("session/", session, name="session"),
    path("drive/space/", space, name="space"),
    path("drive/folders/", folders, name="folders"),
]
