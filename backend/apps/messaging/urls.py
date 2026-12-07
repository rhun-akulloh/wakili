from django.urls import path

from . import views

urlpatterns = [
    path("cases/<int:case_pk>/messages/", views.CaseMessageListCreateView.as_view(), name="case-messages"),
    path("cases/<int:case_pk>/messages/read/", views.MarkMessagesReadView.as_view(), name="case-messages-read"),
    path("cases/<int:case_pk>/messages/stream/", views.message_stream, name="case-messages-stream"),
]
