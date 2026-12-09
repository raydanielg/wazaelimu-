from django.urls import path

from . import views

urlpatterns = [
    path("me/profile/", views.MyProfileView.as_view()),
    path("me/profile/completion/", views.CompletionView.as_view()),
    path("me/profile/refresh-completion/", views.CompletionView.as_view()),
    path("me/identity/name/", views.NameView.as_view()),
    path("me/customer-profile/", views.CustomerView.as_view()),
    path("me/customer-profile/initialize/", views.CustomerInitView.as_view()),
    path("me/customer-profile/preferences/", views.CustomerView.as_view()),
    path("me/preferences/", views.PreferenceView.as_view()),
    path("me/preferences/language/", views.PreferenceView.as_view()),
    path("me/preferences/timezone/", views.PreferenceView.as_view()),
    path("me/notification-preferences/", views.NotificationView.as_view()),
    path("me/privacy/", views.PrivacyView.as_view()),
    path("me/avatar/upload-session/", views.AvatarView.as_view()),
    path("me/avatar/finalize/", views.AvatarView.as_view()),
    path("me/avatar/", views.AvatarView.as_view()),
    path("public/<uuid:user_id>/", views.PublicProfileView.as_view()),
    path("admin/users/<uuid:user_id>/profile/", views.AdminProfileView.as_view()),
]
