"""Logs de auditoría para operaciones de escritura en la API."""
import logging

logger = logging.getLogger("api.auditoria")


def auditar(request, accion, objeto, **extra):
    usuario = request.user if request.user.is_authenticated else None
    detalle = " ".join(f"{k}={v}" for k, v in extra.items())
    logger.info(
        "accion=%s modelo=%s id=%s usuario=%s ip=%s %s",
        accion,
        objeto.__class__.__name__,
        getattr(objeto, "pk", None),
        usuario.username if usuario else "anonimo",
        request.META.get("REMOTE_ADDR"),
        detalle,
    )


class AuditoriaMixin:
    """Mixin para ModelViewSet: registra create / update / destroy."""

    def perform_create(self, serializer):
        super().perform_create(serializer)
        auditar(self.request, "crear", serializer.instance)

    def perform_update(self, serializer):
        super().perform_update(serializer)
        auditar(self.request, "actualizar", serializer.instance)

    def perform_destroy(self, instance):
        auditar(self.request, "eliminar", instance)
        super().perform_destroy(instance)
