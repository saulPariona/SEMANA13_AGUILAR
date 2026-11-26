"""Rutas del Caso 2 (se registran en el router común de /api/)."""
from .views import (
    CarritoViewSet,
    CategoriaViewSet,
    OrdenViewSet,
    ProductoViewSet,
    ResenaAliasViewSet,
    ResenaViewSet,
    VendedorViewSet,
)


def registrar(router):
    router.register("productos", ProductoViewSet, basename="tm-producto")
    router.register("categorias", CategoriaViewSet, basename="tm-categoria")
    router.register("vendedores", VendedorViewSet, basename="tm-vendedor")
    router.register("carrito", CarritoViewSet, basename="tm-carrito")
    router.register("ordenes", OrdenViewSet, basename="tm-orden")
    router.register("reseñas", ResenaViewSet, basename="tm-resena")
    router.register("resenas", ResenaAliasViewSet, basename="tm-resena-ascii")
