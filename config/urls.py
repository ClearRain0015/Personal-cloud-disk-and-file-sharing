from django.urls import path

from drive import views
from drive.admin import operations

urlpatterns = [
    path("", views.files, name="files"),
    path("login/", views.SignInView.as_view(), name="login"),
    path("logout/", views.SignOutView.as_view(), name="logout"),
    path("register/", views.register, name="register"),
    path("files/upload/", views.upload, name="upload"),
    path("files/<uuid:file_id>/", views.file_detail, name="file-detail"),
    path("files/<uuid:file_id>/download/", views.file_download, name="file-download"),
    path("files/<uuid:file_id>/image/", views.file_image, name="file-image"),
    path("files/<uuid:file_id>/rename/", views.file_rename, name="file-rename"),
    path("files/<uuid:file_id>/trash/", views.file_trash, name="file-trash"),
    path("files/<uuid:file_id>/restore/", views.file_restore, name="file-restore"),
    path("files/<uuid:file_id>/purge/", views.file_purge, name="file-purge"),
    path("files/<uuid:file_id>/share/", views.share_create, name="share-create"),
    path("shares/", views.shares, name="shares"),
    path("shares/<uuid:share_id>/revoke/", views.share_revoke, name="share-revoke"),
    path("trash/", views.trash, name="trash"),
    path("events/", views.events, name="events"),
    path("s/<slug:token>/", views.share_open, name="share-open"),
    path("s/<slug:token>/download/", views.share_download, name="share-download"),
    path("s/<slug:token>/image/", views.share_image, name="share-image"),
    path("ops/", operations.urls),
]

handler404 = "drive.views.not_found"
