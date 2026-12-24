from django.core.paginator import Paginator

from core.exceptions import FolderUnavailable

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


def folder_trail(folder, root):
    """Read only this owner's ancestors, in bounded batches below MySQL's recursion limit."""
    if folder.owner_id != root.owner_id:
        raise FolderUnavailable()
    trail = [folder]
    seen = {folder.pk}
    parent_id = folder.parent_id
    while parent_id and parent_id != root.pk:
        # The deployed MySQL backend stores UUIDs as char(32). Values are bound separately.
        ancestors = Folder.objects.raw(
            """
            WITH RECURSIVE ancestors AS (
                SELECT id, owner_id, name, parent_id, 1 AS depth
                FROM drive_folder WHERE id = %s AND owner_id = %s
                UNION ALL
                SELECT f.id, f.owner_id, f.name, f.parent_id, a.depth + 1
                FROM drive_folder f JOIN ancestors a ON f.id = a.parent_id
                WHERE f.owner_id = %s AND a.depth < 128
            )
            SELECT id, owner_id, name, parent_id FROM ancestors ORDER BY depth
            """,
            [parent_id.hex, root.owner_id, root.owner_id],
        )
        if not ancestors:
            raise FolderUnavailable()
        for ancestor in ancestors:
            if ancestor.pk in seen:
                raise FolderUnavailable()
            seen.add(ancestor.pk)
            trail.append(ancestor)
            parent_id = ancestor.parent_id
    if parent_id == root.pk:
        trail.append(root)
    if trail[-1].pk != root.pk:
        raise FolderUnavailable()
    return trail[::-1]


def move_targets(owner, folder_id, page):
    root = services.ensure_space(owner).root_folder
    folder = services.owned_folder(owner, folder_id)
    children = Folder.objects.filter(owner=owner, parent=folder).order_by("name", "pk")
    return {
        "folder": folder, "trail": folder_trail(folder, root),
        "page_obj": Paginator(children, 25).get_page(page),
    }


def directory_listing(owner, folder_id, params):
    space = services.ensure_space(owner)
    folder = services.owned_folder(owner, folder_id) if folder_id else space.root_folder
    query = params.get("q", "").strip()[:120]
    sort = params.get("sort")
    if sort not in SORTS:
        sort = "default"
    label, file_order, folder_order = SORTS[sort]
    files = StoredFile.objects.filter(owner=owner, status=FileStatus.READY).select_related("safety")
    folders = Folder.objects.filter(parent=folder, owner=owner).order_by(folder_order, "pk")
    if query:
        files = files.filter(display_name__icontains=query).select_related("folder")
        folders = folders.none()
    else:
        files = files.filter(folder=folder)

    page = Paginator(files.order_by(file_order, "pk"), 25).get_page(params.get("page"))
    folder_page = Paginator(folders, 25).get_page(params.get("directories"))
    return {
        "space": space, "folder": folder, "trail": folder_trail(folder, space.root_folder), "folder_page": folder_page,
        "sort": sort, "sort_label": label, "sorts": SORTS,
        "page_obj": page, "query": query,
    }
