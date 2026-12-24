import zoneinfo

from django import forms
from django.utils.translation import gettext_lazy as _

from accounts.forms import NewUserForm


def time_zone_choices():
    return [(tz, tz.replace("_", " ")) for tz in sorted(zoneinfo.available_timezones()) if "/" in tz or tz == "UTC"]


class SetupForm(NewUserForm):
    setup_code = forms.CharField(
        label=_("Setup code"), max_length=12,
        widget=forms.TextInput(attrs={"autocomplete": "off", "placeholder": "XXXX-XXXX", "autofocus": True}),
    )
    time_zone = forms.ChoiceField(label=_("Time zone"), choices=time_zone_choices)

    def __init__(self, *args, instance, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance = instance
        self.fields["username"].initial = "admin"

    def clean_setup_code(self):
        code = self.cleaned_data["setup_code"]
        if not self.instance.check_setup_code(code):
            raise forms.ValidationError(_("This setup code is not valid. Check the container logs for the current one."))
        return code
