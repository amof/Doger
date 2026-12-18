from django.urls import path

from .views import autofill, categories, items

app_name = "gear"

urlpatterns = [
    path("", items.home, name="home"),
    path("gear/", items.inventory, name="inventory"),
    path("gear/new/", items.item_create, name="item_create"),
    path("gear/<int:pk>/", items.item_edit, name="item_edit"),
    path("gear/<int:pk>/delete/", items.item_delete, name="item_delete"),
    path("gear/<int:pk>/image/", items.item_image, name="item_image"),
    path("gear/<int:pk>/image/thumb/", items.item_image, {"thumb": True}, name="item_image_thumb"),
    path("gear/autofill/", autofill.autofill, name="autofill"),
    path("gear/autofill/image/<str:token>/", autofill.autofill_image, name="autofill_image"),
    path("categories/", categories.category_list, name="categories"),
    path("categories/<int:pk>/rename/", categories.category_rename, name="category_rename"),
    path("categories/<int:pk>/move/", categories.category_move, name="category_move"),
    path("categories/<int:pk>/delete/", categories.category_delete, name="category_delete"),
]
