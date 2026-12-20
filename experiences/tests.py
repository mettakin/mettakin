from datetime import timedelta
from unittest.mock import patch

from django.conf import settings
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from members.models import Member

from .models import Experience, Phenomenon, Practice, Resonance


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


class ResonanceTests(TestCase):
    def setUp(self):
        self.shown = experience(member())
        self.story_url = self.shown.get_absolute_url()
        self.resonate_url = reverse("resonate", args=[self.shown.pk])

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


class MembersOnlyNonInterferenceTests(TestCase):
    def test_members_only_stories_do_not_change_any_signed_out_page(self):
        import re

        from ideas.models import Idea

        author = member("public-author")
        other = member("community-author")

        shared_practice = Practice.named("Sitting quietly")
        shared_phenomenon = Phenomenon.named("Warmth")

        first = experience(
            author,
            title="Public first story",
            body="First public body.",
            practice=shared_practice,
        )
        first.phenomena.add(shared_phenomenon)

        second = experience(
            author,
            title="Public second story",
            body="Second public body.",
        )

        idea = Idea.objects.create(
            author=author,
            title="Public idea",
            body="An idea visible to everyone.",
        )

        pages = [
            reverse("home"),
            first.get_absolute_url(),
            second.get_absolute_url(),
            shared_practice.get_absolute_url(),
            shared_phenomenon.get_absolute_url(),
            reverse("ideas"),
            reverse("idea", args=[idea.pk]),
            "/llms.txt",
            "/robots.txt",
        ]

        csrf_re = re.compile(rb'name="csrfmiddlewaretoken" value="[^"]+"')

        def snapshot(url):
            resp = self.client.get(url)
            body = csrf_re.sub(b'name="csrfmiddlewaretoken" value="CSRF"', resp.content)
            return (resp.status_code, body)

        before = {url: snapshot(url) for url in pages}

        # Add members-only stories by another member:
        # 1) an answer to the first public story sharing its practice and
        #    phenomenon, plus a new phenomenon of its own;
        # 2) a hidden story that the second public story responds to.
        hidden_phenomenon = Phenomenon.named("Secret shimmer")
        hidden_reply = experience(
            other,
            visibility=Experience.Visibility.COMMUNITY,
            title="Hidden members-only reply",
            body="Only members should ever see this reply.",
            practice=shared_practice,
            in_response_to=first,
        )
        hidden_reply.phenomena.add(shared_phenomenon, hidden_phenomenon)

        hidden_parent = experience(
            other,
            visibility=Experience.Visibility.COMMUNITY,
            title="Hidden members-only parent",
            body="Only members should ever see this parent.",
        )
        second.in_response_to = hidden_parent
        second.save(update_fields=["in_response_to"])

        for url in pages:
            with self.subTest(url=url):
                self.assertEqual(
                    snapshot(url),
                    before[url],
                    f"Signed-out response for {url} changed after adding members-only stories",
                )

        # A phenomenon used only by hidden stories must not leak them either.
        phen_resp = self.client.get(hidden_phenomenon.get_absolute_url())
        self.assertNotContains(
            phen_resp, "Hidden members-only reply", status_code=phen_resp.status_code
        )
