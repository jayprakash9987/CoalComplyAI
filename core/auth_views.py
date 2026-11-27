import logging
from smtplib import SMTPException

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth import get_user_model, logout
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.contrib.auth.views import (
    LoginView,
    PasswordChangeView,
    PasswordResetConfirmView,
    PasswordResetView,
)
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse, reverse_lazy
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.views.decorators.http import require_GET, require_POST

from .api_views import build_kpi_summary
from .account_management import AccountActionError, manage_account
from .auth_forms import EmailAuthenticationForm, ResendVerificationForm, SignupForm
from .authz import (
    ROLE_DASHBOARD_SLUGS,
    account_profile,
    dashboard_url,
    mine_scope,
    write_account_event,
)
from .models import AccountAuditLog, MineBlock, UserProfile

logger = logging.getLogger(__name__)
User = get_user_model()


class EmailVerificationTokenGenerator(PasswordResetTokenGenerator):
    def _make_hash_value(self, user, timestamp):
        profile = account_profile(user)
        verified = profile.email_verified if profile else "missing"
        return f"{super()._make_hash_value(user, timestamp)}-{verified}"


email_verification_token_generator = EmailVerificationTokenGenerator()


def _send_verification_email(request, user):
    token = email_verification_token_generator.make_token(user)
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    verification_url = request.build_absolute_uri(
        reverse("verify_email", kwargs={"uidb64": uid, "token": token})
    )
    message = render_to_string(
        "registration/verification_email.txt",
        {"user": user, "verification_url": verification_url},
    )
    sent = send_mail(
        subject="Verify your MineGuard AI account",
        message=message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )
    if sent != 1:
        raise SMTPException("Verification email was not accepted by the configured mail backend.")


class EmailLoginView(LoginView):
    template_name = "core/login.html"
    authentication_form = EmailAuthenticationForm
    redirect_authenticated_user = True

    def get_success_url(self):
        if not self.request.user.is_superuser:
            return self.get_redirect_url() or dashboard_url(self.request.user)
        return dashboard_url(self.request.user)

    def form_valid(self, form):
        response = super().form_valid(form)
        profile = account_profile(form.get_user())
        if profile and profile.must_change_password:
            response = redirect("password_change")
        if form.cleaned_data.get("remember_me"):
            self.request.session.set_expiry(60 * 60 * 24 * 14)
        else:
            self.request.session.set_expiry(0)
        write_account_event(
            "LOGIN_SUCCESS", actor=form.get_user(), subject=form.get_user(), request=self.request
        )
        return response

    def form_invalid(self, form):
        if form.pending_user:
            write_account_event(
                "LOGIN_PENDING",
                subject=form.pending_user,
                request=self.request,
            )
        elif form.auth_attempted:
            email = form.login_email
            user = User.objects.filter(email__iexact=email).first()
            write_account_event(
                "LOGIN_FAILURE",
                subject=user,
                request=self.request,
            )
        return super().form_invalid(form)


class BrandedPasswordResetView(PasswordResetView):
    template_name = "registration/password_reset_form.html"
    email_template_name = "registration/password_reset_email.html"
    subject_template_name = "registration/password_reset_subject.txt"
    success_url = reverse_lazy("password_reset_done")


class BrandedPasswordResetConfirmView(PasswordResetConfirmView):
    template_name = "registration/password_reset_confirm.html"
    success_url = reverse_lazy("password_reset_complete")

    def form_valid(self, form):
        response = super().form_valid(form)
        write_account_event(
            "PASSWORD_RESET_COMPLETED", subject=self.user, request=self.request
        )
        return response


class BrandedPasswordChangeView(PasswordChangeView):
    template_name = "registration/password_change_form.html"

    def get_success_url(self):
        return dashboard_url(self.request.user)

    def form_valid(self, form):
        response = super().form_valid(form)
        profile = account_profile(self.request.user)
        if profile and profile.must_change_password:
            profile.must_change_password = False
            profile.save(update_fields=["must_change_password", "updated_at"])
        write_account_event(
            "PASSWORD_CHANGED", actor=self.request.user, subject=self.request.user,
            request=self.request,
        )
        return response


@require_POST
def logout_view(request):
    user = request.user
    if user.is_authenticated:
        write_account_event("LOGOUT", actor=user, subject=user, request=request)
    logout(request)
    return redirect("login")


def signup_view(request):
    if request.user.is_authenticated:
        return redirect(dashboard_url(request.user))

    form = SignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                user = form.create_account()
                if settings.EMAIL_VERIFICATION_REQUIRED:
                    _send_verification_email(request, user)
                write_account_event(
                    "REGISTRATION_SUBMITTED", subject=user, request=request,
                    details={
                        "requested_role": user.account_profile.requested_role,
                        "email_verification_required": settings.EMAIL_VERIFICATION_REQUIRED,
                    },
                )
        except ValidationError as error:
            for field, errors in error.error_dict.items():
                for field_error in errors:
                    form.add_error(field if field in form.fields else None, field_error)
        except (SMTPException, OSError):
            logger.exception("Could not send registration verification email.")
            form.add_error(
                None,
                "We could not send the verification email. No account was created; please try again later.",
            )
        except IntegrityError:
            form.add_error("email", "An account with this email address already exists.")
        else:
            return redirect("registration_pending")

    return render(
        request,
        "core/signup.html",
        {
            "form": form,
            "email_verification_required": settings.EMAIL_VERIFICATION_REQUIRED,
        },
    )


def registration_pending_view(request):
    return render(
        request,
        "core/registration_pending.html",
        {"email_verification_required": settings.EMAIL_VERIFICATION_REQUIRED},
    )


