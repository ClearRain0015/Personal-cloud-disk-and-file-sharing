from functools import wraps
from uuid import UUID

from django.http import JsonResponse
from django.urls import path
from django.views.decorators.cache import never_cache

from audit.middleware import ResourceUnavailable
from audit.models import Event, Result
from audit.services import record
from drive.listing import directory_listing
from drive.services import ensure_space


def error(code, message, status):
    return JsonResponse({"error": {"code": code, "message": message}}, status=status)


def read_endpoint(*, public=False):
    def decorate(view):
        @never_cache
        @wraps(view)
        def wrapped(request):
            if request.method != "GET":
                response = error("method_not_allowed", "请使用 GET 请求。", 405)
                response["Allow"] = "GET"
                return response
            if not public and not request.user.is_authenticated:
                return error("login_required", "请先登录。", 401)
            return view(request)
        return wrapped
    return decorate


@read_endpoint(public=True)
def session(request):
    user = request.user
    return JsonResponse({
        "authenticated": user.is_authenticated,
        "user": {"id": user.pk, "username": user.get_username()} if user.is_authenticated else None,
    })


@read_endpoint()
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


@read_endpoint()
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


app_name = "api"
urlpatterns = [
    path("session/", session, name="session"),
    path("drive/space/", space, name="space"),
    path("drive/folders/", folders, name="folders"),
]
