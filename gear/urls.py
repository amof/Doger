from django.urls import path

from .views import autofill, categories, items, selection

app_name = "gear"

urlpatterns = [
    path("", items.home, name="home"),
    path("gear/", items.inventory, name="inventory"),
    path("gear/selection/", selection.show, name="selection"),
    path("gear/change/", selection.change, name="change"),
    path("gear/<int:pk>/got/", selection.got_it, name="got"),
    path("gear/new/", items.item_create, name="item_create"),
    path("gear/<int:pk>/", items.item_page, name="item"),
    path("gear/<int:pk>/sheet/", items.item_sheet, name="item_sheet"),
    path("gear/<int:pk>/edit/", items.item_edit, name="item_edit"),
    path("gear/<int:pk>/delete/", items.item_delete, name="item_delete"),
    path("gear/<int:pk>/image/", items.item_image, name="item_image"),
    path("gear/<int:pk>/image/thumb/", items.item_image, {"smaller": "thumb"}, name="item_image_thumb"),
    path("gear/<int:pk>/image/card/", items.item_image, {"smaller": "card"}, name="item_image_card"),
    path("gear/autofill/", autofill.autofill, name="autofill"),
    path("gear/autofill/image/<str:token>/", autofill.autofill_image, name="autofill_image"),
    path("categories/", categories.category_list, name="categories"),
    path("categories/order/", categories.category_order, name="category_order"),
    path("categories/<int:pk>/rename/", categories.category_rename, name="category_rename"),
    path("categories/<int:pk>/move/", categories.category_move, name="category_move"),
    path("categories/<int:pk>/delete/", categories.category_delete, name="category_delete"),
]
