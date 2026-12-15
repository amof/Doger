from django.contrib import admin
from django.urls import include, path

from packing import share

from . import views

urlpatterns = [
    path("healthz", views.healthz, name="healthz"),
    path("setup/", include("instance.urls")),
    path("auth/", include("accounts.urls")),
    path("admin/", admin.site.urls),
    path("lists/", include("packing.urls")),
    path("s/<str:token>/", share.shared_pack_list, name="shared_pack_list"),
    path("s/<str:token>/image/<int:item_pk>/", share.shared_image, name="shared_image"),
    path("", include("gear.urls")),
]
