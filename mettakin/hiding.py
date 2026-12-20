"""Hiding a post: a story, an idea or a comment. See docs/specs/reports.md."""

from django.db import models
from django.utils import timezone


def not_hidden_from(member, prefix=""):
    """The condition for posts that aren't hidden. A writer always finds their own.

    The prefix reaches posts through a relation, like "responses__".
    """
    shown = models.Q(**{f"{prefix}hidden_reason": ""})
    if member.is_authenticated:
        shown |= models.Q(**{f"{prefix}author": member})
    return shown


class HideableQuerySet(models.QuerySet):
    def visible_to(self, member):
        return self.filter(not_hidden_from(member))


class Hideable(models.Model):
    # A post is hidden exactly when it has a reason, so nobody can hide one without giving it.
    hidden_reason = models.TextField(
        "hide it, because",
        blank=True,
        help_text="With a reason here, only its writer still sees the post, and the reason with "
        "it. Say which point of the list it's about and what in the post you mean. "
        "Empty it to bring the post back.",
    )
    hidden_at = models.DateTimeField(null=True, editable=False)

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not self.hidden_reason:
            self.hidden_at = None
        elif not self.hidden_at:
            self.hidden_at = timezone.now()
        super().save(*args, **kwargs)
