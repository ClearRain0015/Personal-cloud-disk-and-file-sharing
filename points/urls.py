from django.urls import path

from . import views


app_name = "points"
urlpatterns = [
    path("", views.index, name="index"),
    path("check-in/", views.check_in, name="check_in"),
    path("redeem/", views.redeem, name="redeem"),
]
