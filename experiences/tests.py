import io
import struct
from datetime import timedelta
from email.utils import parsedate_to_datetime
from unittest.mock import patch
from xml.etree import ElementTree

from django.conf import settings
from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape
from django.utils.http import urlencode

from members.models import Member

from .models import Experience, Phenomenon, Practice, Resonance
from .share_image import LEFT, WIDTH, Canvas, draw


def member(name="test-member", consent=True, **fields):
    created = Member.objects.create_user(name, password="test-password-123", **fields)
    if consent:
        created.give_consent()
    return created


def experience(author, visibility=Experience.Visibility.PUBLIC, **fields):
    fields.setdefault("title", "Test experience 1")
    fields.setdefault("body", "Test body.")
    return Experience.objects.create(author=author, visibility=visibility, **fields)


class VisibilityTests(TestCase):
    def setUp(self):
        self.author = member()
        self.public = experience(self.author, title="Test public")
        self.community = experience(
            self.author, Experience.Visibility.COMMUNITY, title="Test community"
        )

    def test_visitors_see_only_public_experiences(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Test public")
        self.assertNotContains(response, "Test community")
        detail = self.client.get(self.community.get_absolute_url())
        self.assertEqual(detail.status_code, 404)

    def test_members_see_community_experiences(self):
        self.client.force_login(member("reader"))
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Test community")

    def test_withdrawn_consent_hides_everything_the_author_wrote(self):
        self.author.withdraw_consent()
        self.client.force_login(member("reader"))
        response = self.client.get(reverse("home"))
        self.assertNotContains(response, "Test public")
        self.assertNotContains(response, "Test community")

    def test_an_answer_names_its_parent_only_to_those_who_can_read_it(self):
        answer = experience(member("answerer"), in_response_to=self.community, title="Test answer")
        url = answer.get_absolute_url()
        self.assertNotContains(self.client.get(url), self.community.get_absolute_url())
        self.assertNotContains(self.client.get(url), "Test community")
        self.client.force_login(member("reader"))
        self.assertContains(self.client.get(url), "Test community")
        self.author.withdraw_consent()
        self.assertNotContains(self.client.get(url), "Test community")

    def test_wrong_slug_redirects_to_the_right_address(self):
        url = reverse("experience", args=[self.public.pk, "old-title"])
        response = self.client.get(url)
        self.assertRedirects(response, self.public.get_absolute_url(), status_code=301)


class WriteTests(TestCase):
    def post(self, **fields):
        data = {"title": "Test title", "body": "Test body.", "visibility": "public"} | fields
        return self.client.post(reverse("write"), data)

    @override_settings(ALERT_EMAIL="test-steward@example.com")
    def test_new_stories_notify_the_steward(self):
        author = member()
        self.client.force_login(author)

        for count, visibility in enumerate(("public", "community"), start=1):
            title = f"Test story {count}"
            self.post(title=title, visibility=visibility)
            story = Experience.objects.get(title=title)

            self.assertEqual(len(mail.outbox), count)
            message = mail.outbox[-1]
            self.assertEqual(message.subject, "A new story")
            self.assertEqual(message.to, ["test-steward@example.com"])
            self.assertIn(
                reverse("admin:experiences_experience_change", args=[story.pk]),
                message.body,
            )

            content = message.subject + message.body
            self.assertNotIn(story.title, content)
            self.assertNotIn(story.body, content)
            self.assertNotIn(author.username, content)
            self.assertNotIn(story.get_absolute_url(), content)

    @override_settings(ALERT_EMAIL="test-steward@example.com")
    def test_edit_does_not_notify_the_steward(self):
        author = member()
        story = experience(author)
        self.client.force_login(author)

        self.client.post(
            reverse("edit", args=[story.pk]),
            {"title": "Test edited", "body": "Test body.", "visibility": "public"},
        )

        story.refresh_from_db()
        self.assertEqual(story.title, "Test edited")
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(ALERT_EMAIL="test-steward@example.com")
    def test_story_is_published_when_email_fails(self):
        self.client.force_login(member())

        with patch("mettakin.alerts.send_mail", side_effect=OSError("Test email failure")) as send:
            response = self.post()

        send.assert_called_once()
        story = Experience.objects.get()
        self.assertRedirects(response, story.get_absolute_url())

    def test_visitors_write_first_and_join_after(self):
        self.assertEqual(self.client.get(reverse("write")).status_code, 200)
        response = self.post(title="Test draft")
        self.assertRedirects(response, f"{reverse('join')}?next=%2Fwrite%2F")
        self.assertFalse(Experience.objects.exists())
        self.client.force_login(member())
        self.assertContains(self.client.get(reverse("write")), 'value="Test draft"')
        self.post(title="Test draft")
        self.assertEqual(Experience.objects.get().title, "Test draft")
        self.assertNotIn("draft", self.client.session)

    def test_signed_out_draft_lasts_an_hour_and_signing_in_ends_the_countdown(self):
        self.post(title="Test draft")
        self.assertEqual(self.client.session.get_expiry_age(), 60 * 60)
        self.client.force_login(member())
        self.assertEqual(self.client.session.get_expiry_age(), settings.SESSION_COOKIE_AGE)
        self.assertContains(self.client.get(reverse("write")), 'value="Test draft"')

    def test_draft_says_it_is_not_shared_yet(self):
        self.assertNotContains(self.client.get(reverse("write")), "isn't shared yet")
        self.post(title="Test draft")
        self.assertContains(self.client.get(reverse("write")), "isn't shared yet")

    def test_start_over_clears_the_draft_and_shares_nothing(self):
        for signed_in in (False, True):
            with self.subTest(signed_in=signed_in):
                self.client.logout()
                self.post(title="Test draft")
                if signed_in:
                    self.client.force_login(member())
                response = self.post(title="", discard="1")
                self.assertRedirects(response, reverse("write"))
                self.assertNotContains(self.client.get(reverse("write")), "Test draft")
                self.assertFalse(Experience.objects.exists())

    def test_only_the_author_can_edit(self):
        author = member()
        mine = experience(author)
        mine.phenomena.set([Phenomenon.named("dosbelief")])
        self.client.force_login(member("someone-else"))
        self.assertEqual(self.client.get(reverse("edit", args=[mine.pk])).status_code, 404)
        self.client.force_login(author)
        self.assertContains(self.client.get(reverse("edit", args=[mine.pk])), "dosbelief")
        self.client.post(
            reverse("edit", args=[mine.pk]),
            {
                "title": "Test fixed",
                "body": "Test.",
                "visibility": "public",
                "phenomena_names": "disbelief",
            },
        )
        mine.refresh_from_db()
        self.assertEqual(mine.title, "Test fixed")
        self.assertEqual([p.slug for p in mine.phenomena.all()], ["disbelief"])

    def test_visitor_saying_me_too_is_asked_to_join_and_comes_back(self):
        shown = experience(member())
        response = self.client.post(reverse("resonate", args=[shown.pk]))
        self.assertEqual(
            response.url, f"{reverse('join')}?next={shown.get_absolute_url().replace('/', '%2F')}"
        )

    def test_first_post_asks_for_consent_once(self):
        self.client.force_login(member(consent=False))
        response = self.client.get(reverse("write"))
        self.assertRedirects(response, f"{reverse('consent')}?next=%2Fwrite%2F")
        self.client.post(reverse("consent"), {"next": reverse("write")})
        self.assertEqual(self.client.get(reverse("write")).status_code, 200)

    def test_visibility_must_be_chosen(self):
        self.assertNotContains(self.client.get(reverse("write")), "checked")
        self.client.force_login(member())
        response = self.post(visibility="")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Experience.objects.exists())

    def test_write_suggests_existing_practices(self):
        experience(member(), practice=Practice.named("Test practice"))

        response = self.client.get(reverse("write"))

        self.assertContains(response, 'list="practices"')
        self.assertContains(response, '<option value="Test practice">')
        self.assertContains(response, '<datalist id="practices">')

    def test_community_practices_are_hidden_from_visitors(self):
        experience(
            member(),
            Experience.Visibility.COMMUNITY,
            practice=Practice.named("Test private practice"),
        )

        response = self.client.get(reverse("write"))
        self.assertNotContains(response, "Test private practice")

        self.client.force_login(member("reader"))
        response = self.client.get(reverse("write"))
        self.assertContains(response, '<option value="Test private practice">')

    def test_edit_suggests_existing_practices(self):
        author = member()
        mine = experience(author)
        experience(author, practice=Practice.named("Test practice"))

        self.client.force_login(author)
        response = self.client.get(reverse("edit", args=[mine.pk]))

        self.assertContains(response, 'list="practices"')
        self.assertContains(response, '<option value="Test practice">')

    def test_tags_are_created_and_reused(self):
        self.client.force_login(member())
        self.post(practice_name="Vipassana", phenomena_names="Light, fear")
        self.post(phenomena_names="light")
        self.assertEqual(Phenomenon.objects.count(), 2)
        self.assertEqual(Phenomenon.objects.get(slug="light").experiences.count(), 2)

    def test_tags_keep_any_language(self):
        self.client.force_login(member())
        self.post(phenomena_names="światło, 光")
        self.assertEqual(
            sorted(Phenomenon.objects.values_list("slug", flat=True)), ["światło", "光"]
        )
        self.assertEqual(self.client.get(reverse("phenomenon", args=["光"])).status_code, 200)

    def test_too_many_tags_are_refused_not_crashed(self):
        self.client.force_login(member())
        response = self.post(phenomena_names=",".join(f"t{i}" for i in range(11)))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Experience.objects.exists())

    def test_response_links_to_its_parent(self):
        author = member()
        parent = experience(author)
        self.client.force_login(author)
        self.client.post(
            reverse("respond", args=[parent.pk]),
            {"title": "Test answer", "body": "Test body.", "visibility": "public"},
        )
        self.assertEqual(parent.responses.get().title, "Test answer")


class StoryDeletionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.author = member()
        cls.story = experience(cls.author)
        cls.edit = reverse("edit", args=[cls.story.pk])
        cls.url = reverse("delete_story", args=[cls.story.pk])

    def setUp(self):
        self.client.force_login(self.author)

    def test_each_story_on_my_page_has_an_edit_link(self):
        other = experience(self.author, title="Test story 2")
        page = self.client.get(reverse("me"))
        for story in (self.story, other):
            edit = reverse("edit", args=[story.pk])
            self.assertContains(page, f'href="{edit}" aria-label="edit {story.title}"')

    def test_deleting_requires_a_csrf_token(self):
        client = self.client_class(enforce_csrf_checks=True)
        client.force_login(self.author)
        self.assertEqual(client.post(self.url, {"confirm": "yes"}).status_code, 403)
        self.assertTrue(Experience.objects.exists())

    def test_only_editing_offers_deletion(self):
        self.assertNotContains(self.client.get(reverse("write")), self.url)
        page = self.client.get(self.edit)
        self.assertContains(page, f'action="{self.url}"')
        self.assertContains(page, 'name="confirm"')
        self.assertContains(page, "30 days")

    def test_deleting_one_story_keeps_the_account_and_answers(self):
        other = experience(self.author, title="Test other")
        answer = experience(member("test-reader"), in_response_to=self.story)

        response = self.client.post(self.url, {"confirm": "yes"})

        self.assertRedirects(response, reverse("me"))
        self.assertEqual(list(self.author.experiences.all()), [other])
        answer.refresh_from_db()
        self.assertIsNone(answer.in_response_to_id)

    def test_the_author_can_still_delete_after_withdrawing_consent(self):
        self.author.withdraw_consent()
        self.assertEqual(self.client.get(self.story.get_absolute_url()).status_code, 404)
        self.assertContains(self.client.get(reverse("me")), f'href="{self.edit}" aria-label="edit')
        self.assertContains(self.client.get(self.edit), self.url)
        self.client.post(self.url, {"confirm": "yes"})
        self.assertFalse(Experience.objects.exists())

    def test_only_the_author_can_delete(self):
        self.client.logout()
        self.assertEqual(self.client.post(self.url, {"confirm": "yes"}).status_code, 404)
        self.client.force_login(member("test-reader"))
        self.assertEqual(self.client.post(self.url, {"confirm": "yes"}).status_code, 404)
        self.assertTrue(Experience.objects.exists())

    def test_deletion_needs_a_post_and_confirmation(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)
        self.assertRedirects(self.client.post(self.url), self.edit)
        self.assertRedirects(self.client.post(self.url, {"confirm": "no"}), self.edit)
        self.assertTrue(Experience.objects.exists())

    @override_settings(ALERT_EMAIL="test-steward@example.com")
    def test_the_deletion_trail_uses_only_the_story_number(self):
        with self.assertLogs("mettakin.deletions") as logs:
            self.client.post(self.url, {"confirm": "yes"})

        number = self.story.pk
        self.assertEqual(logs.output, [f"WARNING:mettakin.deletions:Story {number} deleted"])
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.subject, f"Story {number} deleted")
        self.assertIn(f"reapply_story_deletions {number}", message.body)
        for private in (self.story.title, self.story.body, self.author.username):
            self.assertNotIn(private, message.body)

    @override_settings(ALERT_EMAIL="test-steward@example.com")
    def test_account_deletion_sends_only_the_account_email(self):
        self.client.post(reverse("delete"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].subject, f"Member {self.author.pk} deleted")

    @override_settings(ALERT_EMAIL="test-steward@example.com")
    def test_reapply_story_deletions_after_a_restore(self):
        answer = experience(member("test-reader"), in_response_to=self.story)
        numbers = [str(self.story.pk), "999999"]
        for _ in range(2):
            call_command("reapply_story_deletions", *numbers, stdout=io.StringIO())

        self.assertEqual(Experience.objects.get(), answer)
        self.assertTrue(Member.objects.filter(pk=self.author.pk).exists())
        self.assertEqual(len(mail.outbox), 0)


