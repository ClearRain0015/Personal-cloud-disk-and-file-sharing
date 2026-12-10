from django.urls import path

from .views import AuditListView, PersonalActivityView


app_name = "audit"
urlpatterns = [
    path("", AuditListView.as_view(), name="history"),
    path("me/", PersonalActivityView.as_view(), name="mine"),
]
