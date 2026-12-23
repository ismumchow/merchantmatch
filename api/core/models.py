import hashlib
import secrets

from django.db import models


class ApiKey(models.Model):
    """An API credential. Only the SHA-256 of the key is stored; the plaintext is shown once."""

    name = models.CharField(max_length=100)
    key_hash = models.CharField(max_length=64, unique=True)
    prefix = models.CharField(max_length=8)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return f"{self.name} ({self.prefix}…)"

    @staticmethod
    def hash(plaintext: str) -> str:
        return hashlib.sha256(plaintext.encode("utf-8")).hexdigest()

    @classmethod
    def generate(cls, name: str) -> tuple["ApiKey", str]:
        plaintext = secrets.token_urlsafe(32)
        key = cls.objects.create(name=name, key_hash=cls.hash(plaintext), prefix=plaintext[:8])
        return key, plaintext
