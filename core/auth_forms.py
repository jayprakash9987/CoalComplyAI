import re

from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.utils.translation import gettext_lazy as _

from .authz import account_profile
from .models import UserProfile

User = get_user_model()


class EmailAuthenticationForm(AuthenticationForm):
    email = forms.EmailField(
        label=_("Official email address"),
        widget=forms.EmailInput(attrs={"autocomplete": "username", "autofocus": True}),
    )
    remember_me = forms.BooleanField(required=False, initial=False)

    def __init__(self, request=None, *args, **kwargs):
        super().__init__(request, *args, **kwargs)
        self.fields.pop("username", None)
        self.auth_attempted = False
        self.login_email = ""
        self.pending_user = None

    def clean(self):
        email = self.cleaned_data.get("email", "").strip().casefold()
        password = self.cleaned_data.get("password", "")
        self.login_email = email
        if not email or not password:
            return super().clean()

        user = User.objects.filter(email__iexact=email).first()
        self.cleaned_data["username"] = user.get_username() if user else email
        self.auth_attempted = True
        profile = account_profile(user) if user else None
        if (
            user
            and profile
            and profile.status == UserProfile.Status.PENDING
            and user.check_password(password)
        ):
            self.pending_user = user
            self.auth_attempted = False
            if settings.EMAIL_VERIFICATION_REQUIRED and not profile.email_verified:
                message = _(
                    "Verify your email and wait for administrator approval before signing in."
                )
            else:
                message = _(
                    "Your registration is awaiting administrator approval. You can sign in after it is approved."
                )
            raise ValidationError(message, code="account_pending")
        return super().clean()


class SignupForm(forms.Form):
    full_name = forms.CharField(max_length=150)
    email = forms.EmailField(max_length=254)
    phone_number = forms.CharField(max_length=24)
    organization = forms.CharField(max_length=180)
    requested_mine = forms.CharField(max_length=180, required=False)
    requested_role = forms.ChoiceField(choices=UserProfile.Role.choices)
    password = forms.CharField(
        strip=False, widget=forms.PasswordInput(attrs={"autocomplete": "new-password"})
    )
    confirm_password = forms.CharField(
        strip=False, widget=forms.PasswordInput(attrs={"autocomplete": "new-password"})
    )

    def clean_email(self):
        email = self.cleaned_data["email"].strip().casefold()
        if len(email) > 150:
            raise ValidationError(_("Email addresses must be 150 characters or fewer."))
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError(_("An account with this email address already exists."))
        return email

    def clean_phone_number(self):
        phone = self.cleaned_data["phone_number"].strip()
        if not re.fullmatch(r"\+?[0-9\s()\-]{7,24}", phone):
            raise ValidationError(_("Enter a valid phone number."))
        return phone

    def clean(self):
        cleaned = super().clean()
        password = cleaned.get("password")
        confirm_password = cleaned.get("confirm_password")
        if password and confirm_password and password != confirm_password:
            self.add_error("confirm_password", _("The passwords do not match."))
        if password and cleaned.get("email"):
            first_name, _, last_name = cleaned.get("full_name", "").strip().partition(" ")
            candidate = User(
                username=cleaned["email"],
                email=cleaned["email"],
                first_name=first_name,
                last_name=last_name,
            )
            try:
                validate_password(password, candidate)
            except ValidationError as error:
                self.add_error("password", error)
        return cleaned

    def create_account(self):
        email = self.cleaned_data["email"]
        first_name, _, last_name = self.cleaned_data["full_name"].strip().partition(" ")
        try:
            user = User.objects.create_user(
                username=email,
                email=email,
                password=self.cleaned_data["password"],
                first_name=first_name,
                last_name=last_name,
                is_active=False,
            )
        except IntegrityError:
            raise ValidationError(
                {"email": _("An account with this email address already exists.")}
            )
        UserProfile.objects.create(
            user=user,
            phone_number=self.cleaned_data["phone_number"],
            organization=self.cleaned_data["organization"].strip(),
            requested_mine=self.cleaned_data["requested_mine"].strip(),
            requested_role=self.cleaned_data["requested_role"],
        )
        return user


class ResendVerificationForm(forms.Form):
    email = forms.EmailField()

    def clean_email(self):
        return self.cleaned_data["email"].strip().casefold()
