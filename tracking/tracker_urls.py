from django.urls import path

from . import views

urlpatterns = [
    path("open/", views.tracker_open, name="tracker_open"),
    path("sign-in/", views.sign_in, name="tracker_sign_in"),
    path("keys/<int:key_id>/revoke/", views.revoke_key, name="tracker_key_revoke"),
    path("accounts/<int:account_id>/revoke/", views.revoke_account, name="tracker_account_revoke"),
]
