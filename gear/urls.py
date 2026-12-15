from django.urls import path

from . import views

app_name = "gear"

urlpatterns = [
    path("", views.inventory, name="inventory"),
    path("gear/new/", views.item_create, name="item_create"),
    path("gear/<int:pk>/", views.item_edit, name="item_edit"),
    path("gear/<int:pk>/delete/", views.item_delete, name="item_delete"),
]
