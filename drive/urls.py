from django.urls import path

from . import views


app_name = "drive"
urlpatterns = [
    path("", views.browse, name="index"),
    path("folder/<uuid:folder_id>/", views.browse, name="folder"),
    path("folder/<uuid:folder_id>/create/", views.create_folder, name="create_folder"),
    path("folder/<uuid:folder_id>/delete/", views.delete_folder, name="delete_folder"),
    path("folder/<uuid:folder_id>/upload/", views.upload, name="upload"),
    path("file/<uuid:file_id>/download/", views.download, name="download"),
    path("file/<uuid:file_id>/rename/", views.rename, name="rename"),
    path("file/<uuid:file_id>/move/", views.move, name="move"),
    path("file/<uuid:file_id>/delete/", views.delete, name="delete"),
]
