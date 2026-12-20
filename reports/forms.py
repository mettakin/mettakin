from django import forms

from mettakin.forms import PlainLabels

from .models import Report


class ReportForm(PlainLabels, forms.ModelForm):
    class Meta:
        model = Report
        fields = ["reason", "words", "name", "email"]
        labels = {
            "reason": "What's wrong with it?",
            "words": "What in it do you mean? (if you like)",
            "name": "Your name (if you like)",
            "email": "Your email, only if you want to hear what we decide",
        }
        widgets = {
            "reason": forms.RadioSelect,
            "words": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Without this, Django adds an empty "---------" choice to the radio buttons.
        self.fields["reason"].choices = Report.Reason.choices
