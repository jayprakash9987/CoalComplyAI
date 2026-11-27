from django.conf import settings
from django.urls import reverse

from .models import AccountAuditLog, MineBlock, UserProfile

ROLE_DASHBOARD_SLUGS = {
    UserProfile.Role.MINE_SAFETY_OFFICER: "mine-safety-officer",
    UserProfile.Role.INSPECTOR: "inspector",
    UserProfile.Role.CONTRACTOR: "contractor",
    UserProfile.Role.SUBSIDIARY_MANAGEMENT: "subsidiary-management",
    UserProfile.Role.DGMS_AUTHORITY: "dgms-authority",
}


def account_profile(user):
    try:
        return user.account_profile
    except (AttributeError, UserProfile.DoesNotExist):
        return None


def mine_scope(user):
    if not getattr(user, "is_authenticated", False) or not user.is_active:
        return MineBlock.objects.none()
    if user.is_superuser:
        return MineBlock.objects.all()

    profile = account_profile(user)
    if (
        not profile
        or profile.status != UserProfile.Status.APPROVED
        or (
            settings.EMAIL_VERIFICATION_REQUIRED
            and not profile.email_verified
        )
    ):
        return MineBlock.objects.none()
    if profile.role == UserProfile.Role.DGMS_AUTHORITY:
        return MineBlock.objects.all()
    if profile.role == UserProfile.Role.SUBSIDIARY_MANAGEMENT:
        if profile.assigned_mine_id:
            return MineBlock.objects.filter(pk=profile.assigned_mine_id)
        if profile.organization:
            return MineBlock.objects.filter(operator__iexact=profile.organization)
        return MineBlock.objects.none()
    if profile.assigned_mine_id:
        return MineBlock.objects.filter(pk=profile.assigned_mine_id)
    return MineBlock.objects.none()


def has_role(user, *roles):
    if user.is_superuser:
        return True
    profile = account_profile(user)
    return bool(profile and profile.role in roles)


def dashboard_url(user):
    if user.is_superuser:
        return reverse("account_admin_dashboard")
    profile = account_profile(user)
    slug = ROLE_DASHBOARD_SLUGS.get(profile.role) if profile else None
    if slug:
        return reverse("role_dashboard", kwargs={"role_slug": slug})
    return reverse("dashboard")


def client_ip(request):
    return request.META.get("REMOTE_ADDR") or None


def write_account_event(event, *, actor=None, subject=None, request=None, details=None):
    return AccountAuditLog.objects.create(
        actor=actor,
        subject=subject,
        event=event,
        ip_address=client_ip(request) if request else None,
        details=details or {},
    )
