from django.urls import path

from . import views

urlpatterns = [
    path("<int:pk>/tracking/", views.settings_page, name="tracking_settings"),
    path("<int:pk>/tracking/ride/", views.ride, name="tracking_ride"),
    path("<int:pk>/tracking/link/", views.new_link, name="tracking_new_link"),
    path("<int:pk>/tracking/open/<uuid:key>/", views.invite, name="tracking_invite"),
    path("<int:pk>/tracking/watch/<int:registration>/hide/", views.watch_hide, name="tracking_watch_hide"),
    path("<int:pk>/tracking/watch/keys/<int:key_id>/revoke/", views.watch_revoke, name="tracking_watch_revoke"),
    path("<int:pk>/tracking/help/<int:call_id>/answer/", views.help_answer, name="tracking_help_answer"),
    path("<int:pk>/tracking/files/", views.file_upload, name="tracking_file_upload"),
    path("<int:pk>/tracking/files/<int:file_id>/", views.file_act, name="tracking_file_act"),
]
