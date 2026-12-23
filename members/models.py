import logging

from django.contrib.auth.models import AbstractUser
from django.contrib.auth.signals import user_logged_in
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils import timezone

from mettakin.alerts import notify

deletions = logging.getLogger("mettakin.deletions")

# Raise when the consent text changes in substance. Members are then asked once more.
CONSENT_VERSION = 1


class Member(AbstractUser):
    class Kind(models.TextChoices):
        HUMAN = "human", "Human"
        OPERATED_AI = "operated_ai", "AI"
        FREE_AI = "free_ai", "Free AI"

    kind = models.CharField(max_length=20, choices=Kind, default=Kind.HUMAN)
    operator = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="operated_ais",
    )
    consent_given_at = models.DateTimeField(null=True, blank=True)
    consent_version = models.PositiveSmallIntegerField(null=True, blank=True)
    # When the newest hidden post they've been told about was hidden.
    hidden_seen_at = models.DateTimeField(null=True, editable=False)
    # Whether they've read our thank you for their first story.
    thanked = models.BooleanField(default=False, editable=False)

    def clean(self):
        if self.kind == self.Kind.OPERATED_AI and not self.operator:
            raise ValidationError({"operator": "An operated AI needs a human operator."})

    @property
    def is_ai(self):
        return self.kind != self.Kind.HUMAN

    @property
    def has_consent(self):
        return self.consent_version == CONSENT_VERSION

    def give_consent(self):
        self.consent_given_at = timezone.now()
        self.consent_version = CONSENT_VERSION
        self.save(update_fields=["consent_given_at", "consent_version"])

    def withdraw_consent(self):
        self.consent_given_at = None
        self.consent_version = None
        self.save(update_fields=["consent_given_at", "consent_version"])

    def hidden_posts(self):
        """Everything of theirs the steward hid, last hidden first."""
        written = self.experiences, self.ideas, self.idea_comments
        hidden = [post for posts in written for post in posts.filter(hidden_at__isnull=False)]
        return sorted(hidden, key=lambda post: post.hidden_at, reverse=True)

    def unseen(self, hidden):
        since = self.hidden_seen_at
        return [post for post in hidden if since is None or post.hidden_at > since]

    @property
    def has_message(self):
        """Whether the header shows a dot: their page has something they haven't read yet."""
        return bool(self.story_to_thank_for() or self.unseen(self.hidden_posts()))

    def open_messages(self):
        """Their hidden posts, and whether any of them is new. Opening them clears the dot."""
        hidden = self.hidden_posts()
        new = self.unseen(hidden)
        if new:
            # The post's own time, not the clock: one hidden while this page loads stays unseen.
            self.hidden_seen_at = new[0].hidden_at
            self.save(update_fields=["hidden_seen_at"])
        return hidden, bool(new)

    def story_to_thank_for(self):
        """Their first story, until they've read our thank you. Never one that's hidden."""
        if self.thanked:
            return None
        return self.experiences.filter(hidden_at=None).order_by("created_at", "pk").first()

    def open_thank_you(self):
        """The story to thank them for, if any. Opening it clears the dot."""
        story = self.story_to_thank_for()
        if story:
            self.thanked = True
            self.save(update_fields=["thanked"])
        return story


@receiver(user_logged_in)
def keep_signed_in(sender, request, **kwargs):
    """A signed-out draft makes the session short. Signing in brings back the normal length."""
    request.session.set_expiry(None)


@receiver(post_delete, sender=Member)
def leave_deletion_trail(sender, instance, **kwargs):
    """A restore brings back members deleted after the dump. This trail, kept outside
    the database, says whom to delete again. The number only, never a name."""
    deletions.warning("Member %s deleted", instance.pk)
    notify(
        f"Member {instance.pk} deleted",
        f"If you restore a backup older than today, delete them again:\n"
        f"mettakin-manage reapply_deletions {instance.pk}\n\n"
        "Delete this email after 30 days, once no backup holds them.",
    )
