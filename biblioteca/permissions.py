"""Permisos por actor del Caso 1.

Administrador  -> user.is_staff (IsAdminUser de DRF)
Bibliotecario  -> grupo "Bibliotecario"
Estudiante / Docente / Investigador -> PerfilLector.tipo
Sistema externo -> anónimo, solo lectura del catálogo público
"""
from django.contrib.auth import get_user_model
from rest_framework import permissions

from .models import GRUPO_BIBLIOTECARIO, MAX_PRESTAMOS_ACTIVOS, Prestamo

User = get_user_model()


def es_admin(user) -> bool:
    return bool(user and user.is_authenticated and user.is_staff)


def es_bibliotecario(user) -> bool:
    if not (user and user.is_authenticated):
        return False
    return es_admin(user) or user.groups.filter(name=GRUPO_BIBLIOTECARIO).exists()


def tiene_permisos_extendidos(user) -> bool:
    perfil = getattr(user, "perfil_lector", None) if user and user.is_authenticated else None
    return es_admin(user) or bool(perfil and perfil.permisos_extendidos and perfil.carnet_activo)


class EsBibliotecarioOAdmin(permissions.BasePermission):
    message = "Solo el personal de biblioteca (bibliotecario o administrador) puede realizar esta acción."

    def has_permission(self, request, view):
        return es_bibliotecario(request.user)


class CatalogoPermiso(permissions.BasePermission):
    """Lectura pública; crear/editar bibliotecario o admin; eliminar solo admin."""

    message = "No tiene permisos sobre el catálogo."

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        if request.method == "DELETE":
            return permissions.IsAdminUser().has_permission(request, view)
        return es_bibliotecario(request.user)


class EsDocenteOInvestigador(permissions.BasePermission):
    message = "Solo docentes e investigadores con carnet activo pueden reservar o solicitar adquisiciones."

    def has_permission(self, request, view):
        return tiene_permisos_extendidos(request.user)


class IsOwnerOrReadOnly(permissions.BasePermission):
    """Lectura para todos; modificación solo del propio recurso (o admin)."""

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        propietario = obj if isinstance(obj, User) else getattr(obj, "usuario", None)
        return es_admin(request.user) or propietario == request.user


class EsPropietarioOPersonal(permissions.BasePermission):
    """Consultar un préstamo: su propietario, bibliotecario o admin."""

    def has_object_permission(self, request, view, obj):
        return obj.usuario_id == request.user.pk or es_bibliotecario(request.user)


class PuedeCrearPrestamo(permissions.BasePermission):
    """Custom permission: el lector destino no debe superar 5 préstamos activos."""

    message = f"El usuario ya tiene {MAX_PRESTAMOS_ACTIVOS} préstamos activos; debe devolver alguno antes."

    def has_permission(self, request, view):
        if request.method != "POST" or getattr(view, "action", None) != "create":
            return True
        usuario_id = request.data.get("usuario")
        if not usuario_id:
            return True  # el serializer devolverá el error de campo requerido
        try:
            usuario_id = int(usuario_id)
        except (TypeError, ValueError):
            return True
        return Prestamo.objects.activos().filter(usuario_id=usuario_id).count() < MAX_PRESTAMOS_ACTIVOS
