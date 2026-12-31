from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import AnonymousUser
from django.contrib.auth.views import PasswordChangeView as AuthPasswordChangeView
from django.contrib.messages.views import SuccessMessageMixin
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from experiences.models import Experience

from .forms import ChangePasswordForm, JoinForm


class PasswordChange(SuccessMessageMixin, AuthPasswordChangeView):
    template_name = "members/password_change.html"
    form_class = ChangePasswordForm
    success_url = reverse_lazy("me")
    success_message = "Your password is changed. Other devices are signed out."


def safe_next(request, fallback="home"):
    next_url = request.POST.get("next") or request.GET.get("next")
    if next_url and url_has_allowed_host_and_scheme(next_url, {request.get_host()}):
        return next_url
    return fallback


def join(request):
    form = JoinForm(request.POST or None)
    if form.is_valid():
        login(request, form.save())
        return redirect(safe_next(request))
    return render(request, "members/join.html", {"form": form})


@login_required
def consent(request):
    if request.method == "POST":
        request.user.give_consent()
        return redirect(safe_next(request))
    return render(request, "members/consent.html", {"next": safe_next(request, "")})


@login_required
def me(request):
    member = request.user
    if member.has_consent:
        experiences = Experience.objects.listed(member).filter(author=member)
    else:
        experiences = member.experiences.order_by("-created_at", "-pk")
    hidden, new = member.open_messages()
    context = {
        "experiences": experiences,
        "hidden_posts": hidden,
        "new_message": new,
        "first_story": member.open_thank_you(),
    }
    return render(request, "members/me.html", context)


@login_required
def export(request):
    member = request.user
    # A download may be forwarded, so references can only identify public stories.
    public_stories = {
        story.pk: {
            "title": story.title,
            "url": request.build_absolute_uri(story.get_absolute_url()),
        }
        for story in Experience.objects.visible_to(AnonymousUser())
        .filter(Q(responses__author=member) | Q(resonances__member=member))
        .distinct()
    }
    data = {
        "name": member.username,
        "joined": member.date_joined,
        "consent_given_at": member.consent_given_at,
        "experiences": [
            {
                "title": e.title,
                "body": e.body,
                "practice": str(e.practice or ""),
                "phenomena": [str(p) for p in e.phenomena.all()],
                "visibility": e.visibility,
                "created_at": e.created_at,
                "hidden_at": e.hidden_at,
                "hidden_reason": e.hidden_reason,
                "in_response_to": public_stories.get(e.in_response_to_id),
            }
            for e in member.experiences.prefetch_related("phenomena").select_related("practice")
        ],
        "ideas": list(
            member.ideas.values(
                "id", "title", "body", "status", "created_at", "hidden_at", "hidden_reason"
            )
        ),
        # The idea's number and not its title: someone else wrote it, and it may be hidden now.
        "comments": list(
            member.idea_comments.values("idea", "body", "created_at", "hidden_at", "hidden_reason")
        ),
        "resonances": [
            {
                "created_at": resonance.created_at,
                "experience": public_stories.get(resonance.experience_id),
            }
            for resonance in member.resonances.all()
        ],
        "votes": list(member.votes.values("idea", "created_at")),
    }
    response = JsonResponse(data, json_dumps_params={"indent": 2})
    response["Content-Disposition"] = 'attachment; filename="mettakin.json"'
    return response


@login_required
@require_POST
def withdraw_consent(request):
    request.user.withdraw_consent()
    return redirect("me")


@login_required
@require_POST
def delete(request):
    member = request.user
    logout(request)
    member.delete()
    return redirect("home")
