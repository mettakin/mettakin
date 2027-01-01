import logging

from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import AnonymousUser
from django.core.paginator import Paginator
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import urlencode
from django.utils.text import capfirst
from django.views.decorators.http import require_POST

from ideas.models import Idea
from mettakin.alerts import notify

from .forms import ExperienceForm
from .models import Experience, Phenomenon, Practice, Resonance
from .share_image import draw

deletions = logging.getLogger("mettakin.deletions")

DRAFT = "draft"
DRAFT_SECONDS = 60 * 60
DRAFT_FIELDS = ["title", "body", "visibility", "practice_name", "phenomena_names"]
PENDING_RESONANCE = "pending_resonance"
RESONANCE_TTL_SECONDS = 60 * 60


def after(view_name, next_path):
    return redirect(f"{reverse(view_name)}?{urlencode({'next': next_path})}")


def browse(member):
    """What the side panels of a list page show: tags to browse and the ideas people want most."""
    visible = Experience.objects.visible_to(member)
    open_ideas = Idea.objects.visible_to(member).filter(status=Idea.Status.OPEN)
    return {
        "practices": Practice.seen_in(visible)[:12],
        "phenomena": Phenomenon.seen_in(visible)[:12],
        "top_ideas": open_ideas.ranked()[:3],
    }


def home(request):
    top = request.GET.get("sort") == "top"
    order = ["-resonance_count", "-created_at", "-id"] if top else ["-created_at", "-id"]

    experiences = Experience.objects.listed(request.user).order_by(*order)

    paginator = Paginator(experiences, 50)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "experiences/list.html",
        {
            "experiences": page_obj,
            "page_obj": page_obj,
            "top": top,
        }
        | browse(request.user),
    )


def restore_pending_resonance(request, shown):
    pending = request.session.get(PENDING_RESONANCE)
    if pending and pending["experience"] == shown.pk:
        request.session.pop(PENDING_RESONANCE)
        if timezone.now().timestamp() - pending["created_at"] < RESONANCE_TTL_SECONDS:
            # A saved tap adds a resonance; it never toggles an existing one off.
            Resonance.objects.get_or_create(member=request.user, experience=shown)


def experience(request, pk, slug):
    shown = get_object_or_404(Experience.objects.visible_to(request.user), pk=pk)
    if slug != shown.slug:
        return redirect(shown, permanent=True)
    if request.method == "GET" and request.user.is_authenticated:
        restore_pending_resonance(request, shown)
    resonated = (
        request.user.is_authenticated and shown.resonances.filter(member=request.user).exists()
    )
    visible = Experience.objects.visible_to(request.user)
    context = {
        "experience": shown,
        "parent": visible.filter(pk=shown.in_response_to_id).first(),
        "responses": Experience.objects.listed(request.user).filter(in_response_to=shown),
        "resonance_count": shown.resonances.count(),
        "resonated": resonated,
    }
    return render(request, "experiences/detail.html", context)


def share_image(request, pk):
    """The picture under a shared link. Whoever asks gets only what a signed-out visitor may see."""
    shown = get_object_or_404(Experience.objects.visible_to(AnonymousUser()), pk=pk)
    if not shown.has_share_image:
        raise Http404
    author = shown.author
    label = f" ({author.get_kind_display()})" if author.is_ai else ""
    # An hour, so a changed title or a hidden story doesn't linger in between.
    headers = {"Cache-Control": "public, max-age=3600"}
    image = draw(shown.title, author.username + label)
    return HttpResponse(image, content_type="image/png", headers=headers)


def from_link(request):
    """The tag named in the address, if the visitor can read a story that has it."""
    readable = Experience.objects.visible_to(request.user)
    for parameter, model, field in (
        ("practice", Practice, "practice_name"),
        ("phenomenon", Phenomenon, "phenomena_names"),
    ):
        tag = model.seen_in(readable).filter(slug=request.GET.get(parameter)).first()
        if tag:
            return {field: tag.name}
    return {}


