import django_filters
from django.db.models import Q

from .models import LawyerProfile


class LawyerFilter(django_filters.FilterSet):
    speciality = django_filters.CharFilter(method="filter_speciality", label="Speciality slug")
    practice_area = django_filters.CharFilter(field_name="practice_areas__slug", label="Practice area slug")
    county = django_filters.CharFilter(field_name="county", lookup_expr="iexact")
    town = django_filters.CharFilter(field_name="town", lookup_expr="icontains")
    location = django_filters.CharFilter(method="filter_location", label="County or town")
    pro_bono = django_filters.BooleanFilter(field_name="offers_pro_bono")
    q = django_filters.CharFilter(method="filter_name", label="Name")

    class Meta:
        model = LawyerProfile
        fields = []

    def filter_speciality(self, queryset, name, value):
        return queryset.filter(specialities__slug=value).distinct()

    def filter_location(self, queryset, name, value):
        return queryset.filter(Q(county__icontains=value) | Q(town__icontains=value))

    def filter_name(self, queryset, name, value):
        q = Q()
        for part in value.split():
            q &= Q(user__first_name__icontains=part) | Q(user__last_name__icontains=part)
        return queryset.filter(q)
