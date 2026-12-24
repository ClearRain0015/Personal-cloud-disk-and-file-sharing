from urllib.parse import urlencode
from uuid import UUID

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from accounts.services import AttemptDecision, consume_attempts
from audit.models import Event, Result
from audit.services import record
from content_safety import policy
from content_safety.services import ConfirmationRequired, require_access, scan_status
from core.exceptions import FolderUnavailable, ResourceUnavailable

from . import previews, services
from .forms import MoveForm, NameForm, UploadForm
from .listing import directory_listing, move_targets
from .models import FileStatus, StoredFile
from .upload_handlers import uploaded_name
from .validators import IMAGE_FORMATS, TYPES


@login_required
@require_GET
def browse(request, folder_id=None):
    context = directory_listing(request.user, folder_id, request.GET)
    rules = policy.current()
    for file in context["page_obj"]:
        file.scan = scan_status(file, rules)
    context.update(
        upload_max_bytes=settings.UPLOAD_MAX_BYTES,
        upload_max_files=settings.DATA_UPLOAD_MAX_NUMBER_FILES,
        upload_extensions=tuple(TYPES),
    )
    return render(request, "drive/browse.html", context)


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
    record(request, Event.FOLDER_CREATE, Result.DENIED, object_type="folder", object_id=folder_id,
           reason=form.errors["name"][0])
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
        record(request, Event.FOLDER_DELETE, Result.DENIED, object_type="folder", object_id=folder_id,
               reason=exc.messages[0])
        messages.error(request, exc.messages[0])
        return redirect("drive:folder", folder_id=folder_id)


@login_required
@require_POST
def upload(request, folder_id=None):
    wants_json = request.headers.get("Accept") == "application/json"
    decision = consume_attempts(("upload_user", str(request.user.pk), 30), window_seconds=600)
    if decision is not AttemptDecision.ALLOW:
        if decision is AttemptDecision.FIRST_DENIAL:
            record(request, Event.FILE_UPLOAD, Result.LIMITED, reason="上传请求过多，请稍后再试。")
        if wants_json:
            return JsonResponse({"error": "上传请求过多，请稍后再试。"}, status=429, headers={"Retry-After": "600"})
        return HttpResponse("上传请求过多，请稍后再试。", status=429, headers={"Retry-After": "600"})
    if folder_id is None:
        folder_id = services.ensure_space(request.user).root_folder_id
    files = request.FILES.getlist("file")
    if getattr(request, "file_too_large", False):
        reason = "文件总大小超过单次上传限制，本次未上传任何文件。"
        record(request, Event.FILE_UPLOAD, Result.DENIED, object_type="folder", object_id=folder_id, reason=reason)
        if wants_json:
            return JsonResponse({"error": reason}, status=413)
        messages.error(request, reason)
        return redirect("drive:folder", folder_id=folder_id)
    results = []
    rules = policy.current() if wants_json else None
    for item in files or [None]:
        form = UploadForm(request.POST, {"file": item})
        if form.is_valid():
            try:
                stored = services.upload_file(request, folder_id, form.cleaned_data["file"],
                                              confirmed=form.cleaned_data["confirm_executable"])
            except ValidationError as exc:
                form.add_error("file", exc)
            else:
                if wants_json:
                    results.append({"name": uploaded_name(item), "ok": True,
                                    "status": scan_status(stored, rules)["label"]})
                elif len(files) == 1:
                    messages.success(request, f"文件已上传。检测状态为{stored.safety.get_state_display()}。")
                    return redirect("drive:folder", folder_id=folder_id)
                continue
        reason = form.errors["file"][0]
        record(request, Event.FILE_UPLOAD, Result.DENIED, object_type="folder", object_id=folder_id, reason=reason)
        results.append({"name": uploaded_name(item) if item else "", "ok": False, "reason": reason})
        if not wants_json and len(files) <= 1:
            return render(request, "drive/form.html", {
                "title": "上传文件", "form": form, "action": "上传", "back": folder_id, "upload": True,
            }, status=400)
    if wants_json:
        return JsonResponse({"results": results, "folder": reverse("drive:folder", args=[folder_id])})
    errors = [f"{item['name']}（{item['reason']}）" for item in results]

    summary = f"已上传 {len(files) - len(errors)}/{len(files)} 个文件。"
    if errors:
        messages.error(request, summary + "未上传：" + "、".join(errors))
    else:
        messages.success(request, summary)
    return redirect("drive:folder", folder_id=folder_id)


@login_required
@require_http_methods(["GET", "POST"])
def download(request, file_id):
    try:
        return services.download_file(request, file_id)
    except ConfirmationRequired as exc:
        response = render(request, "drive/confirm.html", {"file": exc.stored, "confirmation": exc.token})
        response["Cache-Control"] = "private, no-store"
        return response


