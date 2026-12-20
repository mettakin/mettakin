from django import forms
from django.contrib import admin
from django.db import transaction
from django.urls import reverse
from django.utils.html import format_html, format_html_join

from mettakin.alerts import send_quietly

from .models import Report

DECIDED = {
    Report.Decision.HIDDEN: "we hid the post. Its writer sees why, and can answer.",
    Report.Decision.KEPT: "we kept the post up. We read it against our list of what we hide, "
    "and it isn't on it.",
}
DECISION_EMAIL = """Hello,

thank you for your report, number {number}, about a post on Mettakin. A person read it, \
and {decided}

If we got it wrong, or there's more we should know, reply to this email and we'll look again. \
You can also take it to a court.

Mettakin"""


class DecisionForm(forms.ModelForm):
    def clean_decision(self):
        decision = self.cleaned_data["decision"]
        if decision == Report.Decision.HIDDEN and not self.instance.post.hidden_reason:
            # Otherwise the sender would be told it's hidden while it's still up.
            raise forms.ValidationError(
                "The post isn't hidden yet. Hide it on its own page with a reason, then come back."
            )
        return decision


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ["__str__", "reason", "created_at", "decision"]
    list_filter = ["decision", "reason"]
    fields = ["the_post", "reason", "words", "name", "email", "created_at", "earlier_reports"]
    fields += ["decision", "decided_at"]
    readonly_fields = [f for f in fields if f != "decision"]

    def has_add_permission(self, request):
        return False

    @admin.display(description="post")
    def the_post(self, report):
        if report.experience:
            page, change = report.experience, "admin:experiences_experience_change"
            hide = "hide it in the admin"
        else:
            # A comment is hidden from its idea's page in the admin.
            page, change = report.idea or report.comment.idea, "admin:ideas_idea_change"
            hide = "hide the comment in the admin" if report.comment else "hide it in the admin"
        link = format_html(
            '<a href="{}">{}</a> (<a href="{}">{}</a>)',
            page.get_absolute_url(),
            page,
            reverse(change, args=[page.pk]),
            hide,
        )
        if report.comment:
            return format_html("The comment “{}” on {}", report.comment.body[:200], link)
        return link

    @admin.display(description="earlier reports about it")
    def earlier_reports(self, report):
        rows = report.earlier().values_list("created_at", "reason", "decision")
        lines = format_html_join(
            "",
            "<li>{}: {}, {}</li>",
            (
                (f"{at:%Y-%m-%d}", Report.Reason(reason).label, decision or "open")
                for at, reason, decision in rows
            ),
        )
        return format_html("<ul>{}</ul>", lines) if rows else "none"

    form = DecisionForm

    def get_readonly_fields(self, request, report=None):
        # A decision is final: the sender has been told, and what they wrote is gone.
        if report and report.decided_at:
            return [*self.readonly_fields, "decision"]
        return self.readonly_fields

    def save_model(self, request, report, form, change):
        if not report.decision:
            super().save_model(request, report, form, change)
            return
        tell = report.decide()
        if tell:
            body = DECISION_EMAIL.format(number=report.pk, decided=DECIDED[report.decision])
            # Only once the erasing is saved, so the email never says something that didn't stick.
            transaction.on_commit(lambda: send_quietly("About your report", body, tell))
