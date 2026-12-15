from django.urls import path

from . import views

urlpatterns = [
    path("<int:pk>/tracking/", views.settings_page, name="tracking_settings"),
    path("<int:pk>/tracking/ride/", views.ride, name="tracking_ride"),
]
