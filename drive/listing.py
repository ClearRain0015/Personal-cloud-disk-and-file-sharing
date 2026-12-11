from django.core.paginator import Paginator

from . import services
from .models import FileStatus, Folder, StoredFile


def directory_listing(owner, folder_id, params):
    space = services.ensure_space(owner)
    folder = services.owned_folder(owner, folder_id) if folder_id else space.root_folder
    query = params.get("q", "").strip()[:120]
    files = StoredFile.objects.filter(owner=owner, status=FileStatus.READY)
    folders = Folder.objects.filter(parent=folder, owner=owner).order_by("name", "pk")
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
    page = Paginator(files.order_by("-created_at", "pk"), 25).get_page(params.get("page"))
    folder_page = Paginator(folders, 25).get_page(params.get("directories"))
    return {
        "space": space, "folder": folder, "trail": trail[::-1], "folder_page": folder_page,
        "page_obj": page, "query": query,
    }
