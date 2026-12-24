from django.urls import path

from .views import joining, profile, sign_in, users

app_name = "accounts"

urlpatterns = [
    path("login/", sign_in.sign_in, name="login"),
    path("authentik/", sign_in.oidc_start, name="oidc_start"),
    path("callback/", sign_in.callback, name="callback"),
    path("logout/", sign_in.sign_out, name="logout"),
    path("signed-out/", sign_in.signed_out, name="signed_out"),
    path("register/", joining.register, name="register"),
    path("invitation/<str:token>/", joining.invitation, name="invitation"),
    path("reset/<str:token>/", joining.reset_password, name="reset_password"),
    path("me/", profile.profile, name="profile"),
    path("me/password/", profile.change_password, name="change_password"),
    path("me/authentik/", sign_in.link_authentik, name="link_authentik"),
    path("me/authentik/disconnect/", sign_in.unlink_authentik, name="unlink_authentik"),
    path("me/export/", profile.export_data, name="export_data"),
    path("me/import/", profile.import_data, name="import_data"),
    path("me/delete/", profile.delete_account, name="delete_account"),
    path("me/deleted/", profile.account_deleted, name="account_deleted"),
    path("users/", users.users, name="users"),
    path("users/joining/", users.save_joining, name="save_joining"),
    path("users/invite/", users.invite, name="invite"),
    path("users/invitations/<int:pk>/revoke/", users.revoke_invitation, name="revoke_invitation"),
    path("users/<int:pk>/reset/", users.make_reset_link, name="make_reset_link"),
    path("users/<int:pk>/active/", users.set_active, name="set_active"),
    path("users/<int:pk>/delete/", users.delete_user, name="delete_user"),
]
