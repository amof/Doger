from django.contrib import admin
from django.urls import include, path

from . import views

urlpatterns = [
    path("healthz", views.healthz, name="healthz"),
    path("setup/", include("instance.urls")),
    path("auth/", include("accounts.urls")),
    path("admin/", admin.site.urls),
    path("lists/", include("packing.urls")),
    path("", include("gear.urls")),
]
