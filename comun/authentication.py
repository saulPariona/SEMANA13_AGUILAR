"""Autenticación por token con expiración (RNF Seguridad: tokens con expiración)."""
from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from rest_framework import exceptions
from rest_framework.authentication import TokenAuthentication


def token_expirado(token) -> bool:
    horas = getattr(settings, "TOKEN_EXPIRATION_HOURS", 24)
    return token.created < timezone.now() - timedelta(hours=horas)


class ExpiringTokenAuthentication(TokenAuthentication):
    """TokenAuthentication de DRF que rechaza tokens más antiguos que TOKEN_EXPIRATION_HOURS.

    Header: ``Authorization: Token <clave>``. Al estar basada en token (y no en cookie),
    DRF no aplica CSRF a estas peticiones: los endpoints de API quedan exentos de CSRF,
    mientras que el admin web (sesión) lo mantiene.
    """

    def authenticate_credentials(self, key):
        user, token = super().authenticate_credentials(key)
        if token_expirado(token):
            token.delete()
            raise exceptions.AuthenticationFailed("El token ha expirado. Solicite uno nuevo en /api/auth/token/.")
        return user, token
