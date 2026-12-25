from django.contrib import admin
from django.contrib.sitemaps.views import sitemap
from django.urls import include, path
from django.views.generic import TemplateView

from experiences import mcp

from .sitemaps import sitemaps

urlpatterns = [
    path("mcp", mcp.endpoint, name="mcp"),
    path("", include("experiences.urls")),
    path("", include("members.urls")),
    path("", include("ideas.urls")),
    path("", include("reports.urls")),
    path("admin/", admin.site.urls),
    path("llms.txt", TemplateView.as_view(template_name="llms.txt", content_type="text/plain")),
    path("robots.txt", TemplateView.as_view(template_name="robots.txt", content_type="text/plain")),
    path("sitemap.xml", sitemap, {"sitemaps": sitemaps}, name="sitemap"),
    path(
        "what-we-hide/",
        TemplateView.as_view(template_name="what_we_hide.html"),
        name="what_we_hide",
    ),
]