class ResonanceTests(TestCase):
    def setUp(self):
        self.shown = experience(member())
        self.story_url = self.shown.get_absolute_url()
        self.resonate_url = reverse("resonate", args=[self.shown.pk])

    def test_me_too_control_announces_the_current_state(self):
        self.client.force_login(member("reader"))
        self.assertContains(self.client.get(self.story_url), 'aria-pressed="false"')

        self.client.post(self.resonate_url)
        self.assertContains(self.client.get(self.story_url), 'aria-pressed="true"')

        self.client.post(self.resonate_url)
        self.assertContains(self.client.get(self.story_url), 'aria-pressed="false"')

    def test_pending_me_too_is_applied_once_after_joining(self):
        self.client.post(self.resonate_url)
        self.assertFalse(Resonance.objects.exists())

        response = self.client.post(
            reverse("join"),
            {
                "username": "test-joiner",
                "password1": "a-long-pass-7",
                "password2": "a-long-pass-7",
                "next": self.story_url,
            },
            follow=True,
        )

        self.assertTrue(response.context["resonated"])
        self.assertEqual(response.context["resonance_count"], 1)
        self.assertEqual(self.shown.resonances.get().member.username, "test-joiner")
        self.client.post(self.resonate_url)
        self.assertFalse(self.shown.resonances.exists())
        self.client.get(self.story_url)
        self.assertFalse(self.shown.resonances.exists())

    def test_pending_me_too_does_not_toggle_off_an_existing_one(self):
        reader = member("reader")
        existing = Resonance.objects.create(member=reader, experience=self.shown)
        self.client.post(self.resonate_url)
        self.client.force_login(reader)

        response = self.client.get(self.story_url)

        self.assertTrue(response.context["resonated"])
        self.assertEqual(self.shown.resonances.get(), existing)

    def test_pending_me_too_expires_after_an_hour(self):
        self.client.post(self.resonate_url)
        later = timezone.now() + timedelta(hours=1)
        self.client.force_login(member("reader"))

        with patch("django.utils.timezone.now", return_value=later):
            response = self.client.get(self.story_url)

        self.assertFalse(response.context["resonated"])
        self.assertFalse(self.shown.resonances.exists())
        self.client.get(self.story_url)
        self.assertFalse(self.shown.resonances.exists())

    def test_pending_me_too_is_not_applied_to_another_story(self):
        other = experience(self.shown.author, title="Test experience 2")
        self.client.post(self.resonate_url)
        self.client.force_login(member("reader"))

        self.client.get(other.get_absolute_url())

        self.assertFalse(Resonance.objects.exists())
        self.client.get(self.story_url)
        self.assertEqual(self.shown.resonances.count(), 1)

    def test_pending_me_too_does_not_apply_if_story_becomes_hidden(self):
        self.client.post(self.resonate_url)
        self.shown.author.withdraw_consent()
        self.client.force_login(member("reader"))

        self.assertEqual(self.client.get(self.story_url).status_code, 404)
        self.assertFalse(self.shown.resonances.exists())

    def test_resonating_twice_takes_it_back(self):
        self.client.force_login(member("reader"))
        self.client.post(self.resonate_url)
        self.assertEqual(Resonance.objects.count(), 1)
        self.client.post(self.resonate_url)
        self.assertEqual(Resonance.objects.count(), 0)