def write(request, respond_to=None):
    """Anyone can start writing. A signed-out writer's draft waits in the session as they join."""
    if request.user.is_authenticated and not request.user.has_consent:
        return after("consent", request.get_full_path())
    parent = None
    if respond_to:
        parent = get_object_or_404(Experience.objects.visible_to(request.user), pk=respond_to)
    if "discard" in request.POST:
        request.session.pop(DRAFT, None)
        return redirect(request.path)
    draft = request.session.get(DRAFT) if request.method == "GET" else None
    form = ExperienceForm(request.POST or None, initial=draft or from_link(request))
    if form.is_valid():
        if not request.user.is_authenticated:
            request.session[DRAFT] = {field: request.POST.get(field, "") for field in DRAFT_FIELDS}
            # Someone else may open this browser next. Signing in lifts the limit.
            request.session.set_expiry(DRAFT_SECONDS)
            return after("join", request.path)
        request.session.pop(DRAFT, None)
        published = form.save(author=request.user, in_response_to=parent)
        link = request.build_absolute_uri(
            reverse("admin:experiences_experience_change", args=[published.pk])
        )
        notify("A new story", f"Story {published.pk}: {link}")
        return redirect(published)
    context = {
        "form": form,
        "parent": parent,
        "draft": draft,
        "practices": Practice.seen_in(Experience.objects.visible_to(request.user)),
    }
    return render(request, "experiences/write.html", context)


@login_required
def edit(request, pk):
    mine = get_object_or_404(Experience, pk=pk, author=request.user)
    tags = {
        "practice_name": mine.practice.name if mine.practice else "",
        "phenomena_names": ", ".join(p.name for p in mine.phenomena.all()),
    }
    form = ExperienceForm(request.POST or None, instance=mine, initial=tags)
    if form.is_valid():
        return redirect(form.save(author=request.user, in_response_to=mine.in_response_to))
    context = {
        "form": form,
        "editing": mine,
        "practices": Practice.seen_in(Experience.objects.visible_to(request.user)),
    }
    return render(request, "experiences/write.html", context)


@require_POST
def delete_story(request, pk):
    if not request.user.is_authenticated:
        raise Http404
    story = get_object_or_404(request.user.experiences, pk=pk)
    if request.POST.get("confirm") != "yes":
        return redirect("edit", pk)

    story.delete()
    # Only an explicit deletion needs a trail. Deleting an account covers all its stories.
    deletions.warning("Story %s deleted", pk)
    notify(
        f"Story {pk} deleted",
        f"If you restore a backup from before this deletion, delete the story again:\n"
        f"mettakin-manage reapply_story_deletions {pk}\n\n"
        "Delete this email after 30 days, once no backup holds the story.",
    )
    return redirect("me")


@require_POST
def resonate(request, pk):
    shown = get_object_or_404(Experience.objects.visible_to(request.user), pk=pk)
    if not request.user.is_authenticated:
        request.session[PENDING_RESONANCE] = {
            "experience": shown.pk,
            "created_at": timezone.now().timestamp(),
        }
        # As with drafts: the browser forgets it too, unless they sign in.
        request.session.set_expiry(RESONANCE_TTL_SECONDS)
        return after("join", shown.get_absolute_url())
    resonance, created = Resonance.objects.get_or_create(member=request.user, experience=shown)
    if not created:
        resonance.delete()
    return redirect(shown)


def tag_page(request, tag, experiences):
    # A tag only exists for a visitor if they can see at least one experience with it.
    if not experiences:
        raise Http404
    count = len(experiences)
    stories = "story" if count == 1 else "stories"
    if isinstance(tag, Practice):
        heading = f"{capfirst(tag.name)}: what happened when people practiced"
        description = f"Read {count} {stories} from people who practiced {tag.name}."
        invitation = "Is this your practice too?"
        parameter = "practice"
    else:
        heading = f"{capfirst(tag.name)} in meditation"
        description = f"Read {count} {stories} about {tag.name} in meditation."
        invitation = "Did this happen to you?"
        parameter = "phenomenon"
    context = {
        "experiences": experiences,
        "heading": heading,
        "description": description,
        "invitation": invitation,
        "write_query": urlencode({parameter: tag.slug}),
    } | browse(request.user)
    return render(request, "experiences/tag.html", context)


def practice(request, slug):
    tag = get_object_or_404(Practice, slug=slug)
    return tag_page(request, tag, Experience.objects.listed(request.user).filter(practice=tag))


def phenomenon(request, slug):
    tag = get_object_or_404(Phenomenon, slug=slug)
    return tag_page(request, tag, Experience.objects.listed(request.user).filter(phenomena=tag))
