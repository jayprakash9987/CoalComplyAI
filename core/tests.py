import os
import re
import secrets
from smtplib import SMTPException
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from .ai_service import build_live_mine_context
from .authz import mine_scope
from .models import AccountAuditLog, MineBlock, UserProfile

User = get_user_model()
STRONG_PASSWORD = "T8!qD7#vL2@pZ9&xC6"


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    DEFAULT_FROM_EMAIL="security@example.test",
    EMAIL_VERIFICATION_REQUIRED=True,
)
class AccountWorkflowTests(TestCase):
    def setUp(self):
        self.mine = MineBlock.objects.create(
            name="Test Mine",
            code="TST-01",
            region="Test Region",
            state="Test State",
            operator="Test Coal Ltd.",
        )
        self.other_mine = MineBlock.objects.create(
            name="Other Mine",
            code="TST-02",
            region="Other Region",
            state="Test State",
            operator="Other Coal Ltd.",
        )
        self.signup_data = {
            "full_name": "Asha Sharma",
            "email": "asha@example.test",
            "phone_number": "+91 9876543210",
            "organization": "Test Coal Ltd.",
            "requested_mine": "Test Mine",
            "requested_role": UserProfile.Role.MINE_SAFETY_OFFICER,
            "password": STRONG_PASSWORD,
            "confirm_password": STRONG_PASSWORD,
        }

    def register_and_verify(self):
        response = self.client.post(reverse("signup"), self.signup_data)
        self.assertRedirects(response, reverse("registration_pending"))
        user = User.objects.get(email=self.signup_data["email"])
        self.assertFalse(user.is_active)
        self.assertEqual(user.account_profile.role, "")
        self.assertEqual(len(mail.outbox), 1)

        match = re.search(
            r"/signup/verify/[^/\s]+/[^/\s]+/", mail.outbox[0].body
        )
        self.assertIsNotNone(match)
        verification_response = self.client.get(match.group(0))
        self.assertEqual(verification_response.status_code, 200)
        replay = self.client.get(match.group(0))
        self.assertContains(replay, "Link invalid or expired")
        user.refresh_from_db()
        user.account_profile.refresh_from_db()
        self.assertTrue(user.account_profile.email_verified)
        self.assertFalse(user.is_active)
        return user

    def test_registration_requires_verification_and_admin_approval(self):
        user = self.register_and_verify()
        duplicate = self.client.post(
            reverse("signup"),
            {**self.signup_data, "email": self.signup_data["email"].upper()},
        )
        self.assertEqual(duplicate.status_code, 200)
        self.assertIn("already exists", duplicate.content.decode().lower())

        admin = User.objects.create_superuser(
            username="root@example.test",
            email="root@example.test",
            password=STRONG_PASSWORD,
        )
        self.client.force_login(admin)
        self.assertEqual(self.client.get(reverse("account_admin_dashboard")).status_code, 200)
        approval = self.client.post(
            reverse("account_admin_dashboard"),
            {
                "profile_id": user.account_profile.pk,
                "action": "approve",
                "role": UserProfile.Role.MINE_SAFETY_OFFICER,
                "mine_id": self.mine.pk,
            },
        )
        self.assertRedirects(approval, reverse("account_admin_dashboard"))
        user.refresh_from_db()
        user.account_profile.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertEqual(user.account_profile.role, UserProfile.Role.MINE_SAFETY_OFFICER)
        self.assertEqual(user.account_profile.assigned_mine, self.mine)
        admin_dashboard = self.client.get(reverse("account_admin_dashboard"))
        self.assertContains(admin_dashboard, "Login access:")
        self.assertContains(admin_dashboard, "Active")
        self.assertEqual(
            admin_dashboard.context["stats"]["Active Users"],
            User.objects.filter(is_active=True).count(),
        )

        login_client = Client()
        login_response = login_client.post(
            reverse("login"),
            {"email": self.signup_data["email"], "password": STRONG_PASSWORD},
        )
        self.assertRedirects(
            login_response,
            reverse(
                "role_dashboard",
                kwargs={"role_slug": "mine-safety-officer"},
            ),
        )
        self.assertEqual(
            login_client.get(
                reverse("role_dashboard", kwargs={"role_slug": "mine-safety-officer"})
            ).status_code,
            200,
        )
        summary = login_client.get(reverse("api_dashboard_summary"))
        self.assertEqual(summary.status_code, 200)
        self.assertEqual([mine["id"] for mine in summary.data["mines"]], [self.mine.pk])
        self.assertEqual(
            login_client.get(reverse("role_dashboard", kwargs={"role_slug": "inspector"})).status_code,
            404,
        )

    @override_settings(EMAIL_VERIFICATION_REQUIRED=False)
    def test_registration_without_email_verification_still_requires_admin_approval(self):
        response = self.client.post(reverse("signup"), self.signup_data)
        self.assertRedirects(response, reverse("registration_pending"))
        user = User.objects.get(email=self.signup_data["email"])
        self.assertFalse(user.is_active)
        self.assertFalse(user.account_profile.email_verified)
        self.assertEqual(user.account_profile.status, UserProfile.Status.PENDING)
        self.assertEqual(mail.outbox, [])

        api_data = {**self.signup_data, "email": "api-asha@example.test"}
        api_response = self.client.post(
            reverse("api_auth_register"),
            api_data,
            content_type="application/json",
        )
        self.assertEqual(api_response.status_code, 201)
        self.assertFalse(User.objects.get(email=api_data["email"]).is_active)
        self.assertEqual(mail.outbox, [])

        admin = User.objects.create_superuser(
            username="approval@example.test",
            email="approval@example.test",
            password=STRONG_PASSWORD,
        )
        admin_client = Client()
        admin_client.force_login(admin)
        approval = admin_client.post(
            reverse("account_admin_dashboard"),
            {
                "profile_id": user.account_profile.pk,
                "action": "approve",
                "role": UserProfile.Role.MINE_SAFETY_OFFICER,
                "mine_id": self.mine.pk,
            },
        )
        self.assertRedirects(approval, reverse("account_admin_dashboard"))
        user.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertFalse(user.account_profile.email_verified)

        login_client = Client()
        login_response = login_client.post(
            reverse("login"),
            {"email": user.email, "password": STRONG_PASSWORD},
        )
        self.assertRedirects(
            login_response,
            reverse(
                "role_dashboard",
                kwargs={"role_slug": "mine-safety-officer"},
            ),
        )
        self.assertEqual(
            list(mine_scope(user).values_list("pk", flat=True)), [self.mine.pk]
        )

    @override_settings(EMAIL_VERIFICATION_REQUIRED=False)
    def test_admin_can_approve_before_assigning_a_mine(self):
        user = User.objects.create_user(
            username="unassigned@example.test",
            email="unassigned@example.test",
            password=STRONG_PASSWORD,
            is_active=False,
        )
        profile = UserProfile.objects.create(
            user=user,
            phone_number="",
            organization="Test Coal Ltd.",
            requested_role=UserProfile.Role.MINE_SAFETY_OFFICER,
        )
        admin = User.objects.create_superuser(
            username="approval@example.test",
            email="approval@example.test",
            password=STRONG_PASSWORD,
        )
        admin_client = Client()
        admin_client.force_login(admin)

        approved = admin_client.post(
            reverse("account_admin_dashboard"),
            {
                "profile_id": profile.pk,
                "action": "approve",
                "role": UserProfile.Role.MINE_SAFETY_OFFICER,
            },
        )
        self.assertRedirects(approved, reverse("account_admin_dashboard"))
        user.refresh_from_db()
        profile.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertEqual(profile.status, UserProfile.Status.APPROVED)
        self.assertIsNone(profile.assigned_mine_id)
        self.assertFalse(mine_scope(user).exists())
        self.assertContains(admin_client.get(reverse("account_admin_dashboard")), "Active")

        login_client = Client()
        login_response = login_client.post(
            reverse("login"),
            {"email": user.email, "password": STRONG_PASSWORD},
        )
        self.assertRedirects(
            login_response,
            reverse(
                "role_dashboard",
                kwargs={"role_slug": "mine-safety-officer"},
            ),
        )

        assigned = admin_client.post(
            reverse("account_admin_dashboard"),
            {
                "profile_id": profile.pk,
                "action": "assign",
                "role": UserProfile.Role.MINE_SAFETY_OFFICER,
                "mine_id": self.mine.pk,
            },
        )
        self.assertRedirects(assigned, reverse("account_admin_dashboard"))
        profile.refresh_from_db()
        self.assertEqual(profile.assigned_mine, self.mine)

    def test_pending_user_cannot_login_and_api_requires_authentication(self):
        user = self.register_and_verify()
        response = Client().post(
            reverse("login"),
            {"email": user.email, "password": STRONG_PASSWORD},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.wsgi_request.user.is_authenticated)
        self.assertContains(response, "awaiting administrator approval")
        self.assertTrue(AccountAuditLog.objects.filter(event="LOGIN_PENDING").exists())

        api_response = Client().post(
            reverse("api_auth_login"),
            {"email": user.email, "password": STRONG_PASSWORD},
            content_type="application/json",
        )
        self.assertEqual(api_response.status_code, 403)
        self.assertIn("awaiting administrator approval", api_response.data["detail"])

        anonymous = Client()
        self.assertEqual(anonymous.get(reverse("dashboard")).status_code, 302)
        self.assertEqual(anonymous.get(reverse("api_dashboard_summary")).status_code, 403)

    def test_bootstrap_admin_is_idempotent_and_requires_password_rotation(self):
        email = "bootstrap@example.test"
        temporary_password = "bootstrap-" + secrets.token_urlsafe(16)
        with patch.dict(
            os.environ,
            {
                "BOOTSTRAP_ADMIN_EMAIL": email,
                "BOOTSTRAP_ADMIN_PASSWORD": temporary_password,
            },
        ):
            call_command("bootstrap_admin", verbosity=0)
        admin = User.objects.get(email=email)
        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.account_profile.must_change_password)
        self.assertTrue(admin.check_password(temporary_password))
        original_hash = admin.password

        with patch.dict(
            os.environ,
            {
                "BOOTSTRAP_ADMIN_EMAIL": email,
                "BOOTSTRAP_ADMIN_PASSWORD": "a-different-password-that-must-not-be-used",
            },
        ):
            call_command("bootstrap_admin", verbosity=0)
        admin.refresh_from_db()
        self.assertEqual(admin.password, original_hash)
        self.assertEqual(User.objects.filter(email=email).count(), 1)

    def test_initial_admin_must_change_password_before_access(self):
        admin = User.objects.create_superuser(
            username="force-change@example.test",
            email="force-change@example.test",
            password=STRONG_PASSWORD,
        )
        UserProfile.objects.create(
            user=admin,
            phone_number="",
            organization="Test",
            requested_role=UserProfile.Role.DGMS_AUTHORITY,
            status=UserProfile.Status.APPROVED,
            email_verified=True,
            must_change_password=True,
        )
        login_response = Client().post(
            reverse("login"),
            {"email": admin.email, "password": STRONG_PASSWORD},
        )
        self.assertRedirects(login_response, reverse("password_change"))
        client = Client()
        client.force_login(admin)
        response = client.get(reverse("dashboard"))
        self.assertRedirects(response, reverse("password_change"))

        new_password = "Updated!Password#2026-secure"
        changed = client.post(
            reverse("password_change"),
            {
                "old_password": STRONG_PASSWORD,
                "new_password1": new_password,
                "new_password2": new_password,
            },
        )
        self.assertRedirects(changed, reverse("account_admin_dashboard"))
        admin.refresh_from_db()
        admin.account_profile.refresh_from_db()
        self.assertFalse(admin.account_profile.must_change_password)
        self.assertTrue(admin.check_password(new_password))
        self.assertTrue(AccountAuditLog.objects.filter(event="PASSWORD_CHANGED").exists())

    def test_login_has_no_attempt_lockout_and_api_login_requires_csrf(self):
        user = User.objects.create_user(
            username="asha@example.test",
            email="asha@example.test",
            password=STRONG_PASSWORD,
            is_active=True,
        )
        UserProfile.objects.create(
            user=user,
            phone_number="",
            organization="Test",
            requested_role=UserProfile.Role.CONTRACTOR,
            role=UserProfile.Role.CONTRACTOR,
            status=UserProfile.Status.APPROVED,
            email_verified=True,
            assigned_mine=self.mine,
        )
        client = Client()
        for _ in range(5):
            client.post(
                reverse("login"),
                {"email": user.email, "password": "wrong-password"},
            )
        self.assertEqual(
            AccountAuditLog.objects.filter(event="LOGIN_FAILURE").count(), 5
        )
        successful_login = client.post(
            reverse("login"),
            {"email": user.email, "password": STRONG_PASSWORD},
        )
        self.assertRedirects(
            successful_login,
            reverse("role_dashboard", kwargs={"role_slug": "contractor"}),
        )

        csrf_client = Client(enforce_csrf_checks=True)
        response = csrf_client.post(
            reverse("api_auth_login"),
            {"email": user.email, "password": STRONG_PASSWORD},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)

    def test_api_login_and_logout_manage_the_real_session(self):
        user = User.objects.create_user(
            username="session@example.test",
            email="session@example.test",
            password=STRONG_PASSWORD,
            is_active=True,
        )
        UserProfile.objects.create(
            user=user,
            phone_number="",
            organization="Test",
            requested_role=UserProfile.Role.CONTRACTOR,
            role=UserProfile.Role.CONTRACTOR,
            status=UserProfile.Status.APPROVED,
            email_verified=True,
            assigned_mine=self.mine,
        )
        client = Client()
        login_response = client.post(
            reverse("api_auth_login"),
            {"email": user.email, "password": STRONG_PASSWORD},
            content_type="application/json",
        )
        self.assertEqual(login_response.status_code, 200)
        self.assertTrue(login_response.data["authenticated"])
        self.assertEqual(client.get(reverse("api_auth_session")).status_code, 200)

        logout_response = client.post(reverse("api_auth_logout"))
        self.assertEqual(logout_response.status_code, 200)
        self.assertEqual(client.get(reverse("api_auth_session")).status_code, 403)
        self.assertTrue(AccountAuditLog.objects.filter(event="LOGOUT").exists())

    @patch("core.auth_views.send_mail", side_effect=SMTPException("mail unavailable"))
    def test_registration_does_not_succeed_when_email_delivery_fails(self, send_mail_mock):
        with self.assertLogs("core.auth_views", level="ERROR"):
            response = self.client.post(reverse("signup"), self.signup_data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No account was created")
        self.assertFalse(User.objects.filter(email=self.signup_data["email"]).exists())
        self.assertEqual(send_mail_mock.call_count, 1)

    def test_account_management_api_requires_superuser_and_enforces_approval(self):
        user = User.objects.create_user(
            username="managed@example.test",
            email="managed@example.test",
            password=STRONG_PASSWORD,
            is_active=False,
        )
        profile = UserProfile.objects.create(
            user=user,
            phone_number="",
            organization="Test Coal Ltd.",
            requested_role=UserProfile.Role.DGMS_AUTHORITY,
        )
        self.assertEqual(Client().get(reverse("api_admin_users")).status_code, 403)

        ordinary_user = User.objects.create_user(
            username="ordinary@example.test",
            email="ordinary@example.test",
            password=STRONG_PASSWORD,
        )
        ordinary_client = Client()
        ordinary_client.force_login(ordinary_user)
        self.assertEqual(ordinary_client.get(reverse("api_admin_users")).status_code, 403)

        admin = User.objects.create_superuser(
            username="manager@example.test",
            email="manager@example.test",
            password=STRONG_PASSWORD,
        )
        admin_client = Client()
        admin_client.force_login(admin)
        users_response = admin_client.get(reverse("api_admin_users"))
        self.assertEqual(users_response.status_code, 200)
        self.assertNotIn("password", users_response.data["users"][0])

        approval_path = reverse("api_admin_user_action", kwargs={"profile_id": profile.pk})
        denied = admin_client.post(
            approval_path,
            {"action": "approve", "role": UserProfile.Role.DGMS_AUTHORITY},
            content_type="application/json",
        )
        self.assertEqual(denied.status_code, 400)
        profile.email_verified = True
        profile.save(update_fields=["email_verified", "updated_at"])
        approved = admin_client.post(
            approval_path,
            {"action": "approve", "role": UserProfile.Role.DGMS_AUTHORITY},
            content_type="application/json",
        )
        self.assertEqual(approved.status_code, 200)
        user.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertEqual(user.account_profile.role, UserProfile.Role.DGMS_AUTHORITY)
        mismatched_subsidiary_assignment = admin_client.post(
            approval_path,
            {
                "action": "assign",
                "role": UserProfile.Role.SUBSIDIARY_MANAGEMENT,
                "organization": "Other Coal Ltd.",
                "mine_id": self.mine.pk,
            },
            content_type="application/json",
        )
        self.assertEqual(mismatched_subsidiary_assignment.status_code, 400)
        subsidiary_assignment = admin_client.post(
            approval_path,
            {
                "action": "assign",
                "role": UserProfile.Role.SUBSIDIARY_MANAGEMENT,
                "organization": "Test Coal Ltd.",
            },
            content_type="application/json",
        )
        self.assertEqual(subsidiary_assignment.status_code, 200)
        user.account_profile.refresh_from_db()
        self.assertEqual(
            list(mine_scope(user).values_list("pk", flat=True)), [self.mine.pk]
        )

    def test_subsidiary_management_is_scoped_to_operator_mines(self):
        sibling_mine = MineBlock.objects.create(
            name="Sibling Mine",
            code="TST-03",
            region="Test Region",
            state="Test State",
            operator="Test Coal Ltd.",
        )
        user = User.objects.create_user(
            username="subsidiary@example.test",
            email="subsidiary@example.test",
            password=STRONG_PASSWORD,
            is_active=True,
        )
        UserProfile.objects.create(
            user=user,
            phone_number="",
            organization="Test Coal Ltd.",
            requested_role=UserProfile.Role.SUBSIDIARY_MANAGEMENT,
            role=UserProfile.Role.SUBSIDIARY_MANAGEMENT,
            status=UserProfile.Status.APPROVED,
            email_verified=True,
        )
        self.assertEqual(
            set(mine_scope(user).values_list("pk", flat=True)),
            {self.mine.pk, sibling_mine.pk},
        )

    def test_copilot_context_is_limited_to_the_assigned_mine(self):
        user = User.objects.create_user(
            username="scope@example.test",
            email="scope@example.test",
            password=STRONG_PASSWORD,
            is_active=True,
        )
        UserProfile.objects.create(
            user=user,
            phone_number="",
            organization="Test",
            requested_role=UserProfile.Role.CONTRACTOR,
            role=UserProfile.Role.CONTRACTOR,
            status=UserProfile.Status.APPROVED,
            email_verified=True,
            assigned_mine=self.mine,
        )
        context = build_live_mine_context(user)
        self.assertEqual([mine["name"] for mine in context["mines"]], [self.mine.name])

    def test_password_reset_sends_email_and_accepts_one_time_link(self):
        user = User.objects.create_user(
            username="reset@example.test",
            email="reset@example.test",
            password=STRONG_PASSWORD,
            is_active=True,
        )
        UserProfile.objects.create(
            user=user,
            phone_number="",
            organization="Test",
            requested_role=UserProfile.Role.CONTRACTOR,
            role=UserProfile.Role.CONTRACTOR,
            status=UserProfile.Status.APPROVED,
            email_verified=True,
            assigned_mine=self.mine,
        )
        response = self.client.post(
            reverse("password_reset"), {"email": user.email}
        )
        self.assertRedirects(response, reverse("password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)
        match = re.search(
            r"/accounts/password-reset/[^/\s]+/[^/\s]+/", mail.outbox[0].body
        )
        self.assertIsNotNone(match)
        confirm = self.client.get(match.group(0), follow=True)
        self.assertEqual(confirm.status_code, 200)
        reset_path = confirm.request["PATH_INFO"]
        new_password = "Reset!Password#2026-secure"
        result = self.client.post(
            reset_path,
            {"new_password1": new_password, "new_password2": new_password},
        )
        self.assertRedirects(result, reverse("password_reset_complete"))
        user.refresh_from_db()
        self.assertTrue(user.check_password(new_password))
        self.assertTrue(
            AccountAuditLog.objects.filter(event="PASSWORD_RESET_COMPLETED").exists()
        )
