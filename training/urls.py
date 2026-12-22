"""The Training page's three parts, each its own address (decision 18)."""

from django.urls import path

from . import views

urlpatterns = [
    path("", views.training, {"part": "plan"}, name="training_plan"),
    path("progress/", views.training, {"part": "progress"}, name="training_progress"),
    path("records/", views.training, {"part": "records"}, name="training_records"),
    path("notice-seen/", views.notice_seen, name="training_notice_seen"),
]
