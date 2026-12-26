"""Opens every page in a real browser, as a visitor and as a member.

Run it with: scripts/check-pages
"""

import os
from pathlib import Path
from unittest import expectedFailure

from axe_playwright_python.sync_playwright import Axe
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.test import Client
from django.urls import URLResolver, get_resolver, reverse
from playwright.sync_api import sync_playwright

from experiences.models import Phenomenon, Practice, Resonance
from experiences.tests import experience, member
from ideas.models import Comment, Idea
from members.models import Member

# Playwright runs its own event loop, and Django then refuses database calls from the test.
os.environ["DJANGO_ALLOW_ASYNC_UNSAFE"] = "true"

PHONE, SMALL_PHONE, NARROW, WIDE = 390, 320, 1000, 1440
VISITOR, MEMBER = "visitor", "member"
# Addresses that only take a form, send a file or speak to machines.
NOT_PAGES = {
    "delete",
    "delete_story",
    "export",
    "github_webhook",
    "llms.txt",
    "logout",
    "mcp",
    "resonate",
    "robots.txt",
    "share_image",
    "sitemap",
    "vote",
    "withdraw_consent",
}
SCREENSHOTS = os.environ.get("SCREENSHOTS")

# What sticks out of the window or of its box, and buttons that touch each other.
MISPLACED = """() => {
  const name = e => `<${e.tagName.toLowerCase()} class="${e.getAttribute("class") || ""}"> ` +
    e.textContent.trim().replace(/\\s+/g, " ").slice(0, 50);
  const box = e => e.getBoundingClientRect();
  const shown = [...document.querySelectorAll("body *")].filter(e =>
    box(e).width && box(e).height && !e.closest(".sprite, .skip-link, option, datalist"));
  const found = [];
  for (const e of shown) {
    const panel = e.closest(".panel");
    if (box(e).right > document.documentElement.clientWidth + 1)
      found.push(`sticks out of the window: ${name(e)}`);
    else if (panel && box(e).right > box(panel).right + 1)
      found.push(`sticks out of its box: ${name(e)}`);
  }
  const buttons = shown.filter(e => e.matches(".btn")).map(e => [e, box(e)]);
  for (const [a, p] of buttons) for (const [b, q] of buttons)
    if (a !== b && p.top <= q.top && q.top - p.bottom < 2
        && p.left < q.right + 2 && q.left < p.right + 2)
      found.push(`buttons touch: ${name(a)} and ${name(b)}`);
  return found;
}"""


def address_names(resolver=None):
    for pattern in (resolver or get_resolver()).url_patterns:
        if not isinstance(pattern, URLResolver):
            yield pattern.name or str(pattern.pattern)
        elif pattern.namespace != "admin":
            yield from address_names(pattern)


