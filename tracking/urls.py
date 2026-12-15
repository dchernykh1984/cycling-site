from django.urls import path

from . import views

urlpatterns = [
    path("<int:pk>/tracking/", views.settings_page, name="tracking_settings"),
    path("<int:pk>/tracking/ride/", views.ride, name="tracking_ride"),
    path("<int:pk>/tracking/link/", views.new_link, name="tracking_new_link"),
    path("<int:pk>/tracking/open/<uuid:key>/", views.invite, name="tracking_invite"),
]
