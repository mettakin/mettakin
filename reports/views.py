from datetime import timedelta

from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from experiences.models import Experience
from ideas.models import Comment, Idea
from mettakin.alerts import notify, send_quietly

from .forms import ReportForm
from .models import Report

# The steward hears about new reports at most this often, so a flood doesn't flood the mailbox.
QUIET = timedelta(minutes=10)
ONE_A_DAY = timedelta(days=1)
CONFIRMATION = """Hello,

we got your report, number {number}, about a post on Mettakin. A person reads every report, \
usually within two days, and we'll write to you again when we've decided.

Mettakin"""


def visible_post(kind, pk, member):
    """The post, if this member can read it. Otherwise the same 404 as a post that doesn't exist."""
    if kind == "story":
        return "experience", get_object_or_404(Experience.objects.visible_to(member), pk=pk)
    if kind == "idea":
        return "idea", get_object_or_404(Idea.objects.visible_to(member), pk=pk)
    if kind == "comment":
        readable = Comment.objects.visible_to(member).filter(
            idea__in=Idea.objects.visible_to(member)
        )
        return "comment", get_object_or_404(readable, pk=pk)
    raise Http404


def report(request, kind, pk):
    field, post = visible_post(kind, pk, request.user)
    form = ReportForm(request.POST or None)
    if form.is_valid():
        sent = form.save(commit=False)
        setattr(sent, field, post)
        # Counted in the database, so the limits hold across server processes and restarts.
        now = timezone.now()
        steward_told = Report.objects.filter(created_at__gte=now - QUIET).exists()
        # Anyone can type any address, so one confirmation a day per address: nobody can use us
        # to fill a stranger's mailbox.
        confirmed = Report.objects.filter(created_at__gte=now - ONE_A_DAY)
        confirmed = sent.email and confirmed.filter(email__iexact=sent.email).exists()
        sent.save()
        if not steward_told:
            link = request.build_absolute_uri(reverse("admin:reports_report_changelist"))
            notify(
                "New report on Mettakin", f"Report {sent.pk} is waiting, maybe others too: {link}"
            )
        if sent.email and not confirmed:
            send_quietly("We got your report", CONFIRMATION.format(number=sent.pk), sent.email)
        return redirect("report_sent")
    back = post.idea if kind == "comment" else post
    return render(
        request, "reports/report.html", {"form": form, "kind": kind, "post": post, "back": back}
    )


def sent(request):
    return render(request, "reports/sent.html")
