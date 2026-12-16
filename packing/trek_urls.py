from django.urls import path

from . import exports, share, treks, views

urlpatterns = [
    path("", treks.trek_index, name="treks"),
    path("<int:pk>/", treks.trek_detail, name="trek"),
    path("<int:pk>/delete/", treks.trek_delete, name="trek_delete"),
    path("<int:pk>/done/", treks.trek_mark_done, name="trek_done"),
    path("<int:pk>/export.csv", exports.export_trek, name="trek_export"),
    path("<int:pk>/share/", share.toggle_trek_share, name="trek_share"),
    path("<int:pk>/packed/<int:entry_pk>/", treks.toggle_packed, name="trek_packed"),
    path("<int:pk>/entries/", treks.trek_entries, name="trek_entries"),
    path("<int:pk>/entries/add/", views.entry_add, {"kind": "trek"}, name="trek_entry_add"),
    path("<int:pk>/entries/add/label/", views.entries_add_label, {"kind": "trek"}, name="trek_entries_add_label"),
    path("<int:pk>/entries/add/<int:entry_pk>/", views.entry_update, {"kind": "trek"}, name="trek_entry_update"),
    path("<int:pk>/entries/add/<int:entry_pk>/remove/", views.entry_remove, {"kind": "trek"}, name="trek_entry_remove"),
]
