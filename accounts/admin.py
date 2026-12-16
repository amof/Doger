from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User
from .throttle import AdminSignInForm

# The admin's own sign-in page counts wrong passwords like Doger's.
admin.site.login_form = AdminSignInForm


@admin.register(User)
class DogerUserAdmin(UserAdmin):
    list_display = ("username", "display_name", "email", "is_active", "is_superuser", "last_login")
    readonly_fields = ("oidc_issuer", "oidc_subject")
    fieldsets = UserAdmin.fieldsets + (
        ("authentik identity", {"fields": ("display_name", "oidc_issuer", "oidc_subject")}),
    )