class TagPageTests(TestCase):
    def test_practice_page_has_its_own_heading_description_and_invitation(self):
        practice = Practice.named("test Practice")
        experience(member(), practice=practice)
        response = self.client.get(practice.get_absolute_url())
        heading = "Test Practice: what happened when people practiced"
        description = "Read 1 story from people who practiced test Practice."
        link = "?practice=test-practice"
        self.assert_tag_metadata(response, heading, description, "Is this your practice too?", link)

    def test_phenomenon_page_counts_only_stories_the_visitor_can_read(self):
        phenomenon = Phenomenon.named("test Phenomenon")
        author = member()
        public = experience(author)
        community = experience(author, Experience.Visibility.COMMUNITY)
        for story in (public, community):
            story.phenomena.add(phenomenon)
        url = phenomenon.get_absolute_url()
        heading = "Test Phenomenon in meditation"
        invitation = "Did this happen to you?"
        self.assert_tag_metadata(
            self.client.get(url),
            heading,
            "Read 1 story about test Phenomenon in meditation.",
            invitation,
            "?phenomenon=test-phenomenon",
        )
        self.client.force_login(member("reader"))
        self.assert_tag_metadata(
            self.client.get(url),
            heading,
            "Read 2 stories about test Phenomenon in meditation.",
            invitation,
            "?phenomenon=test-phenomenon",
        )

    def assert_tag_metadata(self, response, heading, description, invitation, query):
        self.assertContains(response, f"<h1>{heading}</h1>", html=True)
        self.assertContains(response, "<h1", count=1)
        self.assertContains(response, f"<title>{heading} · Mettakin</title>", html=True)
        self.assertContains(
            response, f'<meta name="description" content="{description}">', html=True
        )
        self.assertContains(response, f'<meta property="og:title" content="{heading}">', html=True)
        self.assertContains(
            response, f'<meta property="og:description" content="{description}">', html=True
        )
        self.assertContains(
            response, f'<a href="{reverse("write")}{query}">{invitation}</a>', html=True
        )

    def test_tag_seen_only_in_community_posts_is_hidden_from_visitors(self):
        shown = experience(member(), Experience.Visibility.COMMUNITY)
        shown.phenomena.set([Phenomenon.named("Test phenomenon")])
        url = reverse("phenomenon", args=["test-phenomenon"])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertNotContains(self.client.get(reverse("home")), "Test phenomenon")
        self.client.force_login(member("reader"))
        self.assertContains(self.client.get(url), "Test phenomenon")


