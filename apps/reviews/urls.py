from django.urls import path

from . import views

urlpatterns = [
    path("cases/<int:case_pk>/reviews/", views.CaseReviewView.as_view(), name="case-reviews"),
    path("reviews/", views.MyReviewsView.as_view(), name="my-reviews"),
]
