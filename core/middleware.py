from django.http import JsonResponse
from django.shortcuts import redirect
from django.urls import reverse

from .authz import account_profile


class PasswordChangeRequiredMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user and user.is_authenticated:
            profile = account_profile(user)
            if profile and profile.must_change_password:
                allowed_paths = {
                    reverse("password_change"),
                    reverse("logout"),
                }
                if request.path not in allowed_paths:
                    if request.path.startswith("/api/"):
                        return JsonResponse(
                            {"detail": "Change your password before continuing."},
                            status=403,
                        )
                    return redirect("password_change")
        return self.get_response(request)
