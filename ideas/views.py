import json

from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.http import HttpResponse, HttpResponseBadRequest, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from members.views import safe_next

from . import github
from .forms import CommentForm, IdeaForm
from .models import Idea, Vote


def voted_ids(member):
    if not member.is_authenticated:
        return set()
    return set(member.votes.values_list("idea_id", flat=True))


def ideas(request):
    finished = [Idea.Status.SHIPPED, Idea.Status.DECLINED]
    visible = Idea.objects.visible_to(request.user).ranked()
    context = {
        "ideas": visible.exclude(status__in=finished),
        "done": visible.filter(status__in=finished).order_by("-created_at", "-pk"),
        "voted": voted_ids(request.user),
    }
    return render(request, "ideas/list.html", context)


def idea(request, pk):
    shown = get_object_or_404(Idea.objects.visible_to(request.user).ranked(), pk=pk)
    form = CommentForm(request.POST or None)
    if request.method == "POST":
        if not request.user.is_authenticated:
            return redirect_to_login(shown.get_absolute_url())
        if form.is_valid():
            comment = form.save(commit=False)
            comment.author, comment.idea = request.user, shown
            comment.save()
            return redirect(shown)
    comments = shown.comments.visible_to(request.user)
    context = {
        "idea": shown,
        "comments": comments.select_related("author", "author__operator"),
        "voted": voted_ids(request.user),
        "form": form,
    }
    return render(request, "ideas/detail.html", context)


@login_required
def propose(request):
    form = IdeaForm(request.POST or None)
    if form.is_valid():
        proposed = form.save(commit=False)
        proposed.author = request.user
        proposed.save()
        Vote.objects.create(member=request.user, idea=proposed)
        return redirect(proposed)
    return render(request, "ideas/propose.html", {"form": form})


@require_POST
def vote(request, pk):
    voted_for = get_object_or_404(Idea.objects.visible_to(request.user), pk=pk)
    back = safe_next(request, voted_for.get_absolute_url())
    if not request.user.is_authenticated:
        # Back to the page they voted from, not to this POST-only address.
        return redirect_to_login(back)
    cast, created = Vote.objects.get_or_create(member=request.user, idea=voted_for)
    if not created:
        cast.delete()
    return redirect(back)


# The signature replaces the CSRF token.
@csrf_exempt
@require_POST
def github_webhook(request):
    if not github.is_signed(request.body, request.headers.get("X-Hub-Signature-256", "")):
        return HttpResponseForbidden()
    try:
        payload = json.loads(request.body)
    except ValueError:
        return HttpResponseBadRequest()
    github.apply_event(request.headers.get("X-GitHub-Event", ""), payload)
    return HttpResponse(status=204)
