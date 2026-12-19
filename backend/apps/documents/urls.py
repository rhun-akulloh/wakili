from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("folders", views.FolderViewSet, basename="folder")
router.register("documents", views.DocumentViewSet, basename="document")

urlpatterns = [
    path("folder-types/", views.FolderTypeListView.as_view(), name="folder-types"),
    path("cases/<int:case_pk>/documents/", views.CaseDocumentsView.as_view(), name="case-documents"),
] + router.urls