class ListedExperienceOrderingTests(TestCase):
    def setUp(self):
        self.author = member()
        self.practice = Practice.named("Test practice")
        self.phenomenon = Phenomenon.named("Test phenomenon")
        self.parent = experience(self.author, title="Test parent")
        self.first = experience(
            self.author, practice=self.practice, in_response_to=self.parent, title="Test one"
        )
        self.second = experience(
            self.author, practice=self.practice, in_response_to=self.parent, title="Test two"
        )
        for entry in (self.first, self.second):
            entry.phenomena.add(self.phenomenon)

        # Creation order and timestamp order differ.
        Experience.objects.filter(pk=self.first.pk).update(
            created_at=self.second.created_at + timedelta(seconds=1)
        )

    def test_tag_pages_show_newest_first(self):
        for tag in (self.practice, self.phenomenon):
            with self.subTest(tag=tag):
                response = self.client.get(tag.get_absolute_url())
                self.assertEqual(list(response.context["experiences"]), [self.first, self.second])

    def test_answers_show_newest_first(self):
        response = self.client.get(self.parent.get_absolute_url())
        self.assertEqual(list(response.context["responses"]), [self.first, self.second])

    def test_same_timestamp_shows_higher_id_first(self):
        Experience.objects.filter(pk=self.first.pk).update(created_at=self.second.created_at)
        response = self.client.get(self.practice.get_absolute_url())
        self.assertEqual(list(response.context["experiences"]), [self.second, self.first])


