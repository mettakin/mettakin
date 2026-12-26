import re

from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import include, path, reverse

from experiences.models import Experience
from members.models import Member

SECRET_TITLE = "Test secret title"
SECRET_BODY = "Test secret body"


def failing_view(request, pk, slug):
    experience = Experience.objects.get(pk=pk)  # A members-only experience, held in locals.
    raise ValueError(f"Could not save {experience.body}")


urlpatterns = [
    path("fail/<int:pk>/<str:slug>/", failing_view, name="fail"),
    path("", include("mettakin.urls")),
]


@override_settings(ROOT_URLCONF="mettakin.tests", ALERT_EMAIL="test-steward@example.com")
class AlertTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client.raise_request_exception = False
        author = Member.objects.create_user(
            "test-author", email="test-author@example.com", password="test-password-123"
        )
        self.experience = Experience.objects.create(
            author=author, title=SECRET_TITLE, body=SECRET_BODY, visibility="community"
        )
        self.client.force_login(author)
        mail.outbox.clear()

    def fail(self):
        return self.client.post(
            f"/fail/{self.experience.pk}/test-secret-title/?q=test-query",
            {"note": "test-posted"},
            HTTP_REFERER="https://example.com/test-referer",
        )

    def test_error_email_names_the_error_and_view(self):
        self.assertEqual(self.fail().status_code, 500)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].subject, "Server error: ValueError in fail")
        self.assertIn("in failing_view", mail.outbox[0].body)

    def test_error_email_carries_no_member_content(self):
        self.fail()
        email = mail.outbox[0]
        text = email.subject + email.body + "".join(str(a) for a in email.attachments)
        for secret in [
            SECRET_BODY,
            SECRET_TITLE,
            "test-secret-title",
            "test-author",
            "test-query",
            "test-posted",
            "test-referer",
            "sessionid",
        ]:
            self.assertNotIn(secret, text)

    def test_repeated_errors_send_one_email(self):
        for _ in range(10):
            self.fail()
        self.assertEqual(len(mail.outbox), 1)

    def test_missing_pages_send_nothing(self):
        self.client.get("/no-such-page/")
        self.assertEqual(mail.outbox, [])

    def test_unknown_hosts_send_nothing(self):
        self.client.get("/", HTTP_HOST="test-attacker.example")
        self.assertEqual(mail.outbox, [])

    @override_settings(ALERT_EMAIL="")
    def test_no_email_when_alerts_are_off(self):
        self.assertEqual(self.fail().status_code, 500)
        self.assertEqual(mail.outbox, [])


class HomeTests(TestCase):
    def test_skip_link_targets_main_content(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, '<a class="skip-link" href="#content">Skip to content</a>')
        self.assertContains(response, '<main class="main" id="content" tabindex="-1">', count=1)

    def test_home_shows_mettakin(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Mettakin")

    def test_no_content_from_other_origins(self):
        response = self.client.get(reverse("home"))
        self.assertEqual(response.headers["Content-Security-Policy"], "default-src 'self'")

    def test_shared_links_get_a_preview_image(self):
        response = self.client.get(reverse("home"))
        self.assertContains(
            response, 'property="og:image" content="http://testserver/static/og.png"'
        )

    def test_llms_txt_points_ais_to_agents_md(self):
        response = self.client.get("/llms.txt")
        self.assertEqual(response["Content-Type"], "text/plain")
        self.assertContains(response, "AGENTS.md")

    def test_robots_txt(self):
        response = self.client.get("/robots.txt")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Content-Type"], "text/plain")
        self.assertContains(response, "User-agent: *")
        self.assertContains(response, "Disallow: /admin/")
        self.assertContains(response, "Disallow: /me/")
        self.assertContains(response, "Sitemap: https://mettakin.com/sitemap.xml")


class FormPageHeadingTests(TestCase):
    def setUp(self):
        self.member = Member.objects.create_user("heading-tester", password="test-password-123")
        self.member.give_consent()
        self.experience = Experience.objects.create(
            author=self.member,
            title="A quiet morning sit",
            body="Breath settled after ten minutes.",
            visibility="public",
        )

    def assert_single_h1(self, url, expected_text):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200, url)
        html = response.content.decode()
        self.assertEqual(len(re.findall(r"<h1\b", html)), 1, url)
        self.assertContains(response, f"<h1>{expected_text}</h1>", count=1)

    def test_signed_out_form_pages_have_one_h1(self):
        for url, heading in [
            (reverse("login"), "sign in"),
            (reverse("join"), "join"),
            (reverse("write"), "tell your story"),
            (reverse("respond", args=[self.experience.pk]), "tell your story"),
        ]:
            with self.subTest(url=url):
                self.assert_single_h1(url, heading)

    def test_signed_in_form_and_member_pages_have_one_h1(self):
        self.client.force_login(self.member)
        for url, heading in [
            (reverse("consent"), "before your first post"),
            (reverse("password_change"), "change password"),
            (reverse("me"), "your experiences"),
            (reverse("write"), "tell your story"),
            (reverse("edit", args=[self.experience.pk]), "edit your story"),
            (reverse("respond", args=[self.experience.pk]), "tell your story"),
            (reverse("propose"), "suggest an idea"),
        ]:
            with self.subTest(url=url):
                self.assert_single_h1(url, heading)
