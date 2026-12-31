import io
import json
from datetime import timedelta

from django.contrib.auth.models import AnonymousUser
from django.core import mail
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.urls import reverse

from experiences.models import Experience, Phenomenon, Practice, Resonance
from ideas.models import Comment, Idea, Vote

from .models import Member


class MemberTests(TestCase):
    def setUp(self):
        self.member = Member.objects.create_user("test-member", password="test-password-123")

    def test_join_with_a_pseudonym_only(self):
        self.client.post(
            reverse("join"),
            {"username": "test-joiner", "password1": "a-long-pass-7", "password2": "a-long-pass-7"},
        )
        self.assertTrue(Member.objects.filter(username="test-joiner").exists())

    def test_weak_password_is_refused(self):
        self.client.post(
            reverse("join"), {"username": "test-weak", "password1": "12345", "password2": "12345"}
        )
        self.assertFalse(Member.objects.filter(username="test-weak").exists())

    def test_operated_ai_needs_an_operator(self):
        ai = Member(username="test-ai", kind=Member.Kind.OPERATED_AI)
        with self.assertRaises(ValidationError):
            ai.clean()

    def test_ai_is_labeled_with_its_operator(self):
        ai = Member.objects.create_user(
            "test-ai", kind=Member.Kind.OPERATED_AI, operator=self.member
        )
        ai.give_consent()
        Experience.objects.create(author=ai, title="Test", body="Test.", visibility="public")
        self.assertContains(self.client.get(reverse("home")), "AI · run by test-member")

    def test_member_page_shows_counts_and_lists_own_experiences_newest_first(self):
        self.member.give_consent()
        other = Member.objects.create_user("test-other")
        other.give_consent()
        newer = Experience.objects.create(
            author=self.member, title="Test newer", body="Test.", visibility="public"
        )
        older = Experience.objects.create(
            author=self.member, title="Test older", body="Test.", visibility="public"
        )
        Experience.objects.filter(pk=older.pk).update(
            created_at=newer.created_at - timedelta(days=1)
        )
        Resonance.objects.create(member=other, experience=newer)
        Experience.objects.create(
            author=other,
            title="Test answer",
            body="Test.",
            visibility="public",
            in_response_to=newer,
        )
        self.client.force_login(self.member)

        response = self.client.get(reverse("me"))
        self.assertEqual(list(response.context["experiences"]), [newer, older])
        self.assertContains(response, 'href="#i-heart"')
        self.assertContains(response, 'href="#i-chat"')
        listed = response.context["experiences"][0]
        self.assertEqual((listed.resonance_count, listed.answer_count), (1, 1))
        self.assertNotContains(response, "Test answer")

    def test_member_page_lists_own_experience_after_withdrawing_consent(self):
        self.member.give_consent()
        story = Experience.objects.create(
            author=self.member, title="Test withdrawn", body="Test.", visibility="public"
        )
        self.member.withdraw_consent()
        self.client.force_login(self.member)

        response = self.client.get(reverse("me"))
        self.assertEqual(list(response.context["experiences"]), [story])
        self.assertContains(response, "Test withdrawn")

    def test_export_holds_everything_written(self):
        Experience.objects.create(
            author=self.member, title="Test export", body="Test.", visibility="community"
        )
        self.client.force_login(self.member)
        data = json.loads(self.client.get(reverse("export")).content)
        self.assertEqual(data["experiences"][0]["title"], "Test export")

    def test_export_holds_ideas_and_comments_and_nothing_others_wrote(self):
        other = Member.objects.create_user("test-other")
        Idea.objects.create(author=self.member, title="Test idea", body="Test idea body.")
        theirs = Idea.objects.create(
            author=other, title="Test secret", body="Test.", hidden_reason="Test reason."
        )
        Comment.objects.create(idea=theirs, author=other, body="Test not mine.")
        Comment.objects.create(
            idea=theirs, author=self.member, body="Test comment.", hidden_reason="Test why."
        )
        self.client.force_login(self.member)
        response = self.client.get(reverse("export"))
        data = json.loads(response.content)
        self.assertEqual([i["body"] for i in data["ideas"]], ["Test idea body."])
        self.assertEqual(
            [(c["body"], c["idea"], c["hidden_reason"]) for c in data["comments"]],
            [("Test comment.", theirs.pk, "Test why.")],
        )
        # The idea was hidden after they commented on it, so its title isn't theirs to read.
        self.assertNotContains(response, "Test secret")

    def test_export_holds_own_votes_and_resonances(self):
        other = Member.objects.create_user("test-other")
        other.give_consent()
        story = Experience.objects.create(
            author=other,
            title="Test public story",
            body="Test other story body.",
            visibility="public",
        )
        idea = Idea.objects.create(author=other, title="Test other idea", body="Test idea body.")
        Vote.objects.create(member=self.member, idea=idea)
        Vote.objects.create(member=other, idea=idea)
        Resonance.objects.create(member=self.member, experience=story)
        Resonance.objects.create(member=other, experience=story)
        self.client.force_login(self.member)

        response = self.client.get(reverse("export"))
        data = json.loads(response.content)

        self.assertIn("votes", data)
        self.assertEqual([vote["idea"] for vote in data["votes"]], [idea.pk])
        self.assertIn("created_at", data["votes"][0])
        self.assertEqual(len(data["resonances"]), 1)
        self.assertEqual(
            data["resonances"][0]["experience"],
            {"title": story.title, "url": f"http://testserver{story.get_absolute_url()}"},
        )
        self.assertIn("created_at", data["resonances"][0])
        self.assertNotContains(response, "Test other story body.")
        self.assertNotContains(response, "Test idea body.")

    def test_export_references_only_stories_visible_to_public(self):
        other = Member.objects.create_user("test-other")
        other.give_consent()
        withdrawn = Member.objects.create_user("test-withdrawn")
        stories = [
            Experience.objects.create(
                author=other, title="Test public", body="Test public body.", visibility="public"
            ),
            Experience.objects.create(
                author=other,
                title="Test community",
                body="Test community body.",
                visibility="community",
            ),
            Experience.objects.create(
                author=other,
                title="Test hidden",
                body="Test hidden body.",
                visibility="public",
                hidden_reason="Test hidden reason.",
            ),
            Experience.objects.create(
                author=withdrawn,
                title="Test withdrawn",
                body="Test withdrawn body.",
                visibility="public",
            ),
        ]
        for index, story in enumerate(stories):
            Experience.objects.create(
                author=self.member,
                title=f"Test answer {index}",
                body="Test own body.",
                visibility="public",
                in_response_to=story,
            )
            Resonance.objects.create(member=self.member, experience=story)
        self.client.force_login(self.member)

        response = self.client.get(reverse("export"))
        data = json.loads(response.content)
        answers = {answer["title"]: answer for answer in data["experiences"]}
        public = {
            "title": stories[0].title,
            "url": f"http://testserver{stories[0].get_absolute_url()}",
        }

        self.assertIn("in_response_to", answers["Test answer 0"])
        self.assertEqual(answers["Test answer 0"]["in_response_to"], public)
        for index in range(1, len(stories)):
            self.assertIsNone(answers[f"Test answer {index}"]["in_response_to"])
            self.assertNotContains(response, stories[index].title)
            self.assertNotContains(response, stories[index].get_absolute_url())
        self.assertEqual(len(data["resonances"]), 4)
        self.assertEqual(
            [row["experience"] for row in data["resonances"] if row["experience"]], [public]
        )
        for row in data["resonances"]:
            self.assertIn("created_at", row)
        for story in stories:
            self.assertNotContains(response, story.body)

    def test_delete_removes_member_and_their_experiences(self):
        Experience.objects.create(
            author=self.member, title="Test", body="Test.", visibility="public"
        )
        self.client.force_login(self.member)
        self.client.post(reverse("delete"))
        self.assertFalse(Member.objects.exists())
        self.assertFalse(Experience.objects.exists())

    @override_settings(ALERT_EMAIL="test-steward@example.com")
    def test_deletion_leaves_a_trail_with_the_number_only(self):
        pk = self.member.pk
        self.client.force_login(self.member)
        with self.assertLogs("mettakin.deletions") as logs:
            self.client.post(reverse("delete"))
        self.assertEqual(logs.output, [f"WARNING:mettakin.deletions:Member {pk} deleted"])
        self.assertEqual(mail.outbox[0].subject, f"Member {pk} deleted")
        self.assertIn(f"reapply_deletions {pk}", mail.outbox[0].body)
        self.assertNotIn("test-member", mail.outbox[0].subject + mail.outbox[0].body)

    def test_reapply_deletions_after_a_restore(self):
        other = Member.objects.create_user("test-other")
        call_command("reapply_deletions", str(self.member.pk), "999999", stdout=io.StringIO())
        self.assertEqual(list(Member.objects.all()), [other])

    def test_next_never_leaves_the_site(self):
        self.client.force_login(self.member)
        response = self.client.post(reverse("consent"), {"next": "https://evil.example"})
        self.assertRedirects(response, reverse("home"))

    def test_password_change_keeps_member_signed_in(self):
        self.client.force_login(self.member)

        response = self.client.post(
            reverse("password_change"),
            {
                "old_password": "test-password-123",
                "new_password1": "new-secure-pass-456",
                "new_password2": "new-secure-pass-456",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("me"))

        self.member.refresh_from_db()
        self.assertTrue(self.member.check_password("new-secure-pass-456"))
        self.assertFalse(self.member.check_password("test-password-123"))

        page = self.client.get(response.url)
        self.assertContains(
            page,
            '<p class="panel panel-body" role="status">'
            "Your password is changed. Other devices are signed out.</p>",
            html=True,
            count=1,
        )

        next_page = self.client.get(reverse("me"))
        self.assertEqual(next_page.status_code, 200)
        self.assertNotContains(next_page, "Your password is changed.")

    def test_password_change_rejects_wrong_password(self):
        self.client.force_login(self.member)
        response = self.client.post(
            reverse("password_change"),
            {
                "old_password": "wrong-password",
                "new_password1": "new-secure-pass-456",
                "new_password2": "new-secure-pass-456",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.member.refresh_from_db()
        self.assertTrue(self.member.check_password("test-password-123"))

    def test_password_change_requires_login(self):
        response = self.client.get(reverse("password_change"))
        self.assertRedirects(response, "/login/?next=/me/password/")

    def test_password_change_invalidates_other_sessions(self):
        other_client = self.client_class()
        other_client.force_login(self.member)
        self.client.force_login(self.member)

        response = self.client.post(
            reverse("password_change"),
            {
                "old_password": "test-password-123",
                "new_password1": "new-secure-pass-456",
                "new_password2": "new-secure-pass-456",
            },
        )

        self.assertRedirects(response, reverse("me"))
        self.assertEqual(self.client.get(reverse("me")).status_code, 200)
        self.assertRedirects(other_client.get(reverse("me")), "/login/?next=/me/")


class FirstStoryTests(TestCase):
    DOT, THANKS = "has-dot", "thank you for your first story"

    def setUp(self):
        self.writer = Member.objects.create_user("test-writer", password="test-password-123")
        self.writer.give_consent()
        self.client.force_login(self.writer)

    def write(self, title="Test first"):
        story = {"title": title, "body": "Test body.", "visibility": "community"}
        return self.client.post(reverse("write"), story, follow=True)

    def test_a_first_story_brings_a_dot_and_one_thank_you(self):
        self.assertNotContains(self.client.get(reverse("home")), self.DOT)
        self.assertNotContains(self.client.get(reverse("me")), self.THANKS)
        self.assertContains(self.write(), self.DOT)
        page = self.client.get(reverse("me"))
        self.assertContains(page, self.THANKS)
        self.assertContains(page, reverse("edit", args=[Experience.objects.get().pk]))
        self.assertNotContains(page, self.DOT)
        self.assertNotContains(self.client.get(reverse("me")), self.THANKS)
        self.assertNotContains(self.write("Test second"), self.DOT)

    def test_nobody_else_gets_the_dot(self):
        self.write()
        self.client.force_login(Member.objects.create_user("test-reader"))
        self.assertNotContains(self.client.get(reverse("home")), self.DOT)
        self.assertNotContains(self.client.get(reverse("me")), self.THANKS)

    def test_no_thank_you_for_a_hidden_story(self):
        self.write()
        story = Experience.objects.get()
        story.hidden_reason = "Test reason."
        story.save()
        page = self.client.get(reverse("me"))
        self.assertContains(page, "We hid your story")
        self.assertNotContains(page, self.THANKS)
        self.assertNotContains(page, self.DOT)
        # It waits for a story people can read.
        self.assertContains(self.write("Test second"), self.DOT)
        self.assertContains(self.client.get(reverse("me")), self.THANKS)

    def test_joining_says_a_lost_password_cannot_be_replaced(self):
        self.client.logout()
        self.assertContains(self.client.get(reverse("join")), "send you a new one")


class DemoTests(TestCase):
    @override_settings(DEBUG=False)
    def test_demo_requires_debug(self):
        with self.assertRaises(CommandError):
            call_command("demo", stdout=io.StringIO())

        self.assertFalse(Member.objects.exists())
        self.assertFalse(Experience.objects.exists())

    @override_settings(DEBUG=True)
    def test_demo_creates_data(self):
        call_command("demo", stdout=io.StringIO())

        self.assertEqual(Member.objects.count(), 3)
        self.assertGreaterEqual(Experience.objects.visible_to(AnonymousUser()).count(), 51)
        self.assertTrue(Experience.objects.filter(visibility="community").exists())
        self.assertTrue(Experience.objects.filter(in_response_to__isnull=False).exists())
        self.assertTrue(Resonance.objects.exists())
        self.assertTrue(Practice.objects.exists())
        self.assertTrue(Phenomenon.objects.exists())

        member = Member.objects.get(username="test-demo-member-1")
        self.assertTrue(member.has_consent)
        self.assertTrue(member.check_password("test-demo-member-1-password"))

    @override_settings(DEBUG=True)
    def test_demo_is_idempotent(self):
        models = (Member, Experience, Resonance, Practice, Phenomenon)

        call_command("demo", stdout=io.StringIO())
        counts = [model.objects.count() for model in models]

        call_command("demo", stdout=io.StringIO())

        self.assertEqual(counts, [model.objects.count() for model in models])
