from django.urls import path

from . import views

app_name = "gear"

urlpatterns = [
    path("", views.inventory, name="inventory"),
]
