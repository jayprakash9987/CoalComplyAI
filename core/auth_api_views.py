import logging
from smtplib import SMTPException

from django.conf import settings
from django.contrib.auth import login, logout
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.views.decorators.csrf import csrf_protect
from rest_framework import status
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from .auth_forms import EmailAuthenticationForm
from .auth_forms import SignupForm
from .auth_views import _send_verification_email
from .authz import (
    account_profile,
    dashboard_url,
    write_account_event,
)

logger = logging.getLogger(__name__)


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@csrf_protect
def api_register(request):
    form = SignupForm(data=request.data)
    if not form.is_valid():
        return Response({"errors": form.errors}, status=status.HTTP_400_BAD_REQUEST)
    try:
        with transaction.atomic():
            user = form.create_account()
            if settings.EMAIL_VERIFICATION_REQUIRED:
                _send_verification_email(request._request, user)
            write_account_event(
                "REGISTRATION_SUBMITTED",
                subject=user,
                request=request._request,
                details={
                    "requested_role": user.account_profile.requested_role,
                    "email_verification_required": settings.EMAIL_VERIFICATION_REQUIRED,
                },
            )
    except (SMTPException, OSError):
        logger.exception("Could not send API registration verification email.")
        return Response(
            {"detail": "Email delivery failed. No account was created; try again later."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    except ValidationError as error:
        return Response(
            {"errors": error.message_dict if hasattr(error, "message_dict") else error.messages},
            status=status.HTTP_400_BAD_REQUEST,
        )
    except IntegrityError:
        return Response(
            {"detail": "An account with this email address already exists."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return Response(
        {
            "detail": (
                "Registration submitted. Verify your email before administrator review."
                if settings.EMAIL_VERIFICATION_REQUIRED
                else "Registration submitted. An administrator must approve your account before sign-in."
            )
        },
        status=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@csrf_protect
def api_login(request):
    http_request = request._request
    form = EmailAuthenticationForm(data=request.data, request=http_request)
    if not form.is_valid():
        if form.pending_user:
            write_account_event(
                "LOGIN_PENDING",
                subject=form.pending_user,
                request=http_request,
            )
            return Response(
                {"detail": str(form.non_field_errors()[0])},
                status=status.HTTP_403_FORBIDDEN,
            )
        if form.auth_attempted:
            write_account_event(
                "LOGIN_FAILURE",
                request=http_request,
            )
        return Response(
            {"detail": "Sign-in failed. Check your credentials or try again later."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    user = form.get_user()
    login(http_request, user)
    http_request.session.set_expiry(
        60 * 60 * 24 * 14 if form.cleaned_data.get("remember_me") else 0
    )
    write_account_event(
        "LOGIN_SUCCESS", actor=user, subject=user, request=http_request
    )
    profile = account_profile(user)
    return Response(
        {
            "authenticated": True,
            "redirect_url": (
                "/accounts/password-change/"
                if profile and profile.must_change_password
                else dashboard_url(user)
            ),
            "must_change_password": bool(profile and profile.must_change_password),
        }
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def api_logout(request):
    user = request.user
    write_account_event("LOGOUT", actor=user, subject=user, request=request._request)
    logout(request._request)
    return Response({"authenticated": False})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def api_auth_session(request):
    profile = account_profile(request.user)
    return Response(
        {
            "authenticated": True,
            "email": request.user.email,
            "is_superuser": request.user.is_superuser,
            "role": profile.role if profile else None,
            "status": profile.status if profile else None,
            "assigned_mine": (
                {
                    "id": profile.assigned_mine_id,
                    "name": profile.assigned_mine.name,
                }
                if profile and profile.assigned_mine_id
                else None
            ),
            "must_change_password": bool(profile and profile.must_change_password),
        }
    )
