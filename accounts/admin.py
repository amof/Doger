from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .forms import AdminUserAddForm, AdminUserEditForm
from .models import User
from .throttle import AdminSignInForm

# The admin's own sign-in page counts wrong passwords like Doger's.
admin.site.login_form = AdminSignInForm


@admin.register(User)
class DogerUserAdmin(UserAdmin):
    """For what the Users page does not do. What a User has stays private to them: it is neither shown nor named."""

    form = AdminUserEditForm
    add_form = AdminUserAddForm
    list_display = ("username", "display_name", "email", "is_active", "is_superuser", "last_login")
    readonly_fields = ("oidc_issuer", "oidc_subject")
    fieldsets = UserAdmin.fieldsets + (
        ("authentik identity", {"fields": ("display_name", "oidc_issuer", "oidc_subject")}),
    )

    def get_deleted_objects(self, objs, request):
        _objects, _counts, perms_needed, protected = super().get_deleted_objects(objs, request)
        return [str(user) for user in objs], {}, perms_needed, protected
