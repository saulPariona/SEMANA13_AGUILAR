"""Throttles con registro (logs de throttling para monitoreo/análisis)."""
import logging

from rest_framework.throttling import AnonRateThrottle, SimpleRateThrottle, UserRateThrottle

logger = logging.getLogger("api.throttling")


class LogThrottleMixin:
    """Escribe en el logger ``api.throttling`` cada petición rechazada con 429."""

    def allow_request(self, request, view):
        permitido = super().allow_request(request, view)
        if not permitido:
            usuario = getattr(request, "user", None)
            logger.warning(
                "throttle scope=%s ip=%s usuario=%s metodo=%s ruta=%s",
                self.scope,
                self.get_ident(request),
                usuario.pk if usuario and usuario.is_authenticated else "anonimo",
                request.method,
                request.path,
            )
        return permitido


class AnonLogThrottle(LogThrottleMixin, AnonRateThrottle):
    """Anónimos / sistemas externos (catálogo público)."""


class UserLogThrottle(LogThrottleMixin, UserRateThrottle):
    """Usuarios autenticados."""


class BurstRateThrottle(LogThrottleMixin, SimpleRateThrottle):
    """Ventana corta por minuto para prevenir scraping (usuario o IP)."""

    scope = "burst"

    def get_cache_key(self, request, view):
        if request.user and request.user.is_authenticated:
            ident = f"user-{request.user.pk}"
        else:
            ident = f"ip-{self.get_ident(request)}"
        return self.cache_format % {"scope": self.scope, "ident": ident}


class CheckoutRateThrottle(BurstRateThrottle):
    """Previene abuso del checkout (Caso 2)."""

    scope = "checkout"


class SearchRateThrottle(BurstRateThrottle):
    """Solo cuenta peticiones que usan ?search= (Caso 2: prevenir scraping de precios)."""

    scope = "search"

    def allow_request(self, request, view):
        if not request.query_params.get("search"):
            return True
        return super().allow_request(request, view)
