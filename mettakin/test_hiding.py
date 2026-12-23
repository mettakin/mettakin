import json
import re

from django.test import TestCase
from django.urls import reverse

from experiences.models import Experience, Phenomenon, Practice
from experiences.tests import experience, member
from ideas.models import Comment, Idea

REASON = "Test reason: it names a real person."
FORM_TOKEN = re.compile(r'name="csrfmiddlewaretoken" value="\w+"')


class HiddenPostTests(TestCase):
    def setUp(self):
        self.writer = member("writer")
        self.reader = member("reader")
        self.practice = Practice.named("Test practice")
        self.story = experience(self.reader, title="Test public", practice=self.practice)
        self.idea = Idea.objects.create(author=self.reader, title="Test idea", body="Test.")

    def post_hidden(self):
        """A hidden story, idea and comment, each tied to something everyone can see."""
        self.hidden = experience(
            self.writer,
            title="Test hidden",
            practice=self.practice,
            in_response_to=self.story,
            hidden_reason=REASON,
        )
        self.hidden.phenomena.add(Phenomenon.named("Only here"))
        self.hidden_idea = Idea.objects.create(
            author=self.writer, title="Test hidden idea", body="Test.", hidden_reason=REASON
        )
        self.hidden_comment = Comment.objects.create(
            idea=self.idea, author=self.writer, body="Test hidden comment", hidden_reason=REASON
        )

    def mcp(self, tool, **arguments):
        body = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": tool, "arguments": arguments},
        }
        response = self.client.post("/mcp", json.dumps(body), content_type="application/json")
        return response.json()["result"]

    def everything(self):
        """What the site shows right now, page by page."""
        pages = [
            reverse("home"),
            f"{reverse('home')}?sort=top",
            self.story.get_absolute_url(),
            self.practice.get_absolute_url(),
            reverse("write"),
            reverse("ideas"),
            self.idea.get_absolute_url(),
        ]
        seen = {url: FORM_TOKEN.sub("", self.client.get(url).content.decode()) for url in pages}
        seen["search"] = self.mcp("search_experiences")
        seen["story"] = self.mcp("get_experience", id=self.story.pk)
        seen["topics"] = self.mcp("list_topics")
        return seen

    def test_for_everyone_else_the_site_looks_as_if_hidden_posts_never_existed(self):
        before = {"visitor": self.everything()}
        self.client.force_login(self.reader)
        before["member"] = self.everything()
        self.post_hidden()
        after = {"member": self.everything()}
        self.client.logout()
        after["visitor"] = self.everything()
        for who, pages in before.items():
            for page, content in pages.items():
                with self.subTest(who=who, page=page):
                    self.assertEqual(after[who][page], content)

    def test_its_own_addresses_are_not_found(self):
        self.post_hidden()
        for visitor in (None, self.reader):
            if visitor:
                self.client.force_login(visitor)
            for url in (
                self.hidden.get_absolute_url(),
                reverse("respond", args=[self.hidden.pk]),
                self.hidden_idea.get_absolute_url(),
                Phenomenon.objects.get().get_absolute_url(),
            ):
                with self.subTest(url=url, visitor=visitor):
                    self.assertEqual(self.client.get(url).status_code, 404)
            for name, post in (("resonate", self.hidden), ("vote", self.hidden_idea)):
                with self.subTest(name=name, visitor=visitor):
                    response = self.client.post(reverse(name, args=[post.pk]))
                    self.assertEqual(response.status_code, 404)
        self.assertTrue(self.mcp("get_experience", id=self.hidden.pk)["isError"])

    def test_its_writer_sees_it_with_the_reason(self):
        self.post_hidden()
        self.client.force_login(self.writer)
        for url in (
            self.hidden.get_absolute_url(),
            self.hidden_idea.get_absolute_url(),
            self.idea.get_absolute_url(),
        ):
            with self.subTest(url=url):
                self.assertContains(self.client.get(url), REASON, count=1)
        self.assertContains(self.client.get(reverse("me")), "Test hidden")
        export = json.loads(self.client.get(reverse("export")).content)
        self.assertEqual(export["experiences"][0]["hidden_reason"], REASON)

    def test_editing_does_not_bring_it_back(self):
        self.post_hidden()
        self.client.force_login(self.writer)
        words = {"title": "Test edited", "body": "Test.", "visibility": "public"}
        self.client.post(reverse("edit", args=[self.hidden.pk]), words)
        self.hidden.refresh_from_db()
        self.assertEqual((self.hidden.title, self.hidden.hidden_reason), ("Test edited", REASON))
        self.client.logout()
        self.assertNotContains(self.client.get(reverse("home")), "Test edited")


