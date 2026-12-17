from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("login/", views.sign_in, name="login"),
    path("authentik/", views.oidc_start, name="oidc_start"),
    path("callback/", views.callback, name="callback"),
    path("logout/", views.sign_out, name="logout"),
    path("signed-out/", views.signed_out, name="signed_out"),
    path("me/", views.profile, name="profile"),
    path("me/export/", views.export_data, name="export_data"),
    path("me/import/", views.import_data, name="import_data"),
    path("me/delete/", views.delete_account, name="delete_account"),
    path("me/deleted/", views.account_deleted, name="account_deleted"),
]
