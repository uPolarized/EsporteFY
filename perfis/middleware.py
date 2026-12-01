from datetime import timedelta

from django.conf import settings
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from app.utils import get_client_ip

from .consent import LGPD_SESSION_VERIFIED_KEY, has_required_consents

SESSION_METADATA_REFRESH = timedelta(minutes=5)


class RequireTwoFactorMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if self._is_exempt_path(request.path):
            return self.get_response(request)

        user = getattr(request, "user", None)
        if not user or not user.is_authenticated:
            return self.get_response(request)

        if request.session.get("2fa_login_pending"):
            privacy = getattr(user, "privacy_settings", None)
            if getattr(privacy, "two_factor_email_enabled", False):
                return redirect("account_2fa_verify")
            request.session.pop("2fa_login_pending", None)

        return self.get_response(request)

    @staticmethod
    def _is_exempt_path(path):
        if path.startswith(settings.STATIC_URL) or path.startswith(settings.MEDIA_URL):
            return True
        verify_url = reverse("account_2fa_verify")
        logout_url = reverse("account_logout")
        return path in {verify_url, logout_url} or path.startswith("/accounts/logout/")


class RequireLgpdConsentMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if self._is_exempt_path(request.path):
            return self.get_response(request)

        user = getattr(request, "user", None)
        if not user or not user.is_authenticated:
            return self.get_response(request)

        if request.session.get(LGPD_SESSION_VERIFIED_KEY) == user.id:
            return self.get_response(request)

        if has_required_consents(user):
            request.session[LGPD_SESSION_VERIFIED_KEY] = user.id
            return self.get_response(request)

        return redirect(f"{reverse('lgpd_hub')}?tab=meus-dados")

    @staticmethod
    def _is_exempt_path(path):
        if path.startswith(settings.STATIC_URL) or path.startswith(settings.MEDIA_URL):
            return True

        exempt_prefixes = (
            "/accounts/",
            "/lgpd/",
            "/admin/",
        )
        return path.startswith(exempt_prefixes)


class TrackSessionSecurityMetadataMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith((settings.STATIC_URL, settings.MEDIA_URL)):
            return self.get_response(request)

        user = getattr(request, 'user', None)
        if user and user.is_authenticated:
            ip = get_client_ip(request) or ''
            user_agent = (request.META.get('HTTP_USER_AGENT', '') or '')[:255]
            agora = timezone.now()
            ultimo_registro = parse_datetime(request.session.get('_device_last_seen') or '')

            mudou = (
                request.session.get('_device_ip') != ip
                or request.session.get('_device_ua') != user_agent
            )
            if mudou or ultimo_registro is None or agora - ultimo_registro > SESSION_METADATA_REFRESH:
                request.session['_device_ip'] = ip
                request.session['_device_ua'] = user_agent
                request.session['_device_last_seen'] = agora.isoformat()

        return self.get_response(request)
