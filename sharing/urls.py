from django.urls import path

from . import views


app_name = "sharing"
urlpatterns = [
    path("", views.history, name="history"),
    path("create/<uuid:file_id>/", views.create, name="create"),
    path("activity/", views.activity, name="activity"),
    path("history/<uuid:share_id>/", views.access_log, name="access_log"),
    path("revoke/<uuid:share_id>/", views.revoke, name="revoke"),
    path("open/", views.enter, name="enter"),
    path("access/<uuid:share_id>/", views.detail, name="detail"),
    path("access/<uuid:share_id>/unlock/", views.unlock, name="unlock"),
    path("access/<uuid:share_id>/preview/", views.preview, name="preview"),
    path("access/<uuid:share_id>/receive/", views.receive, name="receive"),
    path("access/<uuid:share_id>/download/", views.download, name="download"),
]
