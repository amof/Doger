from django.contrib import admin
from django.urls import include, path

from packing import share

from . import views

urlpatterns = [
    path("healthz", views.healthz, name="healthz"),
    path("setup/", include("instance.urls")),
    path("auth/", include("accounts.urls")),
    path("admin/", admin.site.urls),
    path("", include("packing.urls")),
    path("s/t/<str:token>/", share.shared_trek, name="shared_trek"),
    path("s/t/<str:token>/image/<int:item_pk>/", share.shared_trek_image, name="shared_trek_image"),
    path("s/t/<str:token>/image/<int:item_pk>/thumb/", share.shared_trek_image, {"thumb": True},
         name="shared_trek_image_thumb"),
    path("s/<str:token>/", share.shared_pack_list, name="shared_pack_list"),
    path("s/<str:token>/image/<int:item_pk>/", share.shared_image, name="shared_image"),
    path("s/<str:token>/image/<int:item_pk>/thumb/", share.shared_image, {"thumb": True}, name="shared_image_thumb"),
    path("", include("gear.urls")),
]
