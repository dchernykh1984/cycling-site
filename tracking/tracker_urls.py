from django.urls import path

from . import views

urlpatterns = [
    path("open/", views.tracker_open, name="tracker_open"),
    path("sign-in/", views.sign_in, name="tracker_sign_in"),
]