@require_GET
def verify_email_view(request, uidb64, token):
    try:
        user_id = force_str(urlsafe_base64_decode(uidb64))
        user = User.objects.get(pk=user_id)
        profile = user.account_profile
    except (TypeError, ValueError, OverflowError, User.DoesNotExist, UserProfile.DoesNotExist):
        user = None
        profile = None

    verified = bool(
        user and profile and email_verification_token_generator.check_token(user, token)
    )
    if verified and not profile.email_verified:
        profile.email_verified = True
        if profile.status == UserProfile.Status.APPROVED:
            user.is_active = True
            user.save(update_fields=["is_active"])
        profile.save(update_fields=["email_verified", "updated_at"])
        write_account_event("EMAIL_VERIFIED", subject=user, request=request)
    return render(request, "core/email_verification_result.html", {"verified": verified})


def resend_verification_view(request):
    form = ResendVerificationForm(request.POST or None)
    delivery_failed = False
    if request.method == "POST" and form.is_valid():
        user = User.objects.filter(email__iexact=form.cleaned_data["email"]).first()
        profile = account_profile(user) if user else None
        if profile and not profile.email_verified and not user.is_active:
            try:
                _send_verification_email(request, user)
            except (SMTPException, OSError):
                logger.exception("Could not resend registration verification email.")
                delivery_failed = True
        return render(
            request,
            "core/resend_verification_result.html",
            {"delivery_failed": delivery_failed},
        )
    return render(request, "core/resend_verification.html", {"form": form})


@login_required
def role_dashboard_view(request, role_slug):
    profile = account_profile(request.user)
    if not profile:
        raise Http404
    role_titles = {
        UserProfile.Role.MINE_SAFETY_OFFICER: "Mine Safety Officer Dashboard",
        UserProfile.Role.INSPECTOR: "Inspection Dashboard",
        UserProfile.Role.CONTRACTOR: "Contractor Dashboard",
        UserProfile.Role.SUBSIDIARY_MANAGEMENT: "Subsidiary Management Dashboard",
        UserProfile.Role.DGMS_AUTHORITY: "Regulatory Monitoring Dashboard",
    }
    if ROLE_DASHBOARD_SLUGS.get(profile.role) != role_slug:
        raise Http404

    mines = mine_scope(request.user)
    mine = profile.assigned_mine if profile.assigned_mine_id else None
    return render(
        request,
        "core/role_dashboard.html",
        {
            "profile": profile,
            "role_title": role_titles[profile.role],
            "mine": mine,
            "kpis": build_kpi_summary(request.user),
            "mine_count": mines.count(),
            "dashboard_links": {
                UserProfile.Role.MINE_SAFETY_OFFICER: ("dashboard", "Open mine command center"),
                UserProfile.Role.INSPECTOR: ("governance", "Open inspection and audit tracker"),
                UserProfile.Role.CONTRACTOR: ("risk_analytics", "Open mine risk overview"),
                UserProfile.Role.SUBSIDIARY_MANAGEMENT: ("dashboard", "Open assigned mine overview"),
                UserProfile.Role.DGMS_AUTHORITY: ("governance", "Open regulatory audit tracker"),
            }[profile.role],
        },
    )


@login_required
def admin_dashboard_view(request):
    if not request.user.is_superuser:
        from django.core.exceptions import PermissionDenied

        raise PermissionDenied

    if request.method == "POST":
        profile_id = request.POST.get("profile_id", "")
        if not profile_id.isdecimal():
            messages.error(request, "Select a valid user account.")
            return redirect("account_admin_dashboard")
        profile = get_object_or_404(
            UserProfile.objects.select_related("user"), pk=int(profile_id)
        )
        try:
            message = manage_account(
                actor=request.user,
                profile=profile,
                action=request.POST.get("action", ""),
                role=request.POST.get("role", ""),
                mine_id=request.POST.get("mine_id") or None,
                organization=request.POST.get("organization"),
                request=request,
            )
        except AccountActionError as error:
            messages.error(request, str(error))
        except (SMTPException, OSError):
            logger.exception("Could not send administrator-requested password reset.")
            messages.error(request, "The password reset email could not be sent.")
        else:
            messages.success(request, message)
        return redirect("account_admin_dashboard")

    profiles = UserProfile.objects.select_related("user", "assigned_mine").all()
    audit_logs = AccountAuditLog.objects.select_related("actor", "subject").filter(
        event__in=[
            "LOGIN_SUCCESS",
            "LOGIN_FAILURE",
            "LOGIN_PENDING",
            "LOGOUT",
        ]
    )[:40]
    return render(
        request,
        "core/admin_dashboard.html",
        {
            "profiles": profiles,
            "mines": MineBlock.objects.all(),
            "email_verification_required": settings.EMAIL_VERIFICATION_REQUIRED,
            "organizations": (
                MineBlock.objects.exclude(operator="")
                .order_by("operator")
                .values_list("operator", flat=True)
                .distinct()
            ),
            "role_choices": UserProfile.Role.choices,
            "audit_logs": audit_logs,
            "stats": {
                "Total Users": User.objects.count(),
                "Active Users": User.objects.filter(is_active=True).count(),
                "Pending Approvals": profiles.filter(status=UserProfile.Status.PENDING).count(),
                "Total Mines": MineBlock.objects.count(),
                "Total Inspectors": profiles.filter(role=UserProfile.Role.INSPECTOR).count(),
                "Total Contractors": profiles.filter(role=UserProfile.Role.CONTRACTOR).count(),
            },
        },
    )
