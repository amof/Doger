from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils.translation import gettext_lazy as _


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
