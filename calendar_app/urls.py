from django.urls import path

from . import views
from .feeds import CompetitionEventICSView, CompetitionICSView, NewCompetitionsAtomFeed, NewCompetitionsFeed

urlpatterns = [
    path("", views.CalendarView.as_view(), name="calendar"),
    path("list/", views.CompetitionListView.as_view(), name="calendar_list"),
    path("calendar.ics", CompetitionICSView.as_view(), name="calendar_ics"),
    path("events.rss", NewCompetitionsFeed(), name="calendar_rss"),
    path("events.atom", NewCompetitionsAtomFeed(), name="calendar_atom"),
    path("map/", views.CalendarMapView.as_view(), name="calendar_map"),
    path("events/", views.CalendarEventsAPIView.as_view(), name="calendar_events_api"),
    path("locations.json", views.LocationsDataView.as_view(), name="calendar_locations_json"),
    path("map/events/", views.CalendarMapAPIView.as_view(), name="calendar_map_api"),
    path("submit/", views.SubmitCompetitionView.as_view(), name="calendar_submit"),
    path("submit/draft/", views.SubmitDraftView.as_view(), name="calendar_submit_draft"),
    path("submit/draft/<str:key>/picture.jpg", views.DraftPictureView.as_view(), name="calendar_draft_picture"),
    path("moderate/", views.ModerationView.as_view(), name="calendar_moderate"),
    path("<int:pk>/", views.CompetitionDetailView.as_view(), name="competition_detail"),
    path("<int:pk>/event.ics", CompetitionEventICSView.as_view(), name="competition_ics"),
    path("<int:pk>/approve/", views.ApproveCompetitionView.as_view(), name="competition_approve"),
    path("<int:pk>/reject/", views.RejectCompetitionView.as_view(), name="competition_reject"),
    path("<int:pk>/change/approve/", views.ApproveChangeView.as_view(), name="competition_change_approve"),
    path("<int:pk>/change/reject/", views.RejectChangeView.as_view(), name="competition_change_reject"),
    path("<int:pk>/edit/", views.EditCompetitionView.as_view(), name="competition_edit"),
    path("<int:pk>/repeat/", views.RepeatCompetitionView.as_view(), name="competition_repeat"),
    path("<int:pk>/repeat-notice/", views.RepeatNoticeView.as_view(), name="competition_repeat_notice"),
    path("repeat-rule/", views.RepeatRuleView.as_view(), name="competition_repeat_rule"),
    path("<int:pk>/delete/", views.CompetitionDeleteView.as_view(), name="competition_delete"),
    path("<int:pk>/resubmit/", views.ResubmitCompetitionView.as_view(), name="competition_resubmit"),
    path("<int:pk>/hide/", views.CompetitionHideView.as_view(), name="competition_hide"),
    path("<int:pk>/favorite/toggle/", views.ToggleFavoriteView.as_view(), name="competition_toggle_favorite"),
    path("<int:pk>/report/", views.ReportCompetitionView.as_view(), name="competition_report"),
    path("<int:pk>/report/dismiss/", views.DismissReportsView.as_view(), name="competition_dismiss_reports"),
    path("<int:pk>/invite/<uuid:key>/", views.AcceptInviteView.as_view(), name="competition_invite"),
    path(
        "<int:pk>/invite/regenerate/",
        views.RegenerateInviteKeyView.as_view(),
        name="competition_regenerate_invite",
    ),
    path(
        "<int:pk>/token/regenerate/",
        views.RegenerateUploadTokenView.as_view(),
        name="competition_regenerate_token",
    ),
    path("<int:pk>/token/delete/", views.DeleteUploadTokenView.as_view(), name="competition_delete_token"),
    path("<int:pk>/fpg-config/", views.FpgConfigView.as_view(), name="competition_fpg_config"),
    path(
        "<int:competition_pk>/comments/add/",
        views.AddCompetitionCommentView.as_view(),
        name="competition_add_comment",
    ),
    path(
        "comments/<int:pk>/delete/",
        views.DeleteCompetitionCommentView.as_view(),
        name="competition_delete_comment",
    ),
]
