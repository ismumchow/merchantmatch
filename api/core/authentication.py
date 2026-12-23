from datetime import timedelta

from django.utils import timezone
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed

from .models import ApiKey

HEADER = "HTTP_X_API_KEY"
LAST_USED_WRITE_INTERVAL = timedelta(seconds=60)


class ApiKeyAuthentication(BaseAuthentication):
    """Authenticate with `X-Api-Key`. `request.auth` becomes the ApiKey row; there is no user."""

    def authenticate(self, request):
        plaintext = request.META.get(HEADER)
        if not plaintext:
            return None
        key = ApiKey.objects.filter(key_hash=ApiKey.hash(plaintext), is_active=True).first()
        if key is None:
            raise AuthenticationFailed("Invalid or inactive API key.")
        self._touch(key)
        return (None, key)

    def authenticate_header(self, request):
        # Makes DRF return 401 (not 403) when credentials are missing.
        return "Api-Key"

    @staticmethod
    def _touch(key: ApiKey) -> None:
        now = timezone.now()
        if key.last_used_at is None or now - key.last_used_at > LAST_USED_WRITE_INTERVAL:
            ApiKey.objects.filter(pk=key.pk).update(last_used_at=now)
