from django.urls import path

from .views import compare, lighterpack, lists, overview, share, statistics, treks

app_name = "packing"

urlpatterns = [
    # Pack Lists and Treks, one beside the others
    path("lists/", overview.lists, name="index"),
    path("treks/", overview.treks, name="treks"),
    # Pack Lists and their editor
    path("lists/compare/", compare.compare_lists, name="compare"),
    path("lists/<int:pk>/", lists.pack_list_edit, name="edit"),
    path("lists/<int:pk>/entries/", lists.entry_add, name="entry_add"),
    path("lists/<int:pk>/entries/new/", lists.entry_choose, name="entry_choose"),
    path("lists/<int:pk>/entries/label/", lists.entries_add_label, name="entries_add_label"),
    path("lists/<int:pk>/entries/<int:entry_pk>/", lists.entry_update, name="entry_update"),
    path("lists/<int:pk>/entries/<int:entry_pk>/remove/", lists.entry_remove, name="entry_remove"),
    path("lists/<int:pk>/duplicate/", lists.pack_list_duplicate, name="duplicate"),
    path("lists/<int:pk>/delete/", lists.pack_list_delete, name="delete"),
    path("undo/<str:token>/", lists.undo_deletion, name="undo"),
    # A Pack List's statistics
    path("lists/<int:pk>/stats/", statistics.pack_list_statistics_page, name="statistics"),
    path("lists/<int:pk>/stats/swap/<int:entry_pk>/", statistics.swap, name="statistics_swap"),
    path("lists/<int:pk>/stats/remove/<int:entry_pk>/", statistics.remove, name="statistics_remove"),
    # LighterPack
    path("lists/import/", lighterpack.import_source, name="import"),
    path("lists/import/review/", lighterpack.import_review, name="import_review"),
    path("lists/<int:pk>/export.csv", lighterpack.export_pack_list, name="export"),
    path("treks/<int:pk>/export.csv", lighterpack.export_trek, name="trek_export"),
    # Treks, their checklist and their Entries
    path("lists/<int:pk>/treks/", treks.list_treks, name="list_treks"),
    path("treks/<int:pk>/list/", treks.trek_file, name="trek_file"),
    path("treks/<int:pk>/", treks.trek_detail, name="trek"),
    path("treks/<int:pk>/delete/", treks.trek_delete, name="trek_delete"),
    path("treks/<int:pk>/done/", treks.trek_mark_done, name="trek_done"),
    path("treks/<int:pk>/packed/<int:entry_pk>/", treks.toggle_packed, name="trek_packed"),
    path("treks/<int:pk>/unused/<int:entry_pk>/", treks.toggle_unused, name="trek_unused"),
    path("treks/<int:pk>/entries/", treks.trek_entries, name="trek_entries"),
    path("treks/<int:pk>/entries/add/", lists.entry_add, {"kind": "trek"}, name="trek_entry_add"),
    path("treks/<int:pk>/entries/new/", lists.entry_choose, {"kind": "trek"}, name="trek_entry_choose"),
    path("treks/<int:pk>/entries/add/label/", lists.entries_add_label, {"kind": "trek"}, name="trek_entries_add_label"),
    path("treks/<int:pk>/entries/add/<int:entry_pk>/", lists.entry_update, {"kind": "trek"}, name="trek_entry_update"),
    path("treks/<int:pk>/entries/add/<int:entry_pk>/remove/", lists.entry_remove, {"kind": "trek"},
         name="trek_entry_remove"),
    # Share Links: switching them, and the public pages
    path("lists/<int:pk>/share/", share.toggle_share, name="share"),
    path("treks/<int:pk>/share/", share.toggle_trek_share, name="trek_share"),
    path("s/<str:token>/", share.shared_pack_list, name="shared_pack_list"),
    path("s/<str:token>/image/<int:item_pk>/", share.shared_image, name="shared_image"),
    path("s/<str:token>/image/<int:item_pk>/thumb/", share.shared_image, {"thumb": True}, name="shared_image_thumb"),
    path("s/t/<str:token>/", share.shared_trek, name="shared_trek"),
    path("s/t/<str:token>/image/<int:item_pk>/", share.shared_trek_image, name="shared_trek_image"),
    path("s/t/<str:token>/image/<int:item_pk>/thumb/", share.shared_trek_image, {"thumb": True},
         name="shared_trek_image_thumb"),
]
