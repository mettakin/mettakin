from django.contrib.auth.models import AnonymousUser
from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from experiences.models import Experience


class StorySitemap(Sitemap):
    def items(self):
        return Experience.objects.visible_to(AnonymousUser())

    def lastmod(self, story):
        return story.created_at


class PageSitemap(Sitemap):
    def items(self):
        return ["home", "ideas", "write"]

    def location(self, page):
        return reverse(page)


sitemaps = {"stories": StorySitemap, "pages": PageSitemap}
