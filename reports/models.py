"""A report about a post. A person decides; a report never hides anything by itself.

See docs/specs/reports.md.
"""

from django.db import models
from django.utils import timezone

from experiences.models import Experience
from ideas.models import Comment, Idea


class Report(models.Model):
    # The list on the public page of what we hide, in the same order.
    class Reason(models.TextChoices):
        ATTACK = "attack", "It attacks a person or a group."
        PRIVATE = "private", "It shares private details of a real person."
        SPAM = "spam", "It's spam or advertising."
        MADE_UP = "made-up", "It didn't happen, or an AI made it up."
        ILLEGAL = "illegal", "It's illegal."

    class Decision(models.TextChoices):
        HIDDEN = "hidden", "hidden"
        KEPT = "kept", "kept up"

    # Exactly one of these three. A post that's deleted takes its reports with it.
    experience = models.ForeignKey(
        Experience, null=True, blank=True, on_delete=models.CASCADE, related_name="reports"
    )
    idea = models.ForeignKey(
        Idea, null=True, blank=True, on_delete=models.CASCADE, related_name="reports"
    )
    comment = models.ForeignKey(
        Comment, null=True, blank=True, on_delete=models.CASCADE, related_name="reports"
    )
    reason = models.CharField(max_length=20, choices=Reason)
    # No field for the member who sent it, so nobody can find out by accident.
    words = models.TextField(blank=True, max_length=2000)
    name = models.CharField(blank=True, max_length=100)
    email = models.EmailField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    decision = models.CharField(
        max_length=20,
        choices=Decision,
        blank=True,
        help_text="Saving a decision erases the words, the name and the email, and tells the "
        "sender if they left an email. Hide the post itself on its own page, with a reason.",
    )
    decided_at = models.DateTimeField(null=True, editable=False)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.CheckConstraint(
                name="report_is_about_one_post",
                condition=(
                    models.Q(experience__isnull=False, idea__isnull=True, comment__isnull=True)
                    | models.Q(experience__isnull=True, idea__isnull=False, comment__isnull=True)
                    | models.Q(experience__isnull=True, idea__isnull=True, comment__isnull=False)
                ),
            )
        ]

    def __str__(self):
        return f"Report {self.pk}"

    @property
    def post(self):
        return self.experience or self.idea or self.comment

    def earlier(self):
        """Reports about the same post that came before this one."""
        same_post = Report.objects.filter(
            experience=self.experience, idea=self.idea, comment=self.comment
        )
        return same_post.filter(created_at__lt=self.created_at)

    def decide(self):
        """Records the decision and erases what the sender wrote. Returns the address to tell."""
        tell = self.email
        self.decided_at = timezone.now()
        self.words = self.name = self.email = ""
        self.save()
        return tell
