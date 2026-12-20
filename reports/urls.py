from django.urls import path

from . import views

urlpatterns = [
    path("report/sent/", views.sent, name="report_sent"),
    path("report/<str:kind>/<int:pk>/", views.report, name="report"),
]
