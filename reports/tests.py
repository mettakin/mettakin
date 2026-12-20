from datetime import timedelta

from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from experiences.models import Experience
from experiences.tests import experience, member
from ideas.models import Comment, Idea
from members.models import Member

from .models import Report

STEWARD = "test-steward@example.com"
WORDS = "Test words only the steward reads."


def report_url(kind, post):
    return reverse("report", args=[kind, post.pk])


@override_settings(ALERT_EMAIL=STEWARD)
class ReportTests(TestCase):
    def setUp(self):
        self.writer = member("writer")
        self.story = experience(self.writer, title="Test story")

    def send(self, url, **fields):
        data = {"reason": Report.Reason.ATTACK, "words": WORDS} | fields
        return self.client.post(url, data)

    def test_a_visitor_reports_a_story_and_the_steward_gets_a_number_and_a_link(self):
        response = self.send(report_url("story", self.story))
        self.assertRedirects(response, reverse("report_sent"))
        sent = Report.objects.get()
        self.assertEqual((sent.experience, sent.words), (self.story, WORDS))
        [email] = mail.outbox
        self.assertEqual(email.to, [STEWARD])
        self.assertIn(f"Report {sent.pk}", email.body)
        self.assertIn(reverse("admin:reports_report_changelist"), email.body)
        for secret in (WORDS, "Test story", "writer"):
            self.assertNotIn(secret, email.subject + email.body)

    def test_whoever_leaves_an_email_gets_a_confirmation_in_our_words_only(self):
        self.send(report_url("story", self.story), email="test-reporter@example.com")
        confirmation = mail.outbox[-1]
        self.assertEqual(confirmation.to, ["test-reporter@example.com"])
        self.assertNotIn(WORDS, confirmation.body)
        self.assertNotIn("Test story", confirmation.body)

    def test_the_form_does_not_record_who_sent_it(self):
        self.client.force_login(member("reporter"))
        self.send(report_url("story", self.story))
        self.assertNotIn("reporter", str(Report.objects.values().get()))
        related = {field.related_model for field in Report._meta.get_fields()}  # noqa: SLF001
        self.assertNotIn(Member, related)

    def test_ten_reports_hide_nothing_and_send_one_email(self):
        for n in range(10):
            self.send(report_url("story", self.story), words=f"Test {n}")
        self.assertEqual(Report.objects.count(), 10)
        self.story.refresh_from_db()
        self.assertEqual(self.story.hidden_reason, "")
        self.assertContains(self.client.get(self.story.get_absolute_url()), "Test story")
        self.assertEqual(len(mail.outbox), 1)

    def test_the_steward_hears_again_after_a_quiet_while(self):
        self.send(report_url("story", self.story))
        Report.objects.update(created_at=timezone.now() - timedelta(minutes=11))
        self.send(report_url("story", self.story))
        self.assertEqual(len(mail.outbox), 2)

    def test_one_confirmation_a_day_per_address_so_nobody_can_flood_a_stranger(self):
        for address in ("test-stranger@example.com", "Test-Stranger@example.com"):
            self.send(report_url("story", self.story), email=address)
        to_stranger = [m for m in mail.outbox if m.to != [STEWARD]]
        self.assertEqual(len(to_stranger), 1)
        Report.objects.update(created_at=timezone.now() - timedelta(days=2))
        self.send(report_url("story", self.story), email="test-stranger@example.com")
        self.assertEqual(len([m for m in mail.outbox if m.to != [STEWARD]]), 2)

    def test_nobody_reports_what_they_cannot_read(self):
        community = experience(self.writer, Experience.Visibility.COMMUNITY, title="Test community")
        hidden = experience(self.writer, title="Test hidden", hidden_reason="Test reason.")
        for url in (report_url("story", community), report_url("story", hidden), "/report/x/1/"):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 404)
                self.assertEqual(self.send(url).status_code, 404)
        self.assertFalse(Report.objects.exists())
        self.client.force_login(member("reader"))
        self.assertEqual(self.client.get(report_url("story", community)).status_code, 200)
        self.assertEqual(self.client.get(report_url("story", hidden)).status_code, 404)

    def test_ideas_and_comments_can_be_reported(self):
        idea = Idea.objects.create(author=self.writer, title="Test idea", body="Test body.")
        comment = Comment.objects.create(idea=idea, author=self.writer, body="Test comment.")
        self.send(report_url("idea", idea))
        self.send(report_url("comment", comment))
        self.assertEqual(Report.objects.filter(idea=idea).count(), 1)
        self.assertEqual(Report.objects.filter(comment=comment).count(), 1)
        hidden = Comment.objects.create(
            idea=idea, author=self.writer, body="Test hidden.", hidden_reason="Test reason."
        )
        self.assertEqual(self.send(report_url("comment", hidden)).status_code, 404)

    def test_a_comment_under_a_hidden_idea_cannot_be_reported(self):
        idea = Idea.objects.create(
            author=self.writer, title="Test idea", body="Test.", hidden_reason="Test reason."
        )
        comment = Comment.objects.create(idea=idea, author=member("other"), body="Test comment.")
        self.assertEqual(self.client.get(report_url("comment", comment)).status_code, 404)

    def test_the_report_link_shows_to_everyone_but_the_writer(self):
        url = report_url("story", self.story)
        self.assertContains(self.client.get(self.story.get_absolute_url()), url)
        self.client.force_login(self.writer)
        self.assertNotContains(self.client.get(self.story.get_absolute_url()), url)

    def test_the_form_never_reaches_search_engines(self):
        response = self.client.get(report_url("story", self.story))
        self.assertContains(response, '<meta name="robots" content="noindex">')