class MessageTests(TestCase):
    DOT, OPEN, CLOSED = "has-dot", "a message for you</strong>", "hidden posts</strong>"

    def setUp(self):
        self.writer = member("writer", thanked=True)  # Their first story is long ago.
        self.idea = Idea.objects.create(author=member("reader"), title="Test idea", body="Test.")
        self.client.force_login(self.writer)

    def assert_dot(self, shown):
        response = self.client.get(reverse("home"))
        (self.assertContains if shown else self.assertNotContains)(response, self.DOT)
        (self.assertContains if shown else self.assertNotContains)(response, "a message for you")

    def test_no_dot_and_no_box_while_nothing_is_hidden(self):
        experience(self.writer)
        self.assert_dot(False)
        self.assertNotContains(self.client.get(reverse("me")), 'class="panel message"')

    def test_a_hidden_post_of_each_kind_shows_a_dot_until_they_read_why(self):
        posts = {
            "story": experience(self.writer, title="Test mine"),
            "idea": Idea.objects.create(author=self.writer, title="Test mine", body="Test."),
            "comment": Comment.objects.create(
                idea=self.idea, author=self.writer, body="Test mine <b>"
            ),
        }
        for kind, post in posts.items():
            with self.subTest(kind=kind):
                post.hidden_reason = f"Test reason for the {kind}."
                post.save()
                self.assert_dot(True)
                page = self.client.get(reverse("me"))
                self.assertContains(page, f"We hid your {kind}")
                self.assertContains(page, post.hidden_reason)
                self.assertContains(page, self.OPEN)
                self.assertNotContains(page, self.DOT)
                self.assert_dot(False)
                again = self.client.get(reverse("me"))
                self.assertContains(again, self.CLOSED)
                self.assertContains(again, post.hidden_reason)
        self.assertContains(again, "Test mine &lt;b&gt;")
        self.assertContains(again, "hello@mettakin.com", count=2)  # The link and its text, once.

    def test_nobody_else_gets_a_dot(self):
        experience(self.writer, hidden_reason=REASON)
        self.client.force_login(member("someone"))
        self.assert_dot(False)
        self.assertNotContains(self.client.get(reverse("me")), REASON)

    def test_a_reworded_reason_brings_no_new_dot_and_hiding_again_does(self):
        story = experience(self.writer, hidden_reason=REASON)
        self.client.get(reverse("me"))
        for reason, dot in (("Test reason, said better.", False), ("", False), (REASON, True)):
            with self.subTest(reason=reason):
                story.hidden_reason = reason
                story.save()
                self.assert_dot(dot)

    def test_a_post_brought_back_before_they_looked_takes_the_dot_with_it(self):
        story = experience(self.writer, hidden_reason=REASON)
        story.hidden_reason = ""
        story.save()
        self.assert_dot(False)
        self.assertNotContains(self.client.get(reverse("me")), 'class="panel message"')

    def test_a_comment_never_gives_away_an_idea_hidden_after_it(self):
        Comment.objects.create(
            idea=self.idea, author=self.writer, body="Test mine", hidden_reason=REASON
        )
        self.idea.title, self.idea.hidden_reason = "Test secret", "Test other reason."
        self.idea.save()
        page = self.client.get(reverse("me"))
        self.assertContains(page, "Test mine")
        self.assertNotContains(page, "Test secret")
        self.assertNotContains(page, "Test other reason.")
        self.assertNotContains(page, self.idea.get_absolute_url())


class StewardTests(TestCase):
    def test_the_steward_hides_a_story_with_a_reason_and_brings_it_back(self):
        story = experience(member("writer"))
        self.client.force_login(member("test-steward", is_staff=True, is_superuser=True))
        url = reverse("admin:experiences_experience_change", args=[story.pk])
        form = {
            "author": story.author_id,
            "title": story.title,
            "body": story.body,
            "visibility": story.visibility,
        }
        for reason, hidden in ((REASON, True), ("", False)):
            with self.subTest(reason=reason):
                response = self.client.post(url, form | {"hidden_reason": reason})
                self.assertEqual(response.status_code, 302)
                story.refresh_from_db()
                self.assertEqual(story.hidden_reason, reason)
                self.assertEqual(bool(story.hidden_at), hidden)

    def test_the_date_stays_when_the_reason_is_reworded(self):
        story = experience(member("writer"), hidden_reason=REASON)
        since = story.hidden_at
        story.hidden_reason = "Test reason, said better."
        story.save()
        self.assertEqual(Experience.objects.get().hidden_at, since)
