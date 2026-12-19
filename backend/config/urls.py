from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path, re_path
from django.views.static import serve

admin.site.site_header = "Wakili admin"
admin.site.site_title = "Wakili admin"


def health(request):
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health),
    path("api/", include("apps.accounts.urls")),
    path("api/", include("apps.lawyers.urls")),
    path("api/", include("apps.bookings.urls")),
    path("api/", include("apps.messaging.urls")),
    path("api/", include("apps.reviews.urls")),
    path("api/", include("apps.notifications.urls")),
    path("api/", include("apps.documents.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
elif settings.SERVE_MEDIA:
    urlpatterns += [
        re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
    ]