class HomePageTests(TestCase):
    def test_home_page_is_paginated(self):
        author = member()

        for i in range(51):
            experience(author, title=f"Test experience {i}")

        response = self.client.get(reverse("home"))

        self.assertEqual(response.status_code, 200)

        # The home page should show only 50 experiences per page.
        for i in range(1, 51):
            self.assertContains(response, f"Test experience {i}")

        self.assertNotContains(response, "Test experience 0")

    def test_second_page_contains_remaining_experiences(self):
        author = member()

        for i in range(51):
            experience(author, title=f"Test experience {i}")

        response = self.client.get(reverse("home"), {"page": 2})

        self.assertEqual(response.status_code, 200)

        self.assertContains(response, "Test experience 0")

        for i in range(1, 51):
            self.assertNotContains(response, f"Test experience {i}")

    def test_home_page_orders_experiences_newest_first(self):
        author = member()

        experience(author, title="Test experience A")
        experience(author, title="Test experience B")
        experience(author, title="Test experience C")

        response = self.client.get(reverse("home"))

        content = response.content.decode()

        self.assertLess(
            content.index("Test experience C"),
            content.index("Test experience B"),
        )
        self.assertLess(
            content.index("Test experience B"),
            content.index("Test experience A"),
        )


class ShareImageTests(TestCase):
    def address(self, story):
        return reverse("share_image", args=[story.pk])

    def test_a_public_story_points_to_its_own_picture(self):
        story = experience(member(), title="Test zażółć 测试 тест")
        address = f"http://testserver{self.address(story)}"
        page = self.client.get(story.get_absolute_url())
        self.assertContains(page, f'property="og:image" content="{address}"', count=1)
        self.assertNotContains(page, "og.png")
        image = self.client.get(address)
        self.assertEqual(image.headers["Content-Type"], "image/png")
        self.assertTrue(image.content.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertEqual(struct.unpack(">II", image.content[16:24]), (1200, 630))

    def test_no_picture_for_what_a_visitor_cannot_read(self):
        reader, withdrawn = member("test-reader"), member("test-withdrawn")
        stories = {
            "community": experience(reader, Experience.Visibility.COMMUNITY),
            "hidden": experience(reader, hidden_reason="Test reason."),
            "withdrawn": experience(withdrawn),
        }
        withdrawn.withdraw_consent()
        for who in ("visitor", "member"):
            for why, story in stories.items():
                with self.subTest(who=who, why=why):
                    self.assertEqual(self.client.get(self.address(story)).status_code, 404)
            self.client.force_login(reader)
        page = self.client.get(stories["community"].get_absolute_url())
        self.assertContains(page, "og.png")
        self.assertNotContains(page, "/share-image/")

    def test_scripts_we_would_draw_wrong_get_the_general_picture(self):
        writer = member()
        for title in ("שלום", "سلام", "ध्यान"):
            with self.subTest(title=title):
                story = experience(writer, title=title)
                self.assertContains(self.client.get(story.get_absolute_url()), "og.png")
                self.assertEqual(self.client.get(self.address(story)).status_code, 404)

    def test_different_titles_and_names_give_different_pictures(self):
        pictures = {draw("Test 1", "test-a"), draw("Test 2", "test-a"), draw("Test 1", "test-b")}
        self.assertEqual(len(pictures), 3)

    def test_the_longest_text_stays_inside_the_frame(self):
        for title in ("Test " * 24, "W" * 120, "测" * 120, "W " * 60):
            with self.subTest(title=title[:5]):
                canvas = Canvas(title + "…")
                size, height, lines = canvas.fit_title(title)
                widest = max(canvas.cells(line) for line in lines) * 8 * size
                self.assertLessEqual(LEFT + widest, WIDTH - LEFT)
                self.assertLessEqual(len(lines) * height, 175)
        # A name that's too long is cut, so more of it changes nothing.
        self.assertEqual(draw("Test", "w" * 70), draw("Test", "w" * 150))

    def test_an_ai_is_labeled(self):
        ai = member("test-ai", kind=Member.Kind.FREE_AI)
        with patch("experiences.views.draw", return_value=b"") as drawn:
            self.client.get(self.address(experience(ai, title="Test")))
        drawn.assert_called_once_with("Test", "test-ai (Free AI)")


class SearchEngineTests(TestCase):
    def test_sitemap_lists_public_stories_and_pages(self):
        story = experience(member())
        response = self.client.get("/sitemap.xml", secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "<priority>")
        self.assertNotContains(response, "<changefreq>")
        urls = ElementTree.fromstring(response.content)
        self.assertCountEqual(
            [(url.findtext("{*}loc"), url.findtext("{*}lastmod")) for url in urls],
            [
                (
                    f"https://testserver{story.get_absolute_url()}",
                    story.created_at.date().isoformat(),
                ),
                ("https://testserver/", None),
                ("https://testserver/ideas/", None),
                ("https://testserver/write/", None),
            ],
        )

    def test_sitemap_never_lists_stories_a_visitor_cannot_read(self):
        author, withdrawn = member(), member("test-withdrawn")
        community = experience(author, Experience.Visibility.COMMUNITY)
        hidden = experience(author, hidden_reason="Test reason.")
        story = experience(withdrawn)
        withdrawn.withdraw_consent()

        for reader in (None, author):
            if reader:
                self.client.force_login(reader)
            response = self.client.get(reverse("sitemap"))
            for private in (community, hidden, story):
                with self.subTest(reader=reader, story=private.pk):
                    self.assertNotContains(response, private.get_absolute_url())

    def test_home_page_says_what_it_is(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, "<title>Meditation experiences, in people's own words")
        self.assertContains(response, "<h1", count=1)

    def test_answer_forms_stay_out_of_search_results(self):
        noindex = '<meta name="robots" content="noindex">'
        shown = experience(member())
        respond = self.client.get(reverse("respond", args=[shown.pk]))
        self.assertContains(respond, noindex, html=True)
        for url in (reverse("home"), reverse("write"), shown.get_absolute_url()):
            with self.subTest(url=url):
                self.assertNotContains(self.client.get(url), "noindex")


class FeedTests(TestCase):
    def items(self):
        response = self.client.get("/feed/", secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Content-Type"], "application/rss+xml; charset=utf-8")
        feed = ElementTree.fromstring(response.content)
        self.assertEqual(feed.tag, "rss")
        return feed.findall("./channel/item")

    def test_feed_has_plain_text_excerpt_and_stable_story_number(self):
        author = member()
        body = "Test <tag> & " + "x" * 210
        story = experience(author, title="Test <title> &", body=body)

        (item,) = self.items()
        self.assertEqual(item.findtext("title"), escape(story.title))
        self.assertEqual(item.findtext("description"), escape(body[:199] + "…"))
        self.assertEqual(item.findtext("link"), f"https://testserver{story.get_absolute_url()}")
        self.assertEqual(
            item.findtext("{http://purl.org/dc/elements/1.1/}creator"), author.username
        )
        self.assertEqual(
            parsedate_to_datetime(item.findtext("pubDate")), story.created_at.replace(microsecond=0)
        )
        self.assertEqual(item.findtext("guid"), str(story.pk))
        self.assertEqual(item.find("guid").get("isPermaLink"), "false")

        story.title = "Test new title"
        story.save(update_fields=["title"])
        (changed,) = self.items()
        self.assertEqual(changed.findtext("guid"), str(story.pk))
        self.assertEqual(changed.findtext("link"), f"https://testserver{story.get_absolute_url()}")
        self.assertEqual(changed.findtext("title"), story.title)

    def test_feed_omits_non_xml_characters_from_title(self):
        experience(member(), title="Test\x0b <title> & \ufffe")

        (item,) = self.items()
        self.assertEqual(item.findtext("title"), escape("Test <title> & "))

    def test_feed_omits_non_xml_characters_from_excerpt(self):
        experience(member(), body="Test\x0b <body> &\n\tcontinued\uffff")

        (item,) = self.items()
        self.assertEqual(item.findtext("description"), escape("Test <body> &\n\tcontinued"))

    def test_feed_only_marks_an_excerpt_when_it_is_cut(self):
        author = member()
        for length in (10, 200, 201):
            with self.subTest(length=length):
                story = experience(author, body="x" * length)
                item = self.items()[0]
                expected = "x" * length if length <= 200 else "x" * 199 + "…"
                self.assertEqual(item.findtext("guid"), str(story.pk))
                self.assertEqual(item.findtext("description"), expected)

    def test_feed_is_public_even_when_a_member_reads_it(self):
        author, withdrawn = member(), member("test-withdrawn")
        visible = experience(author, title="Test public")
        experience(author, Experience.Visibility.COMMUNITY, title="Test community")
        experience(author, title="Test hidden", hidden_reason="Test reason.")
        removed = experience(withdrawn, title="Test withdrawn")

        self.assertCountEqual(
            [item.findtext("guid") for item in self.items()], [str(visible.pk), str(removed.pk)]
        )
        withdrawn.withdraw_consent()

        for reader in (None, author):
            if reader:
                self.client.force_login(reader)
            with self.subTest(reader=reader):
                self.assertEqual(
                    [item.findtext("guid") for item in self.items()], [str(visible.pk)]
                )

    def test_feed_limits_the_list_to_fifty_newest_public_stories(self):
        author = member()
        stories = [experience(author, title=f"Test story {index}") for index in range(51)]
        experience(author, Experience.Visibility.COMMUNITY, title="Test community")
        self.assertEqual(
            [item.findtext("guid") for item in self.items()],
            [str(story.pk) for story in reversed(stories[1:])],
        )

    def test_feed_is_discoverable(self):
        response = self.client.get(reverse("home"))
        self.assertContains(
            response, '<link rel="alternate" type="application/rss+xml" href="/feed/">', html=True
        )
        self.assertContains(self.client.get("/llms.txt"), "https://mettakin.com/feed/")


class CanonicalURLTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        author = member()
        for i in range(51):
            cls.story = experience(author, title=f"Test experience {i}")

    def assert_canonical(self, response, path):
        url = f"http://testserver{path}"
        self.assertContains(response, f'<link rel="canonical" href="{url}">', count=1, html=True)
        self.assertContains(
            response, f'<meta property="og:url" content="{url}">', count=1, html=True
        )

    def test_canonical_ignores_sort(self):
        self.assert_canonical(self.client.get("/?sort=top"), "/")

    def test_canonical_keeps_second_page(self):
        self.assert_canonical(self.client.get("/?page=2&sort=top"), "/?page=2")

    def test_canonical_omits_first_page(self):
        self.assert_canonical(self.client.get("/?page=1"), "/")

    def test_canonical_uses_actual_page_number(self):
        self.assert_canonical(self.client.get("/?page=99"), "/?page=2")

    def test_story_canonical_ignores_tracking_parameters(self):
        path = self.story.get_absolute_url()
        self.assert_canonical(self.client.get(f"{path}?utm_source=x"), path)


class WriteFromTagPageTests(TestCase):
    def setUp(self):
        self.member = Member.objects.create_user("test-linker")
        self.member.give_consent()
        self.story("public", "test-practice", "test-light")

    def story(self, visibility, practice, phenomenon):
        story = Experience.objects.create(
            author=self.member,
            title="Test",
            body="Test.",
            visibility=visibility,
            practice=Practice.named(practice),
        )
        story.phenomena.set(Phenomenon.from_names([phenomenon]))

    def initial(self, query):
        return self.client.get(reverse("write") + query).context["form"].initial

    def test_tag_pages_link_to_a_filled_in_form(self):
        for kind, slug, field in (
            ("practice", "test-practice", "practice_name"),
            ("phenomenon", "test-light", "phenomena_names"),
        ):
            query = f"?{kind}={slug}"
            page = self.client.get(reverse(kind, args=[slug]))
            self.assertContains(page, reverse("write") + query)
            self.assertEqual(self.initial(query), {field: slug})

    def test_members_only_tag_stays_hidden_from_visitors(self):
        self.story("community", "test-secret", "test-hidden")
        self.assertEqual(self.initial("?practice=test-secret"), {})
        self.assertEqual(self.initial("?phenomenon=test-hidden"), {})

    def test_waiting_draft_wins_over_the_link(self):
        self.client.post(
            reverse("write"),
            {"title": "Test draft", "body": "Test.", "visibility": "public"},
        )
        self.assertEqual(self.initial("?practice=test-practice")["title"], "Test draft")
        self.assertEqual(self.initial("?practice=test-practice")["practice_name"], "")

    def test_consent_keeps_the_whole_address(self):
        self.client.force_login(Member.objects.create_user("test-newcomer"))
        address = reverse("write") + "?practice=test-practice"
        response = self.client.get(address)
        self.assertEqual(response.url, reverse("consent") + "?" + urlencode({"next": address}))
