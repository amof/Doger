from django.urls import include, path

from . import exports, imports, share, trek_urls, views

app_name = "packing"

urlpatterns = [
    path("lists/", views.pack_list_index, name="index"),
    path("lists/import/", imports.import_source, name="import"),
    path("lists/import/review/", imports.import_review, name="import_review"),
    path("lists/<int:pk>/", views.pack_list_edit, name="edit"),
    path("lists/<int:pk>/entries/", views.entry_add, name="entry_add"),
    path("lists/<int:pk>/entries/label/", views.entries_add_label, name="entries_add_label"),
    path("lists/<int:pk>/entries/<int:entry_pk>/", views.entry_update, name="entry_update"),
    path("lists/<int:pk>/entries/<int:entry_pk>/remove/", views.entry_remove, name="entry_remove"),
    path("lists/<int:pk>/duplicate/", views.pack_list_duplicate, name="duplicate"),
    path("lists/<int:pk>/export.csv", exports.export_pack_list, name="export"),
    path("lists/<int:pk>/share/", share.toggle_share, name="share"),
    path("lists/<int:pk>/delete/", views.pack_list_delete, name="delete"),
    path("treks/", include(trek_urls)),
    path("undo/<str:token>/", views.undo_deletion, name="undo"),
]
