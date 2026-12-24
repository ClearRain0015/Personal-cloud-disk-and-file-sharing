from django.urls import path

from . import views


app_name = "drive"
urlpatterns = [
    path("", views.browse, name="index"),
    path("batch/", views.batch, name="batch"),
    path("batch/move/", views.batch_move, name="batch_move"),
    path("trash/", views.trash, name="trash"),
    path("folder/<uuid:folder_id>/", views.browse, name="folder"),
    path("folder/<uuid:folder_id>/create/", views.create_folder, name="create_folder"),
    path("folder/<uuid:folder_id>/delete/", views.delete_folder, name="delete_folder"),
    path("folder/<uuid:folder_id>/upload/", views.upload, name="upload"),
    path("file/<uuid:file_id>/", views.detail, name="detail"),
    path("file/<uuid:file_id>/image/", views.image, name="image"),
    path("file/<uuid:file_id>/purge/confirm/", views.confirm_purge, name="confirm_purge"),
    path("file/<uuid:file_id>/download/", views.download, name="download"),
    path("file/<uuid:file_id>/rename/", views.rename, name="rename"),
    path("file/<uuid:file_id>/move/", views.move, name="move"),
    path("file/<uuid:file_id>/delete/", views.delete, name="delete"),
    path("file/<uuid:file_id>/trash/", views.send_to_trash, name="send_to_trash"),
    path("file/<uuid:file_id>/restore/", views.restore, name="restore"),
    path("file/<uuid:file_id>/purge/", views.purge, name="purge"),
]
