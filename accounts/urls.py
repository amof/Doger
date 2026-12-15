from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("login/", views.sign_in, name="login"),
    path("authentik/", views.oidc_start, name="oidc_start"),
    path("callback/", views.callback, name="callback"),
    path("logout/", views.sign_out, name="logout"),
    path("signed-out/", views.signed_out, name="signed_out"),
    path("me/units/", views.set_units, name="set_units"),
    path("me/", views.preferences, name="preferences"),
]
