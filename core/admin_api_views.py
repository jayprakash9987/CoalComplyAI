from smtplib import SMTPException

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from .account_management import AccountActionError, manage_account
from .models import UserProfile
from .permissions import IsAccountAdministrator


@api_view(["GET"])
@permission_classes([IsAccountAdministrator])
def admin_users_api(request):
    profiles = UserProfile.objects.select_related("user", "assigned_mine").all()
    users = [
        {
            "id": profile.pk,
            "email": profile.user.email,
            "full_name": profile.user.get_full_name(),
            "phone_number": profile.phone_number,
            "organization": profile.organization,
            "requested_mine": profile.requested_mine,
            "requested_role": profile.requested_role,
            "role": profile.role,
            "status": profile.status,
            "email_verified": profile.email_verified,
            "is_active": profile.user.is_active,
            "is_superuser": profile.user.is_superuser,
            "assigned_mine": (
                {
                    "id": profile.assigned_mine_id,
                    "name": profile.assigned_mine.name,
                }
                if profile.assigned_mine_id
                else None
            ),
            "created_at": profile.created_at,
            "last_login": profile.user.last_login,
        }
        for profile in profiles
    ]
    return Response({"users": users, "total": len(users)})


@api_view(["POST"])
@permission_classes([IsAccountAdministrator])
def admin_user_action_api(request, profile_id):
    profile = get_object_or_404(
        UserProfile.objects.select_related("user"), pk=profile_id
    )
    try:
        detail = manage_account(
            actor=request.user,
            profile=profile,
            action=str(request.data.get("action", "")),
            role=str(request.data.get("role", "")),
            mine_id=request.data.get("mine_id") or None,
            organization=request.data.get("organization"),
            request=request._request,
        )
    except AccountActionError as error:
        return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)
    except (SMTPException, OSError):
        return Response(
            {"detail": "The password reset email could not be sent."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    return Response({"detail": detail, "user_id": profile.pk})
