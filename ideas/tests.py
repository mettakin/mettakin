from datetime import UTC, datetime
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse

from experiences.tests import member

from .models import Comment, Idea, Vote


class IdeaTests(TestCase):
    def test_proposing_needs_an_account_and_counts_your_vote(self):
        self.assertEqual(self.client.get(reverse("propose")).status_code, 302)
        self.client.force_login(member())
        self.client.post(reverse("propose"), {"title": "Test idea", "body": "Test body."})
        self.assertEqual(Vote.objects.get().idea.title, "Test idea")

    def test_most_wanted_ideas_come_first(self):
        author = member()
        quiet = Idea.objects.create(author=author, title="Test quiet", body="Test.")
        wanted = Idea.objects.create(author=author, title="Test wanted", body="Test.")
        Vote.objects.create(member=author, idea=wanted)
        self.assertEqual(list(Idea.objects.ranked()), [wanted, quiet])

    def test_finished_ideas_leave_the_live_list(self):
        author = member()
        live = Idea.objects.create(author=author, title="Test live", body="Test.")
        shipped = Idea.objects.create(
            author=author, title="Test shipped", body="Test.", status=Idea.Status.SHIPPED
        )
        page = self.client.get(reverse("ideas"))
        self.assertEqual(list(page.context["ideas"]), [live])
        self.assertEqual(list(page.context["done"]), [shipped])

    def test_voting_twice_takes_it_back(self):
        shown = Idea.objects.create(author=member(), title="Test", body="Test.")
        self.client.force_login(member("voter"))
        url = reverse("vote", args=[shown.pk])
        self.client.post(url)
        self.assertEqual(shown.votes.count(), 1)
        self.client.post(url)
        self.assertEqual(shown.votes.count(), 0)

    def test_vote_controls_announce_the_current_state(self):
        idea = Idea.objects.create(author=member(), title="Test vote", body="Test.")
        self.client.force_login(member("voter"))
        list_url = reverse("ideas")
        detail_url = idea.get_absolute_url()
        self.assertContains(self.client.get(list_url), 'aria-label="I want this, 0 votes"')
        self.assertContains(self.client.get(list_url), 'aria-pressed="false"')
        self.assertContains(self.client.get(detail_url), 'aria-pressed="false"')

        self.client.post(reverse("vote", args=[idea.pk]))
        self.assertContains(self.client.get(list_url), 'aria-label="I want this, 1 vote"')
        self.assertContains(self.client.get(list_url), 'aria-pressed="true"')
        self.assertContains(self.client.get(detail_url), 'aria-pressed="true"')

    def test_voting_from_the_list_comes_back_to_the_list(self):
        shown = Idea.objects.create(author=member(), title="Test", body="Test.")
        url = reverse("vote", args=[shown.pk])
        signed_out = self.client.post(url, {"next": reverse("ideas")})
        self.assertRedirects(signed_out, f"{reverse('login')}?next={reverse('ideas')}")
        self.client.force_login(member("voter"))
        self.assertRedirects(self.client.post(url, {"next": reverse("ideas")}), reverse("ideas"))

    def test_each_idea_describes_itself_to_search_engines(self):
        shown = Idea.objects.create(author=member(), title="Test", body="Test body.")
        response = self.client.get(shown.get_absolute_url())
        self.assertContains(response, '<meta name="description" content="Test body.">', html=True)

    def test_visitors_read_but_members_talk(self):
        shown = Idea.objects.create(author=member(), title="Test", body="Test.")
        response = self.client.post(shown.get_absolute_url(), {"body": "Test comment."})
        self.assertRedirects(response, f"{reverse('login')}?next={shown.get_absolute_url()}")
        self.client.force_login(member("talker"))
        self.client.post(shown.get_absolute_url(), {"body": "Test comment."})
        self.assertContains(self.client.get(shown.get_absolute_url()), "Test comment.")


class IdeaDateTests(TestCase):
    def setUp(self):
        author = member()
        self.idea = Idea.objects.create(author=author, title="Test idea 1", body="Test.")
        Idea.objects.create(
            author=author, title="Test idea 2", body="Test.", status=Idea.Status.SHIPPED
        )
        Comment.objects.create(author=author, idea=self.idea, body="Test comment 1")
        # A date passed to create() is ignored: auto_now_add always uses the clock.
        Idea.objects.update(created_at=datetime(2026, 10, 2, 12, tzinfo=UTC))
        Comment.objects.update(created_at=datetime(2026, 10, 3, 12, tzinfo=UTC))

    def test_an_idea_page_shows_its_date_and_that_of_each_comment(self):
        page = self.client.get(self.idea.get_absolute_url())
        self.assertContains(page, '<time datetime="2026-10-02">2 October 2026</time>')
        self.assertContains(page, '<time datetime="2026-10-03">3 October 2026</time>')

    def test_live_and_finished_ideas_show_the_age_with_the_date_inside(self):
        december = datetime(2026, 12, 10, 12, tzinfo=UTC)
        with patch("django.utils.timezone.now", return_value=december):
            page = self.client.get(reverse("ideas"))
        self.assertContains(page, '<time datetime="2026-10-02">2mo</time>', count=2)
