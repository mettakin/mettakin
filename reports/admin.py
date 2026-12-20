from django.contrib import admin, messages
from django.urls import reverse
from django.utils.html import format_html, format_html_join

from mettakin.alerts import send_quietly

from .models import Report

DECIDED = {
    Report.Decision.HIDDEN: "we hid the post. Its writer sees why, and can answer.",
    Report.Decision.KEPT: "we kept the post up. We read it, and it isn't something we hide.",
}
DECISION_EMAIL = """Hello,

thank you for your report, number {number}, about a post on Mettakin. A person read it, \
and {decided}

Mettakin"""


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

    def save_model(self, request, report, form, change):
        if not (report.decision and "decision" in form.changed_data):
            super().save_model(request, report, form, change)
            return
        if report.decision == Report.Decision.HIDDEN and not report.post.hidden_reason:
            self.message_user(
                request,
                "The post isn't hidden yet: give it a reason on its own page.",
                messages.WARNING,
            )
        tell = report.decide()
        if tell:
            body = DECISION_EMAIL.format(number=report.pk, decided=DECIDED[report.decision])
            send_quietly("About your report", body, tell)
