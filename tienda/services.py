"""Lógica de negocio del carrito y las órdenes (separada de las vistas)."""
from django.db import IntegrityError, transaction
from django.db.models import F
from rest_framework.exceptions import ValidationError

from .models import Carrito, ItemOrden, Orden, Producto


def obtener_carrito(usuario) -> Carrito:
    """Devuelve el único carrito activo del usuario (lo crea si no existe)."""
    activos = Carrito.objects.filter(usuario=usuario, activo=True)
    carrito = activos.first()
    if carrito is None:
        try:
            with transaction.atomic():
                carrito = Carrito.objects.create(usuario=usuario)
        except IntegrityError:  # carrera entre dos peticiones: el constraint garantiza 1 activo
            carrito = activos.get()
    return carrito


@transaction.atomic
def crear_orden_desde_carrito(carrito: Carrito, direccion_envio: str, metodo_pago: str) -> Orden:
    items = list(carrito.items.select_related("producto__vendedor"))
    if not items:
        raise ValidationError({"carrito": "El carrito está vacío."})

    # Bloquea las filas de producto para evitar sobreventa en eventos (Cyber Wow, Black Friday)
    productos = Producto.objects.select_for_update().in_bulk([i.producto_id for i in items])
    for item in items:
        producto = productos[item.producto_id]
        if item.cantidad > producto.stock:
            raise ValidationError({"stock": f"Stock insuficiente para {producto.nombre} (quedan {producto.stock})."})

    orden = Orden.objects.create(
        usuario=carrito.usuario,
        direccion_envio=direccion_envio,
        metodo_pago=metodo_pago,
        subtotal=carrito.subtotal,
        impuestos=carrito.impuestos,
        descuento=carrito.descuento_cupon,
        total=carrito.total_con_descuento,
        cupon=carrito.cupon.codigo if carrito.cupon and carrito.cupon.vigente else "",
    )
    ItemOrden.objects.bulk_create(
        ItemOrden(
            orden=orden,
            producto=item.producto,
            vendedor=item.producto.vendedor,
            sku=item.producto.sku,
            nombre=item.producto.nombre,
            precio_unitario=item.producto.precio_con_descuento,  # snapshot del precio
            cantidad=item.cantidad,
        )
        for item in items
    )
    for item in items:
        Producto.objects.filter(pk=item.producto_id).update(stock=F("stock") - item.cantidad)

    carrito.activo = False
    carrito.save(update_fields=["activo"])
    return orden


@transaction.atomic
def cancelar_orden(orden: Orden) -> Orden:
    for item in orden.items.all():
        if item.producto_id:
            Producto.objects.filter(pk=item.producto_id).update(stock=F("stock") + item.cantidad)
    orden.estado = Orden.Estado.CANCELADA
    orden.save(update_fields=["estado"])
    return orden
