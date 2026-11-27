from rest_framework.permissions import BasePermission


class IsAccountAdministrator(BasePermission):
    message = "Only a Django superuser can manage accounts."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_superuser
        )
