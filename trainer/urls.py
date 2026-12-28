from django.urls import path

from . import app_views, views

urlpatterns = [
    path("", views.virtual_ride, name="virtual_ride"),
    path("signed-in/", views.signed_in, name="virtual_ride_signed_in"),
    path("strava/connect/", views.strava_connect, name="virtual_ride_strava_connect"),
    path("intervals/connect/", views.intervals_connect, name="virtual_ride_intervals_connect"),
    path("intervals/disconnect/", views.intervals_disconnect, name="virtual_ride_intervals_disconnect"),
    path("services/<str:service>/resend/", views.services_resend, name="virtual_ride_services_resend"),
    path("app/allow/", app_views.app_allow, name="virtual_ride_app_allow"),
    path("app/<int:token_id>/revoke/", app_views.app_revoke, name="virtual_ride_app_revoke"),
    path("app/open/", app_views.app_open, name="virtual_ride_app_open"),
]
