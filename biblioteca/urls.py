"""Rutas del Caso 1 (se registran en el router común de /api/)."""
from .views import (
    AutorViewSet,
    LibroViewSet,
    PrestamoViewSet,
    RevistaViewSet,
    SolicitudAdquisicionViewSet,
    UsuarioViewSet,
)


def registrar(router):
    router.register("libros", LibroViewSet, basename="libro")
    router.register("autores", AutorViewSet, basename="autor")
    router.register("revistas", RevistaViewSet, basename="revista")
    router.register("prestamos", PrestamoViewSet, basename="prestamo")
    router.register("usuarios", UsuarioViewSet, basename="lector")
    router.register("adquisiciones", SolicitudAdquisicionViewSet, basename="adquisicion")
