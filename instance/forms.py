import zoneinfo

from django import forms
from django.utils.translation import gettext_lazy as _

from accounts.forms import NewUserForm

from .models import InstanceSettings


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


class JoiningForm(forms.ModelForm):
    """Who may join, and how much each User may store."""

    class Meta:
        model = InstanceSettings
        fields = ["registration_open", "storage_limit_mb"]
        labels = {"registration_open": _("Anyone can register"), "storage_limit_mb": _("Photos of each User")}
        help_texts = {
            "registration_open": _("Whoever reaches the sign-in page can create an account, without an Invitation."),
            "storage_limit_mb": _("Over it, new photos are refused and everything else goes on. You have no limit."),
        }
        widgets = {"storage_limit_mb": forms.NumberInput(attrs={"min": 1})}
