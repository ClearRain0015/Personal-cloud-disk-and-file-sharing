from django.urls import include, path
from django.views.generic import RedirectView

from .operations import operations


urlpatterns = [
    path("", RedirectView.as_view(pattern_name="drive:index"), name="home"),
    path("api/v1/", include("config.api")),
    path("points/", include("points.urls")),
    path("game/", include("game.urls")),
    path("account/", include("accounts.urls")),
    path("audit/", include("audit.urls")),
    path("drive/", include("drive.urls")),
    path("share/", include("sharing.urls")),
    path("ops/", operations.urls),
    path("", include("config.legacy")),
]
