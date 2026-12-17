import zoneinfo

from django import forms
from django.contrib.auth import get_user_model, password_validation
from django.utils.translation import gettext_lazy as _


def time_zone_choices():
    return [(tz, tz.replace("_", " ")) for tz in sorted(zoneinfo.available_timezones()) if "/" in tz or tz == "UTC"]


class SetupForm(forms.Form):
    setup_code = forms.CharField(
        label=_("Setup code"), max_length=12,
        widget=forms.TextInput(attrs={"autocomplete": "off", "placeholder": "XXXX-XXXX", "autofocus": True}),
    )
    username = forms.CharField(label=_("Username"), max_length=150, initial="admin",
                               widget=forms.TextInput(attrs={"autocomplete": "username"}))
    password1 = forms.CharField(label=_("Password"), strip=False,
                                widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    password2 = forms.CharField(label=_("Password again"), strip=False,
                                widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    time_zone = forms.ChoiceField(label=_("Time zone"), choices=time_zone_choices)

    def __init__(self, *args, instance, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance = instance

    def clean_setup_code(self):
        code = self.cleaned_data["setup_code"]
        if not self.instance.check_setup_code(code):
            raise forms.ValidationError(_("This setup code is not valid. Check the container logs for the current one."))
        return code

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if get_user_model().objects.filter(username__iexact=username).exists():
            raise forms.ValidationError(_("This username is already taken."))
        return username

    def clean(self):
        data = super().clean()
        p1, p2 = data.get("password1"), data.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", _("The two passwords don't match."))
        elif p1 and data.get("username"):
            try:
                password_validation.validate_password(p1, get_user_model()(username=data["username"]))
            except forms.ValidationError as e:
                self.add_error("password1", e)
        return data