@override_settings(ALERT_EMAIL=STEWARD)
class DecisionTests(TestCase):
    def setUp(self):
        steward = member("steward", is_staff=True, is_superuser=True)
        self.client.force_login(steward)
        self.story = experience(member("writer"), title="Test story")
        self.report = Report.objects.create(
            experience=self.story,
            reason=Report.Reason.SPAM,
            words=WORDS,
            name="Test reporter",
            email="test-reporter@example.com",
        )
        self.url = reverse("admin:reports_report_change", args=[self.report.pk])

    def decide(self, decision):
        # The email goes out once the save is committed.
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(self.url, {"decision": decision})

    def test_a_decision_erases_what_the_sender_wrote_and_tells_them(self):
        self.decide(Report.Decision.KEPT)
        self.report.refresh_from_db()
        self.assertEqual((self.report.words, self.report.name, self.report.email), ("", "", ""))
        self.assertEqual(self.report.reason, Report.Reason.SPAM)
        self.assertIsNotNone(self.report.decided_at)
        [email] = mail.outbox
        self.assertEqual(email.to, ["test-reporter@example.com"])
        self.assertIn("kept the post up", email.body)
        self.assertIn("reply to this email", email.body)
        self.assertNotIn(WORDS, email.body)

    def test_nobody_is_told_a_post_is_hidden_while_it_is_still_up(self):
        response = self.decide(Report.Decision.HIDDEN)
        self.assertContains(response, "isn&#x27;t hidden yet")
        self.report.refresh_from_db()
        self.assertEqual((self.report.decision, self.report.words), ("", WORDS))
        self.assertEqual(mail.outbox, [])
        self.story.hidden_reason = "Test reason."
        self.story.save()
        self.decide(Report.Decision.HIDDEN)
        [email] = mail.outbox
        self.assertIn("we hid the post", email.body)

    def test_a_decision_is_final(self):
        self.decide(Report.Decision.KEPT)
        self.story.hidden_reason = "Test reason."
        self.story.save()
        self.decide(Report.Decision.HIDDEN)
        self.report.refresh_from_db()
        self.assertEqual(self.report.decision, Report.Decision.KEPT)
        self.assertEqual(len(mail.outbox), 1)

    def test_the_steward_sees_earlier_reports_about_the_same_post(self):
        self.decide(Report.Decision.KEPT)
        later = Report.objects.create(experience=self.story, reason=Report.Reason.ATTACK)
        page = self.client.get(reverse("admin:reports_report_change", args=[later.pk]))
        self.assertContains(page, "spam or advertising., kept</li>")
        self.assertContains(page, self.story.get_absolute_url())

    def test_the_steward_reads_reports_about_comments(self):
        idea = Idea.objects.create(author=self.story.author, title="Test idea", body="Test.")
        comment = Comment.objects.create(idea=idea, author=idea.author, body="Test comment.")
        about = Report.objects.create(comment=comment, reason=Report.Reason.SPAM)
        page = self.client.get(reverse("admin:reports_report_change", args=[about.pk]))
        self.assertContains(page, "Test comment.")
        self.assertContains(page, reverse("admin:ideas_idea_change", args=[idea.pk]))
