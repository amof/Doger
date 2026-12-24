from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.forms import AdminUserCreationForm, UserChangeForm
from django.utils.translation import gettext_lazy as _

from . import throttle, usernames


class PreferencesForm(forms.ModelForm):
    language = forms.ChoiceField(label=_("Language"), required=False,
                                 choices=[("", _("Same as this browser")), *settings.LANGUAGES])

    class Meta:
        model = get_user_model()
        fields = ["language", "units", "currency"]
        labels = {"units": _("Show weights in"), "currency": _("Currency of your prices")}
        help_texts = {"units": _("Weights are always stored in grams.")}


class ImportForm(forms.Form):
    archive = forms.FileField(label=_("Archive file"),
                              widget=forms.ClearableFileInput(attrs={"accept": ".zip,application/zip"}))


def password_field(label, autocomplete="new-password", **attrs):
    return forms.CharField(label=label, strip=False,
                           widget=forms.PasswordInput(attrs={"autocomplete": autocomplete, **attrs}))


class NewPasswordForm(forms.Form):
    """A password typed twice, for the User that password_user() gives."""

    password1 = password_field(_("Password"))
    password2 = password_field(_("Password again"))

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def password_user(self):
        return self.user

    def clean(self):
        data = super().clean()
        p1, p2, user = data.get("password1"), data.get("password2"), self.password_user()
        if p1 and p2 and p1 != p2:
            self.add_error("password2", _("The two passwords don't match."))
        elif p1 and user:
            try:
                password_validation.validate_password(p1, user)
            except forms.ValidationError as e:
                self.add_error("password1", e)
        return data


class NewUserForm(NewPasswordForm):
    """Becoming a Local User. No email: Doger sends none."""

    username = forms.CharField(label=_("Username"), max_length=150,
                               widget=forms.TextInput(attrs={"autocomplete": "username", "autocapitalize": "none"}))

    def clean_username(self):
        User = get_user_model()
        username = User.normalize_username(self.cleaned_data["username"].strip())
        User.username_validator(username)
        if usernames.taken(username):
            raise forms.ValidationError(_("This username is already taken."))
        return username

    def password_user(self):
        username = self.cleaned_data.get("username")
        return get_user_model()(username=username) if username else None


class PasswordChangeForm(NewPasswordForm):
    current = password_field(_("Current password"), autocomplete="current-password")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password1"].label = _("New password")
        self.fields["password2"].label = _("New password again")

    def clean_current(self):
        """Wrong ones count as at sign-in: a session left open must not help to guess it."""
        current, username = self.cleaned_data["current"], self.user.username
        if throttle.locked(username):
            raise forms.ValidationError(throttle.MESSAGE)
        if not self.user.check_password(current):
            throttle.failed(username)
            raise forms.ValidationError(_("This is not your current password."))
        throttle.succeeded(username)
        return current


class OneUsernameMixin:
    """For Django's admin pages, which would let two usernames differ by capitals beyond ASCII, or on a change."""

    def clean_username(self):
        username = self.cleaned_data["username"]
        # Two Users from before this rule can still be edited, as long as their usernames stay.
        if "username" in self.changed_data and usernames.taken(username, others_than=self.instance):
            raise forms.ValidationError(_("This username is already taken."))
        return username


class AdminUserAddForm(OneUsernameMixin, AdminUserCreationForm):
    pass


class AdminUserEditForm(OneUsernameMixin, UserChangeForm):
    pass
