from rest_framework.permissions import BasePermission


class IsClient(BasePermission):
    message = "Only clients can do this."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_client)


class IsLawyer(BasePermission):
    message = "Only lawyers can do this."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_lawyer)
