from rest_framework.permissions import BasePermission


class HasApiKey(BasePermission):
    message = "A valid X-Api-Key header is required."

    def has_permission(self, request, view):
        return request.auth is not None