@login_required
@require_GET
def detail(request, file_id):
    stored = services.owned_file(request.user, file_id)
    scan = scan_status(stored)
    context = {"file": stored, "risk": scan["state"], "scan": scan}
    if scan["available"]:
        if stored.detected_type == "text/plain":
            context.update(previews.read_text(services.open_file(stored), limit=262_144))
        elif stored.detected_type in IMAGE_FORMATS:
            context["image"] = True
    return render(request, "drive/detail.html", context)


@login_required
@require_GET
def image(request, file_id):
    stored = services.owned_file(request.user, file_id)
    if stored.detected_type not in IMAGE_FORMATS:
        raise ResourceUnavailable("不支持图片预览。")
    try:
        require_access(stored)
    except ValidationError as exc:
        raise ResourceUnavailable(exc.messages[0]) from exc
    return previews.image_response(services.open_file(stored), stored.detected_type)


@login_required
@require_GET
def confirm_purge(request, file_id):
    stored = services.owned_file(request.user, file_id, status=FileStatus.TRASHED)
    return render(request, "drive/purge.html", {"file": stored})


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
        record(request, Event.FILE_RESTORE, Result.DENIED, object_type="file", object_id=file_id,
               reason=exc.messages[0])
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
    if request.method == "POST":
        record(request, Event.FILE_RENAME, Result.DENIED, object_type="file", object_id=file_id,
               reason=form.errors["name"][0])
    return render(request, "drive/form.html", {
        "title": "重命名文件", "form": form, "action": "保存名称", "back": stored.folder_id,
    })


@login_required
@require_http_methods(["GET", "POST"])
def move(request, file_id):
    stored = services.owned_file(request.user, file_id)
    form = MoveForm(request.user, request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            moved = services.move_file(request, file_id, form.cleaned_data["folder"].pk)
        except ValidationError as exc:
            form.add_error("folder", exc)
        else:
            messages.success(request, "文件已移动。")
            return redirect("drive:folder", folder_id=moved.folder_id)

    if request.method == "POST":
        record(request, Event.FILE_MOVE, Result.DENIED, object_type="file", object_id=file_id,
               reason=form.errors["folder"][0])
    try:
        folder_id = UUID(request.GET["target"]) if "target" in request.GET else stored.folder_id
    except ValueError as exc:
        raise FolderUnavailable() from exc
    return render(request, "drive/move.html", {
        "file": stored, "form": form,
        **move_targets(request.user, folder_id, request.GET.get("page")),
    })


def _selection(owner, params):
    values = params.getlist("file")
    if not 1 <= len(values) <= 25:
        raise ResourceUnavailable("请选择本页的文件。")
    try:
        ids = [UUID(value) for value in values]
    except ValueError as exc:
        raise ResourceUnavailable("文件编号无效。") from exc
    files = list(StoredFile.objects.filter(owner=owner, status=FileStatus.READY, pk__in=ids).order_by("pk"))
    if len(files) != len(ids):
        raise ResourceUnavailable("所选文件已变化，请刷新后重试。")
    return files


@login_required
@require_POST
def batch(request):
    files = _selection(request.user, request.POST)
    if request.POST.get("action") == "move":
        query = urlencode({"file": [file.pk for file in files]}, doseq=True)
        return redirect(reverse("drive:batch_move") + "?" + query)
    if request.POST.get("action") != "trash":
        return HttpResponse("请选择移动或移入回收站。", status=400)
    with transaction.atomic():
        for file in files:
            services.trash_file(request, file.pk)
    messages.success(request, f"已将 {len(files)} 个文件移入回收站。")
    if all(file.folder_id == files[0].folder_id for file in files):
        return redirect("drive:folder", folder_id=files[0].folder_id)
    return redirect("drive:index")


@login_required
@require_http_methods(["GET", "POST"])
def batch_move(request):
    files = _selection(request.user, request.GET)
    form = MoveForm(request.user, request.POST if request.method == "POST" else None)
    if request.method == "POST":
        if form.is_valid():
            target = form.cleaned_data["folder"]
            try:
                with transaction.atomic():
                    for file in files:
                        services.move_file(request, file.pk, target.pk)
            except ValidationError as exc:
                record(request, Event.FILE_MOVE, Result.DENIED, object_type="file", object_id=file.pk,
                       reason=exc.messages[0])
                form.add_error("folder", f"{file.display_name}：{exc.messages[0]}本次未移动任何文件。")
            else:
                messages.success(request, f"已移动 {len(files)} 个文件。")
                return redirect("drive:folder", folder_id=target.pk)
        else:
            record(request, Event.FILE_MOVE, Result.DENIED, reason="目标文件夹不可用。")
    try:
        target_id = UUID(request.GET["target"]) if "target" in request.GET else files[0].folder_id
    except ValueError as exc:
        raise FolderUnavailable() from exc
    return render(request, "drive/move.html", {
        "file": files[0], "selected": files, "form": form,
        **move_targets(request.user, target_id, request.GET.get("page")),
    })
