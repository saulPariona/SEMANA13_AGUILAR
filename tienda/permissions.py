"""Permisos por actor del Caso 2.

Administrador -> user.is_staff          Vendedor -> Vendedor.aprobado
Cliente       -> usuario autenticado    Invitado -> anónimo (solo catálogo)
"""
from rest_framework import permissions

from .models import compra_verificada


def es_admin(user) -> bool:
    return bool(user and user.is_authenticated and user.is_staff)


def vendedor_de(user):
    if not (user and user.is_authenticated):
        return None
    vendedor = getattr(user, "vendedor", None)
    return vendedor if vendedor and vendedor.aprobado else None


class PuedeVender(permissions.BasePermission):
    """Custom permission: vendedor aprobado del marketplace (o admin)."""

    message = "Debe ser un vendedor aprobado del marketplace."

    def has_permission(self, request, view):
        return es_admin(request.user) or vendedor_de(request.user) is not None


class ProductoPermiso(permissions.BasePermission):
    """Lectura pública; crear admin/vendedor; editar propio o admin; eliminar solo admin."""

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        if request.method == "DELETE":
            return permissions.IsAdminUser().has_permission(request, view)
        return PuedeVender().has_permission(request, view)

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS or es_admin(request.user):
            return True
        vendedor = vendedor_de(request.user)
        return vendedor is not None and obj.vendedor_id == vendedor.pk


class IsOwnerOrReadOnly(permissions.BasePermission):
    """Reseñas/órdenes: lectura libre; escritura del propietario o admin."""

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        return es_admin(request.user) or obj.usuario_id == request.user.pk


class EsCompradorVerificado(permissions.BasePermission):
    """Custom permission: solo quien compró el producto puede reseñarlo."""

    message = "Solo puede reseñar productos que haya comprado (orden pagada, enviada o entregada)."

    def has_permission(self, request, view):
        if request.method != "POST":
            return True
        producto_id = request.data.get("producto") or view.kwargs.get("pk")
        try:
            producto_id = int(producto_id)
        except (TypeError, ValueError):
            return True  # el serializer reporta el campo faltante o inválido
        return compra_verificada(request.user.pk, producto_id)


class PuedeGestionarOrden(permissions.BasePermission):
    """Actualizar estado: admin o vendedor de algún producto de la orden."""

    message = "Solo el administrador o el vendedor del producto pueden actualizar el estado."

    def has_object_permission(self, request, view, obj):
        if es_admin(request.user):
            return True
        vendedor = vendedor_de(request.user)
        return vendedor is not None and obj.items.filter(vendedor=vendedor).exists()
