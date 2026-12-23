from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils.text import slugify

from members.models import CONSENT_VERSION
from mettakin.hiding import Hideable, not_hidden_from

from .share_image import can_draw


class Tag(models.Model):
    MAX_LENGTH = 60

    name = models.CharField(max_length=MAX_LENGTH)
    slug = models.SlugField(max_length=MAX_LENGTH, unique=True, allow_unicode=True)

    class Meta:
        abstract = True
        ordering = ["name"]

    def __str__(self):
        return self.name

    @classmethod
    def named(cls, name):
        """The tag for this name, created if new. None when the name has no letters."""
        slug = slugify(name, allow_unicode=True)
        if not slug:
            return None
        return cls.objects.get_or_create(slug=slug, defaults={"name": name.strip()})[0]

    @classmethod
    def seen_in(cls, experiences):
        """Tags used by these experiences, most used first, each with its count."""
        return (
            cls.objects.filter(experiences__in=experiences)
            .annotate(count=models.Count("experiences", distinct=True))
            .order_by("-count", "name")
        )

    @classmethod
    def from_names(cls, names):
        tags = (cls.named(name) for name in names)
        return list({tag.pk: tag for tag in tags if tag}.values())


class Practice(Tag):
    def get_absolute_url(self):
        return reverse("practice", args=[self.slug])


class Phenomenon(Tag):
    class Meta(Tag.Meta):
        verbose_name_plural = "phenomena"

    def get_absolute_url(self):
        return reverse("phenomenon", args=[self.slug])


def readable_by(member, prefix=""):
    """The one condition for who can read an experience, also when it's reached as an answer."""
    # Withdrawing consent hides everything the member wrote until they consent again.
    consented = models.Q(**{f"{prefix}author__consent_version": CONSENT_VERSION})
    readable = consented & not_hidden_from(member, prefix)
    if not member.is_authenticated:
        readable &= models.Q(**{f"{prefix}visibility": Experience.Visibility.PUBLIC})
    return readable


class ExperienceQuerySet(models.QuerySet):
    def visible_to(self, member):
        visible = self.filter(readable_by(member))
        return visible.select_related("author", "author__operator", "practice")

    def listed(self, member):
        """Visible experiences with me-too and answer counts. Only visible answers count."""
        answers = readable_by(member, "responses__")
        return (
            self.visible_to(member)
            .annotate(
                resonance_count=models.Count("resonances", distinct=True),
                answer_count=models.Count("responses", filter=answers, distinct=True),
            )
            .order_by("-created_at", "-pk")
        )


class Experience(Hideable):
    KIND = "story"

    class Visibility(models.TextChoices):
        PUBLIC = "public", "Everyone, including search engines"
        COMMUNITY = "community", "Only Mettakin members"

    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="experiences"
    )
    title = models.CharField(max_length=120)
    body = models.TextField(max_length=20_000)
    practice = models.ForeignKey(
        Practice, null=True, blank=True, on_delete=models.SET_NULL, related_name="experiences"
    )
    phenomena = models.ManyToManyField(Phenomenon, blank=True, related_name="experiences")
    visibility = models.CharField(max_length=20, choices=Visibility)
    in_response_to = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="responses"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    objects = ExperienceQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("experience", args=[self.pk, self.slug])

    @property
    def slug(self):
        return slugify(self.title, allow_unicode=True) or "-"

    @property
    def has_share_image(self):
        """Whether a shared link shows this story's own picture instead of the general one."""
        public = self.visibility == self.Visibility.PUBLIC
        return public and can_draw(self.title) and can_draw(self.author.username)


class Resonance(models.Model):
    """A member saying: this happened to me too."""

    member = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="resonances"
    )
    experience = models.ForeignKey(Experience, on_delete=models.CASCADE, related_name="resonances")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["member", "experience"], name="one_resonance_each")
        ]

    def __str__(self):
        return f"{self.member} resonated with {self.experience}"
