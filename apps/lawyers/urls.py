from django.urls import path

from . import views

urlpatterns = [
    path("lawyers/", views.LawyerListView.as_view(), name="lawyer-list"),
    path("lawyers/me/", views.MyLawyerProfileView.as_view(), name="lawyer-me"),
    path("lawyers/<int:pk>/", views.LawyerDetailView.as_view(), name="lawyer-detail"),
    path("lawyers/<int:pk>/reviews/", views.LawyerReviewListView.as_view(), name="lawyer-reviews"),
    path("legal-fields/", views.LegalFieldListView.as_view(), name="legal-field-list"),
    path("counties/", views.CountyListView.as_view(), name="county-list"),
]
