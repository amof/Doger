from django.contrib import admin

from .models import InstanceSettings


@admin.register(InstanceSettings)
class InstanceSettingsAdmin(admin.ModelAdmin):
    fields = ("time_zone", "setup_completed_at")
    readonly_fields = ("setup_completed_at",)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
