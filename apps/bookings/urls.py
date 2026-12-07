from rest_framework.routers import SimpleRouter

from .views import CaseRequestViewSet

router = SimpleRouter()
router.register("cases", CaseRequestViewSet, basename="case")

urlpatterns = router.urls
