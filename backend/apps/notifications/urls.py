from django.urls import path

from . import views

urlpatterns = [
    path("notifications/", views.NotificationListView.as_view(), name="notifications"),
    path("notifications/read/", views.MarkNotificationsReadView.as_view(), name="notifications-read"),
    path("notifications/stream/", views.notification_stream, name="notifications-stream"),
]
