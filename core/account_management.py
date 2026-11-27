from django.conf import settings
from django.contrib.auth.forms import PasswordResetForm
from django.core.exceptions import PermissionDenied
from django.db import transaction

from .authz import write_account_event
from .models import MineBlock, UserProfile


class AccountActionError(ValueError):
    pass


@transaction.atomic
def manage_account(
    *, actor, profile, action, role="", mine_id=None, organization=None, request
):
    if not actor.is_superuser:
        raise PermissionDenied
    if profile.user.is_superuser:
        raise AccountActionError(
            "Superuser accounts can only be managed in Django administration."
        )

    mine = None
    if mine_id not in (None, ""):
        try:
            normalized_mine_id = int(mine_id)
        except (TypeError, ValueError):
            raise AccountActionError("Select a valid mine.")
        if normalized_mine_id < 1:
            raise AccountActionError("Select a valid mine.")
        try:
            mine = MineBlock.objects.filter(pk=normalized_mine_id).first()
        except OverflowError:
            raise AccountActionError("Select a valid mine.")
        if mine is None:
            raise AccountActionError("Select a valid mine.")
    if action in ("approve", "assign"):
        assigned_organization = (
            profile.organization if organization is None else str(organization).strip()
        )
        if len(assigned_organization) > 180:
            raise AccountActionError("Organization must be 180 characters or fewer.")
        if role not in UserProfile.Role.values:
            raise AccountActionError("Select a valid role.")
        if (
            action == "approve"
            and settings.EMAIL_VERIFICATION_REQUIRED
            and not profile.email_verified
        ):
            raise AccountActionError("The user's email must be verified before approval.")
        if action == "assign" and profile.status != UserProfile.Status.APPROVED:
            raise AccountActionError("Approve the account before changing its assignment.")
        if (
            action == "assign"
            and role
            not in (
                UserProfile.Role.DGMS_AUTHORITY,
                UserProfile.Role.SUBSIDIARY_MANAGEMENT,
            )
            and mine is None
        ):
            raise AccountActionError("Assign a mine to this role before saving.")
        if role == UserProfile.Role.SUBSIDIARY_MANAGEMENT:
            if action == "assign" and not assigned_organization:
                raise AccountActionError("Assign an organization to this role.")
            if (
                mine
                and assigned_organization
                and mine.operator.casefold() != assigned_organization.casefold()
            ):
                raise AccountActionError(
                    "The assigned organization must match the selected mine operator."
                )
            if (
                action == "assign"
                and not mine
                and not MineBlock.objects.filter(
                    operator__iexact=assigned_organization
                ).exists()
            ):
                raise AccountActionError(
                    "Assign an organization matching a mine operator to this role."
                )

        profile.role = role
        profile.assigned_mine = mine
        profile.organization = assigned_organization
        if action == "approve":
            profile.status = UserProfile.Status.APPROVED
            profile.user.is_active = True
            profile.user.save(update_fields=["is_active"])
        profile.save(
            update_fields=[
                "role",
                "assigned_mine",
                "organization",
                "status",
                "updated_at",
            ]
        )
        write_account_event(
            "USER_APPROVED" if action == "approve" else "USER_ASSIGNMENT_CHANGED",
            actor=actor,
            subject=profile.user,
            request=request,
            details={
                "role": role,
                "mine_id": profile.assigned_mine_id,
                "organization": assigned_organization,
            },
        )
        return f"Updated access for {profile.user.email}."

    if action == "reject":
        profile.status = UserProfile.Status.REJECTED
        profile.user.is_active = False
        profile.user.save(update_fields=["is_active"])
        profile.save(update_fields=["status", "updated_at"])
        write_account_event(
            "USER_REJECTED", actor=actor, subject=profile.user, request=request
        )
        return f"Rejected registration for {profile.user.email}."

    if action in ("activate", "deactivate"):
        if action == "activate" and (
            profile.status != UserProfile.Status.APPROVED
            or (
                settings.EMAIL_VERIFICATION_REQUIRED
                and not profile.email_verified
            )
        ):
            raise AccountActionError("Only approved accounts can be activated.")
        profile.user.is_active = action == "activate"
        profile.user.save(update_fields=["is_active"])
        write_account_event(
            "USER_ACTIVATED" if profile.user.is_active else "USER_DEACTIVATED",
            actor=actor,
            subject=profile.user,
            request=request,
        )
        return f"Updated account status for {profile.user.email}."

    if action == "reset_password":
        if not profile.user.is_active:
            raise AccountActionError("Password reset is available only for active accounts.")
        reset_form = PasswordResetForm({"email": profile.user.email})
        if not reset_form.is_valid():
            raise AccountActionError("Unable to send password reset instructions.")
        reset_form.save(
            request=request,
            use_https=request.is_secure(),
            from_email=settings.DEFAULT_FROM_EMAIL,
            email_template_name="registration/password_reset_email.html",
            subject_template_name="registration/password_reset_subject.txt",
        )
        write_account_event(
            "PASSWORD_RESET_EMAIL_SENT",
            actor=actor,
            subject=profile.user,
            request=request,
        )
        return "Password reset instructions were emailed."

    raise AccountActionError("Unknown account action.")
