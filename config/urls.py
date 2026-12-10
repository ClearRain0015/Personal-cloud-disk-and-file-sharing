from django.urls import include, path
from django.views.generic import RedirectView


urlpatterns = [
    path("", RedirectView.as_view(pattern_name="accounts:profile"), name="home"),
    path("account/", include("accounts.urls")),
    path("audit/", include("audit.urls")),
]
