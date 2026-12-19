"""Adapters for the original develop URLs. State changes use the modular views."""
from django.http import Http404
from django.shortcuts import render
from django.urls import path
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from accounts import views as accounts
from audit.views import PersonalActivityView
from drive import views as drive
from sharing import services, views as sharing


@require_http_methods(["GET", "POST"])
def purge(request, file_id):
    if request.method == "GET":
        return drive.confirm_purge(request, file_id)
    return drive.purge(request, file_id)


@require_safe
def share_entry(request, token):
    # The same-origin script removes the path token before the CSRF-protected POST.
    # Old GET downloads must never bypass confirmation or consume an allowance.
    if not services.TOKEN_PATTERN.fullmatch(token):
        raise Http404
    return render(request, "sharing/enter.html")


urlpatterns = [
    path("", drive.browse, name="files"),
    path("login/", accounts.AccountLoginView.as_view(), name="login"),
    path("logout/", accounts.AccountLogoutView.as_view(), name="logout"),
    path("register/", accounts.RegisterView.as_view(), name="register"),
    path("files/upload/", drive.upload, name="upload"),
    path("files/<uuid:file_id>/", drive.detail, name="file-detail"),
    path("files/<uuid:file_id>/download/", drive.download, name="file-download"),
    path("files/<uuid:file_id>/image/", drive.image, name="file-image"),
    path("files/<uuid:file_id>/rename/", require_POST(drive.rename), name="file-rename"),
    path("files/<uuid:file_id>/trash/", drive.send_to_trash, name="file-trash"),
    path("files/<uuid:file_id>/restore/", drive.restore, name="file-restore"),
    path("files/<uuid:file_id>/purge/", purge, name="file-purge"),
    path("files/<uuid:file_id>/share/", require_POST(sharing.create), {"classic": True}, name="share-create"),
    path("shares/", sharing.history, name="shares"),
    path("shares/<uuid:share_id>/revoke/", sharing.revoke, name="share-revoke"),
    path("trash/", drive.trash, name="trash"),
    path("events/", PersonalActivityView.as_view(), name="events"),
    path("s/<slug:token>/", share_entry, name="share-open"),
    path("s/<slug:token>/image/", share_entry, name="share-image"),
    path("s/<slug:token>/download/", share_entry, name="share-download"),
]
