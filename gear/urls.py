from django.urls import path

from . import autofill_views, categories, views

app_name = "gear"

urlpatterns = [
    path("", views.inventory, name="inventory"),
    path("gear/new/", views.item_create, name="item_create"),
    path("gear/<int:pk>/", views.item_edit, name="item_edit"),
    path("gear/<int:pk>/delete/", views.item_delete, name="item_delete"),
    path("gear/<int:pk>/image/", views.item_image, name="item_image"),
    path("gear/<int:pk>/image/thumb/", views.item_image, {"thumb": True}, name="item_image_thumb"),
    path("gear/autofill/", autofill_views.autofill, name="autofill"),
    path("gear/autofill/image/<str:token>/", autofill_views.autofill_image, name="autofill_image"),
    path("categories/", categories.category_list, name="categories"),
    path("categories/<int:pk>/rename/", categories.category_rename, name="category_rename"),
    path("categories/<int:pk>/move/", categories.category_move, name="category_move"),
    path("categories/<int:pk>/delete/", categories.category_delete, name="category_delete"),
]
