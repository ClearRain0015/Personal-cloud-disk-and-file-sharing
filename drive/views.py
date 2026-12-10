from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from . import services
from .forms import MoveForm, NameForm, UploadForm
from .models import FileStatus, Folder, StoredFile


@login_required
@require_GET
def browse(request, folder_id=None):
    space = services.ensure_space(request.user)
    folder = services.owned_folder(request.user, folder_id) if folder_id else space.root_folder
    query = request.GET.get("q", "").strip()[:120]
    files = StoredFile.objects.filter(owner=request.user, status=FileStatus.READY)
    folders = Folder.objects.filter(parent=folder, owner=request.user).order_by("name")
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
    page = Paginator(files.order_by("-created_at", "pk"), 25).get_page(request.GET.get("page"))
    folder_page = Paginator(folders, 25).get_page(request.GET.get("directories"))
    return render(request, "drive/browse.html", {
        "space": space, "folder": folder, "trail": reversed(trail), "folder_page": folder_page,
        "page_obj": page, "query": query,
    })


@login_required
@require_POST
def create_folder(request, folder_id):
    form = NameForm(request.POST)
    if form.is_valid():
        try:
            services.create_folder(request, folder_id, form.cleaned_data["name"])
            messages.success(request, "文件夹已创建。")
            return redirect("drive:folder", folder_id=folder_id)
        except ValidationError as exc:
            form.add_error("name", exc)
    return render(request, "drive/form.html", {
        "title": "新建文件夹", "form": form, "action": "创建", "back": folder_id,
    }, status=400)


@login_required
@require_POST
def delete_folder(request, folder_id):
    try:
        parent_id = services.delete_folder(request, folder_id)
        messages.success(request, "文件夹已删除。")
        return redirect("drive:folder", folder_id=parent_id)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
        return redirect("drive:folder", folder_id=folder_id)


@login_required
@require_POST
def upload(request, folder_id):
    form = UploadForm(request.POST, request.FILES)
    if getattr(request, "file_too_large", False):
        messages.error(request, "文件超过单次上传大小限制。")
        return redirect("drive:folder", folder_id=folder_id)
    if form.is_valid():
        try:
            services.upload_file(request, folder_id, form.cleaned_data["file"])
            messages.success(request, "文件已上传。")
            return redirect("drive:folder", folder_id=folder_id)
        except ValidationError as exc:
            form.add_error("file", exc)
    return render(request, "drive/form.html", {
        "title": "上传文件", "form": form, "action": "上传", "back": folder_id, "upload": True,
    }, status=400)


@login_required
@require_GET
def download(request, file_id):
    return services.download_file(request, file_id)


@login_required
@require_GET
def trash(request):
    files = StoredFile.objects.filter(owner=request.user, status=FileStatus.TRASHED)
    paginator = Paginator(files.select_related("trashed_from").order_by("-trashed_at", "pk"), 25)
    return render(request, "drive/trash.html", {"page_obj": paginator.get_page(request.GET.get("page"))})


@login_required
@require_POST
def send_to_trash(request, file_id):
    folder_id = services.trash_file(request, file_id)
    messages.success(request, "文件已移入回收站。")
    return redirect("drive:folder", folder_id=folder_id)


@login_required
@require_POST
def restore(request, file_id):
    try:
        folder_id = services.restore_file(request, file_id)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
        return redirect("drive:trash")
    messages.success(request, "文件已恢复。")
    return redirect("drive:folder", folder_id=folder_id)


@login_required
@require_POST
def purge(request, file_id):
    services.delete_file(request, file_id, from_trash=True)
    messages.success(request, "文件已从回收站移除。")
    return redirect("drive:trash")


@login_required
@require_POST
def delete(request, file_id):
    folder_id = services.delete_file(request, file_id)
    messages.success(request, "文件已删除。")
    return redirect("drive:folder", folder_id=folder_id)


@login_required
@require_http_methods(["GET", "POST"])
def rename(request, file_id):
    stored = services.owned_file(request.user, file_id)
    form = NameForm(
        request.POST if request.method == "POST" else None,
        initial={"name": stored.display_name},
    )
    if request.method == "POST" and form.is_valid():
        try:
            stored = services.rename_file(request, file_id, form.cleaned_data["name"])
            messages.success(request, "文件名已更新。")
            return redirect("drive:folder", folder_id=stored.folder_id)
        except ValidationError as exc:
            form.add_error("name", exc)
    return render(request, "drive/form.html", {
        "title": "重命名文件", "form": form, "action": "保存名称", "back": stored.folder_id,
    })


@login_required
@require_http_methods(["GET", "POST"])
def move(request, file_id):
    stored = services.owned_file(request.user, file_id)
    form = MoveForm(
        request.user, request.POST if request.method == "POST" else None,
        initial={"folder": stored.folder_id},
    )
    if request.method == "POST" and form.is_valid():
        try:
            stored = services.move_file(request, file_id, form.cleaned_data["folder"].pk)
            messages.success(request, "文件已移动。")
            return redirect("drive:folder", folder_id=stored.folder_id)
        except ValidationError as exc:
            form.add_error("folder", exc)
    return render(request, "drive/form.html", {
        "title": "移动文件", "form": form, "action": "移动", "back": stored.folder_id,
    })
