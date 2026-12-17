from django.contrib import admin
from django.urls import include, path

from . import health

urlpatterns = [
    path("healthz", health.healthz, name="healthz"),
    path("setup/", include("instance.urls")),
    path("auth/", include("accounts.urls")),
    path("admin/", admin.site.urls),
    path("", include("packing.urls")),
    path("", include("gear.urls")),
]
