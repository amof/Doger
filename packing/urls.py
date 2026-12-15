from django.urls import path

from . import share, views

app_name = "packing"

urlpatterns = [
    path("", views.pack_list_index, name="index"),
    path("<int:pk>/", views.pack_list_edit, name="edit"),
    path("<int:pk>/entries/", views.entry_add, name="entry_add"),
    path("<int:pk>/entries/label/", views.entries_add_label, name="entries_add_label"),
    path("<int:pk>/entries/<int:entry_pk>/", views.entry_update, name="entry_update"),
    path("<int:pk>/entries/<int:entry_pk>/remove/", views.entry_remove, name="entry_remove"),
    path("<int:pk>/duplicate/", views.pack_list_duplicate, name="duplicate"),
    path("<int:pk>/share/", share.toggle_share, name="share"),
    path("<int:pk>/delete/", views.pack_list_delete, name="delete"),
]
