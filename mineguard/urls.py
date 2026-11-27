from django.contrib import admin
from django.contrib.auth.views import (
    PasswordResetCompleteView,
    PasswordResetDoneView,
)
from django.urls import include, path
from core.auth_views import (
    BrandedPasswordChangeView,
    BrandedPasswordResetConfirmView,
    BrandedPasswordResetView,
    EmailLoginView,
    admin_dashboard_view,
    logout_view,
    registration_pending_view,
    resend_verification_view,
    role_dashboard_view,
    signup_view,
    verify_email_view,
)

urlpatterns = [
    path("login/", EmailLoginView.as_view(), name="login"),
    path("logout/", logout_view, name="logout"),
    path("signup/", signup_view, name="signup"),
    path("signup/pending/", registration_pending_view, name="registration_pending"),
    path("signup/resend-verification/", resend_verification_view, name="resend_verification"),
    path("signup/verify/<uidb64>/<token>/", verify_email_view, name="verify_email"),
    path("accounts/password-change/", BrandedPasswordChangeView.as_view(), name="password_change"),
    path("accounts/password-reset/", BrandedPasswordResetView.as_view(), name="password_reset"),
    path("accounts/password-reset/done/", PasswordResetDoneView.as_view(
        template_name="registration/password_reset_done.html"), name="password_reset_done"),
    path("accounts/password-reset/<uidb64>/<token>/", BrandedPasswordResetConfirmView.as_view(),
        name="password_reset_confirm"),
    path("accounts/password-reset/complete/", PasswordResetCompleteView.as_view(
        template_name="registration/password_reset_complete.html"), name="password_reset_complete"),
    path("accounts/admin-dashboard/", admin_dashboard_view, name="account_admin_dashboard"),
    path("dashboard/role/<slug:role_slug>/", role_dashboard_view, name="role_dashboard"),
    path("admin/", admin.site.urls),
    path("", include("core.urls")),
]

