import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.authz import write_account_event
from core.models import UserProfile


class Command(BaseCommand):
    help = "Create the initial administrator from BOOTSTRAP_ADMIN_* environment variables."

    @transaction.atomic
    def handle(self, *args, **options):
        email = os.getenv("BOOTSTRAP_ADMIN_EMAIL", "").strip().casefold()
        password = os.getenv("BOOTSTRAP_ADMIN_PASSWORD", "")
        if not email:
            raise CommandError("Set BOOTSTRAP_ADMIN_EMAIL in the server environment.")

        User = get_user_model()
        existing = User.objects.filter(email__iexact=email).first()
        if existing:
            if not existing.is_superuser:
                raise CommandError(
                    "That email belongs to a non-administrator account; no privileges were changed."
                )
            if not hasattr(existing, "account_profile"):
                UserProfile.objects.create(
                    user=existing,
                    phone_number="",
                    organization="System Administrator",
                    requested_role=UserProfile.Role.DGMS_AUTHORITY,
                    status=UserProfile.Status.APPROVED,
                    email_verified=True,
                )
            self.stdout.write(
                self.style.SUCCESS("Administrator already exists; its password was not changed.")
            )
            return

        if not password:
            raise CommandError("Set BOOTSTRAP_ADMIN_PASSWORD in the server environment.")

        administrator = User.objects.create_superuser(
            username=email,
            email=email,
            password=password,
            first_name="System",
            last_name="Administrator",
        )
        UserProfile.objects.create(
            user=administrator,
            phone_number="",
            organization="System Administrator",
            requested_role=UserProfile.Role.DGMS_AUTHORITY,
            status=UserProfile.Status.APPROVED,
            email_verified=True,
            must_change_password=True,
        )
        write_account_event(
            "INITIAL_ADMIN_CREATED", actor=administrator, subject=administrator
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"Created initial administrator {email}. Change the temporary password at first sign-in."
            )
        )
