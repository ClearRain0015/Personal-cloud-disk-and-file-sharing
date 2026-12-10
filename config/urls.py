from django.urls import include, path
from django.views.generic import RedirectView

from .operations import operations


urlpatterns = [
    path("", RedirectView.as_view(pattern_name="drive:index"), name="home"),
    path("account/", include("accounts.urls")),
    path("audit/", include("audit.urls")),
    path("drive/", include("drive.urls")),
    path("share/", include("sharing.urls")),
    path("ops/", operations.urls),
]
