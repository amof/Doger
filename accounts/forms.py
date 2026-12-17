from django import forms
from django.contrib.auth import get_user_model


class PreferencesForm(forms.ModelForm):
    class Meta:
        model = get_user_model()
        fields = ["units", "currency"]
        labels = {"units": "Show weights in", "currency": "Currency of your prices"}


class ImportForm(forms.Form):
    archive = forms.FileField(label="Archive file", widget=forms.ClearableFileInput(attrs={"accept": ".zip,application/zip"}))
