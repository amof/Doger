from django.urls import path

from . import views

app_name = "instance"

urlpatterns = [
    path("", views.setup, name="setup"),
]