class PageTests(StaticLiveServerTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        playwright = sync_playwright().start()
        cls.addClassCleanup(playwright.stop)
        cls.browser = playwright.chromium.launch()
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        # Long words and long names are what breaks a layout.
        self.member = member("test-member-with-a-rather-long-name")
        reader = member("reader")
        practice = Practice.named("Test practice with a long name, as people do write them")
        first = experience(reader, title="Test first", practice=practice)
        story = experience(
            self.member,
            title="Test " + "long title " * 10,
            body="Test body.\n\n" + "Testword" * 30,
            practice=practice,
            in_response_to=first,
        )
        story.phenomena.set(Phenomenon.from_names([f"Test phenomenon {n}" for n in range(8)]))
        experience(reader, title="Test answer", in_response_to=story)
        Resonance.objects.create(member=reader, experience=story)
        idea = Idea.objects.create(
            author=self.member, title="Test " + "long idea " * 10, body="Test body."
        )
        Comment.objects.create(idea=idea, author=reader, body="Test comment.")
        # Hidden posts, which only their writer sees.
        reason = "Test reason. " + "Testword" * 20
        hidden = experience(self.member, title="Test hidden", hidden_reason=reason)
        Comment.objects.create(
            idea=idea, author=self.member, body="Testword" * 20, hidden_reason=reason
        )

        public = {
            "home": reverse("home"),
            "what_we_hide": reverse("what_we_hide"),
            "experience": story.get_absolute_url(),
            "practice": practice.get_absolute_url(),
            "phenomenon": story.phenomena.first().get_absolute_url(),
            "write": reverse("write"),
            "respond": reverse("respond", args=[story.pk]),
            "ideas": reverse("ideas"),
            "idea": idea.get_absolute_url(),
            "report": reverse("report", args=["story", story.pk]),
            "report_sent": reverse("report_sent"),
        }
        signed_out = {"join": reverse("join"), "login": reverse("login")}
        signed_in = {
            "experience": hidden.get_absolute_url(),
            "consent": reverse("consent"),
            "edit": reverse("edit", args=[story.pk]),
            "me": reverse("me"),
            "password_change": reverse("password_change"),
            "propose": reverse("propose"),
        }
        self.pages = {VISITOR: public | signed_out, MEMBER: public | signed_in}

    def on_every_page(self, check, widths, scheme="light"):
        """Runs the check on each page at each width, and reports every one that fails."""
        for who, pages in self.pages.items():
            context = self.browser.new_context(color_scheme=scheme, reduced_motion="reduce")
            if who == MEMBER:
                client = Client()
                client.force_login(self.member)
                session = client.cookies["sessionid"].value
                context.add_cookies(
                    [{"name": "sessionid", "value": session, "url": self.live_server_url}]
                )
            page = context.new_page()
            for name, path in pages.items():
                for width in widths:
                    page.set_viewport_size({"width": width, "height": 900})
                    # Unread again, so every page has the dot and "me" has both messages.
                    Member.objects.update(hidden_seen_at=None, thanked=False)
                    with self.subTest(page=name, who=who, width=width, scheme=scheme):
                        response = page.goto(self.live_server_url + path)
                        self.assertEqual(response.status, 200)
                        self.assertEqual(page.url, self.live_server_url + path)
                        if SCREENSHOTS:
                            file = f"{name}-{who}-{width}-{scheme}.png"
                            page.screenshot(path=Path(SCREENSHOTS) / file, full_page=True)
                        check(page)
            context.close()

    def assert_accessible(self, page, **rules):
        options = {
            "runOnly": ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"],
            "resultTypes": ["violations"],
            "rules": rules,
        }
        results = Axe().run(page, options=options)
        self.assertEqual(results.violations_count, 0, results.generate_report())

    def test_every_address_is_checked_or_is_not_a_page(self):
        checked = set().union(*self.pages.values())
        self.assertEqual(set(address_names()), checked | NOT_PAGES)

    def test_nothing_sticks_out_or_touches(self):
        def check(page):
            self.assertEqual(page.evaluate(MISPLACED), [])

        self.on_every_page(check, [SMALL_PHONE, PHONE, NARROW, WIDE])

    def test_accessible_in_dark_mode(self):
        self.on_every_page(self.assert_accessible, [PHONE, WIDE], scheme="dark")

    def test_accessible_in_light_mode(self):
        def check(page):
            self.assert_accessible(page, **{"color-contrast": {"enabled": False}})

        self.on_every_page(check, [PHONE, WIDE])

    # Fails until https://github.com/mettakin/mettakin/issues/44 is done. Then this turns red:
    # delete it, and the exception for color-contrast above.
    @expectedFailure
    def test_small_text_stands_out_in_light_mode(self):
        self.on_every_page(self.assert_accessible, [WIDE])

    def test_visitor_can_open_what_we_hide_from_footer(self):
        page = self.browser.new_page()
        try:
            page.goto(self.live_server_url + reverse("home"))
            page.locator("footer").get_by_role("link", name="what we hide").click()
            self.assertEqual(page.url, self.live_server_url + reverse("what_we_hide"))
            self.assertEqual(page.locator("h1").inner_text(), "What we hide")
        finally:
            page.close()
