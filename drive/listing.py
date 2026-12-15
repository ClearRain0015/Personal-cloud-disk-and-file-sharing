from django.core.paginator import Paginator

from . import services
from .models import FileStatus, Folder, StoredFile


SORTS = {
    "default": ("默认排序", "-created_at", "name"),
    "recent": ("最新上传", "-created_at", "-created_at"),
    "oldest": ("最早上传", "created_at", "created_at"),
    "name": ("名称升序", "display_name", "name"),
    "reverse": ("名称降序", "-display_name", "-name"),
    "largest": ("最大优先", "-size_bytes", "name"),
    "smallest": ("最小优先", "size_bytes", "name"),
}


def directory_listing(owner, folder_id, params):
    space = services.ensure_space(owner)
    folder = services.owned_folder(owner, folder_id) if folder_id else space.root_folder
    query = params.get("q", "").strip()[:120]
    sort = params.get("sort")
    if sort not in SORTS:
        sort = "default"
    label, file_order, folder_order = SORTS[sort]
    files = StoredFile.objects.filter(owner=owner, status=FileStatus.READY)
    folders = Folder.objects.filter(parent=folder, owner=owner).order_by(folder_order, "pk")
    if query:
        files = files.filter(display_name__icontains=query).select_related("folder")
        folders = folders.none()
    else:
        files = files.filter(folder=folder)

    trail = []
    parent = folder
    while parent:
        trail.append(parent)
        parent = parent.parent
    page = Paginator(files.order_by(file_order, "pk"), 25).get_page(params.get("page"))
    folder_page = Paginator(folders, 25).get_page(params.get("directories"))
    return {
        "space": space, "folder": folder, "trail": trail[::-1], "folder_page": folder_page,
        "sort": sort, "sort_label": label, "sorts": SORTS,
        "page_obj": page, "query": query,
    }
