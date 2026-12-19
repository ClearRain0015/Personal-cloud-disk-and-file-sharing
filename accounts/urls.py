from django.urls import path

from .views import AccountLoginView, AccountLogoutView, AccountPasswordView, ProfileView, RegisterView


app_name = "accounts"
urlpatterns = [
    path("register/", RegisterView.as_view(), name="register"),
    path("login/", AccountLoginView.as_view(), name="login"),
    path("logout/", AccountLogoutView.as_view(), name="logout"),
    path("password/", AccountPasswordView.as_view(), name="password"),
    path("profile/", ProfileView.as_view(), name="profile"),
]
