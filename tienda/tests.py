"""Tests del Caso 2. Cada test hace menos de 10 peticiones por actor (límite de throttling del enunciado)."""
from datetime import timedelta
from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from . import services
from .models import Carrito, Categoria, Cupon, ItemOrden, Orden, Producto, Resena, Vendedor

User = get_user_model()


class BaseTienda(APITestCase):
    def setUp(self):
        cache.clear()
        self.admin = User.objects.create_user("owner", password="x", is_staff=True)
        self.cliente = User.objects.create_user("cliente", password="x")
        self.otro_cliente = User.objects.create_user("cliente2", password="x")
        self.u_vendedor = User.objects.create_user("gamerzone", password="x")
        self.vendedor = Vendedor.objects.create(usuario=self.u_vendedor, nombre_tienda="GamerZone", ruc="20111111111", aprobado=True)
        self.u_otro_vendedor = User.objects.create_user("celulandia", password="x")
        self.otro_vendedor = Vendedor.objects.create(usuario=self.u_otro_vendedor, nombre_tienda="Celulandia", ruc="20222222222", aprobado=True)
        self.laptops = Categoria.objects.create(nombre="Laptops", slug="laptops", descripcion="Portátiles")
        self.celulares = Categoria.objects.create(nombre="Smartphones", slug="smartphones")
        self.dell = Producto.objects.create(sku="LAP-DELL", nombre="Laptop Dell G15 Gaming", descripcion="gaming laptop RTX",
                                            marca="Dell", categoria=self.laptops, precio=Decimal("4000.00"), descuento=10,
                                            stock=5, vendedor=self.vendedor, especificaciones={"ram": "16 GB"})
        self.lenovo = Producto.objects.create(sku="LAP-LEN", nombre="Lenovo IdeaPad", descripcion="ultrabook",
                                              marca="Lenovo", categoria=self.laptops, precio=Decimal("1500.00"), stock=0,
                                              vendedor=self.vendedor)
        self.samsung = Producto.objects.create(sku="CEL-SAM", nombre="Samsung A55", descripcion="smartphone",
                                               marca="Samsung", categoria=self.celulares, precio=Decimal("1000.00"),
                                               stock=10, vendedor=self.otro_vendedor)
        Cupon.objects.create(codigo="CYBERWOW", porcentaje=10)

    def _orden(self, usuario, producto, estado=Orden.Estado.PAGADA, cantidad=1):
        orden = Orden.objects.create(usuario=usuario, direccion_envio="Av. Arequipa 123, Lima", metodo_pago="culqi",
                                     estado=estado, subtotal=producto.precio, impuestos=0, total=producto.precio)
        ItemOrden.objects.create(orden=orden, producto=producto, vendedor=producto.vendedor, sku=producto.sku,
                                 nombre=producto.nombre, precio_unitario=producto.precio_con_descuento, cantidad=cantidad)
        return orden


class ProductoTests(BaseTienda):
    def test_detalle_campos_calculados_nested_e_hipervinculos(self):
        Resena.objects.create(usuario=self.cliente, producto=self.dell, calificacion=5, titulo="a", comentario="b")
        Resena.objects.create(usuario=self.otro_cliente, producto=self.dell, calificacion=4, titulo="a", comentario="b")
        r = self.client.get(f"/api/productos/{self.dell.pk}/")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(Decimal(r.data["precio_con_descuento"]), Decimal("3600.00"))
        self.assertEqual(r.data["rating_promedio"], 4.5)
        self.assertTrue(r.data["disponible"])
        self.assertEqual(r.data["categoria"]["slug"], "laptops")
        self.assertEqual(r.data["especificaciones"], {"ram": "16 GB"})
        self.assertTrue(r.data["vendedor"].endswith(f"/api/vendedores/{self.vendedor.pk}/"))
        self.assertIn("/rese", r.data["reseñas"])
        listado = self.client.get("/api/productos/").data["results"][0]
        self.assertNotIn("especificaciones", listado)  # listado liviano

    def test_filtros_avanzados_y_ordenamiento(self):
        def skus(url):
            return [p["sku"] for p in self.client.get(url).data["results"]]

        self.assertEqual(set(skus("/api/productos/?categoria=laptops")), {"LAP-DELL", "LAP-LEN"})
        self.assertEqual(skus("/api/productos/?marca=dell"), ["LAP-DELL"])
        self.assertEqual(set(skus("/api/productos/?precio_min=500&precio_max=2000")), {"LAP-LEN", "CEL-SAM"})
        self.assertNotIn("LAP-LEN", skus("/api/productos/?disponible=true"))
        self.assertEqual(skus("/api/productos/?search=gaming laptop"), ["LAP-DELL"])
        self.assertEqual(skus("/api/productos/?ordering=-precio")[0], "LAP-DELL")
        Producto.objects.filter(pk=self.lenovo.pk).update(fecha_creacion=timezone.now() + timedelta(minutes=5))
        self.assertEqual(skus("/api/productos/?ordering=-fecha_creacion")[0], "LAP-LEN")

    def test_ordenar_por_rating(self):
        Resena.objects.create(usuario=self.cliente, producto=self.samsung, calificacion=5, titulo="a", comentario="b")
        Resena.objects.create(usuario=self.cliente, producto=self.dell, calificacion=2, titulo="a", comentario="b")
        r = self.client.get("/api/productos/?ordering=-rating_promedio&disponible=true")
        self.assertEqual([p["sku"] for p in r.data["results"]], ["CEL-SAM", "LAP-DELL"])

    def test_permisos_crud(self):
        datos = {"sku": "gpu-4070", "nombre": "RTX 4070", "descripcion": "GPU", "marca": "NVIDIA",
                 "categoria_id": self.laptops.pk, "precio": "3199.00", "stock": 3,
                 "especificaciones": {"vram": "12 GB"}, "imagenes_urls": ["https://cdn.tecnomarket.pe/a.jpg"]}
        self.assertEqual(self.client.post("/api/productos/", datos).status_code, status.HTTP_401_UNAUTHORIZED)
        self.client.force_authenticate(self.cliente)
        self.assertEqual(self.client.post("/api/productos/", datos).status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_authenticate(self.u_vendedor)
        creado = self.client.post("/api/productos/", datos)
        self.assertEqual(creado.status_code, status.HTTP_201_CREATED, creado.data)
        self.assertEqual(creado.data["sku"], "GPU-4070")
        self.assertEqual(creado.data["vendedor_nombre"], "GamerZone")
        self.assertEqual(len(creado.data["imagenes"]), 1)
        url = f"/api/productos/{creado.data['id']}/"
        self.assertEqual(self.client.patch(url, {"descuento": 15}).status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.delete(url).status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_authenticate(self.u_otro_vendedor)
        self.assertEqual(self.client.patch(url, {"precio": "1.00"}).status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.delete(url).status_code, status.HTTP_204_NO_CONTENT)

    def test_vendedor_no_aprobado_no_puede_vender(self):
        self.vendedor.aprobado = False
        self.vendedor.save()
        self.client.force_authenticate(self.u_vendedor)
        r = self.client.post("/api/productos/", {"sku": "X1", "nombre": "X", "descripcion": "x", "marca": "x",
                                                 "categoria_id": self.laptops.pk, "precio": "10.00"})
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)


class CarritoTests(BaseTienda):
    def setUp(self):
        super().setUp()
        self.client.force_authenticate(self.cliente)

    def test_flujo_carrito_y_totales(self):
        self.assertEqual(self.client.get("/api/carrito/").data["cantidad_items"], 0)
        r = self.client.post("/api/carrito/agregar/", {"producto": self.dell.pk, "cantidad": 2})
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        r = self.client.post("/api/carrito/agregar/", {"producto": self.samsung.pk})
        self.assertEqual(r.data["cantidad_items"], 3)
        self.assertEqual(Decimal(r.data["subtotal"]), Decimal("8200.00"))  # 2*3600 + 1000
        self.assertEqual(Decimal(r.data["impuestos"]), Decimal("1476.00"))
        self.assertEqual(Decimal(r.data["total"]), Decimal("9676.00"))
        r = self.client.post("/api/carrito/aplicar-cupon/", {"codigo": "cyberwow"})
        self.assertEqual(Decimal(r.data["total_con_descuento"]), Decimal("8708.40"))
        r = self.client.post("/api/carrito/actualizar/", {"producto": self.dell.pk, "cantidad": 1})
        self.assertEqual(r.data["cantidad_items"], 2)
        r = self.client.post("/api/carrito/eliminar/", {"producto": self.samsung.pk})
        self.assertEqual(len(r.data["items"]), 1)
        r = self.client.post("/api/carrito/vaciar/")
        self.assertEqual(r.data["items"], [])
        self.assertIsNone(r.data["cupon"])

    def test_validaciones_stock_y_cupon(self):
        r = self.client.post("/api/carrito/agregar/", {"producto": self.dell.pk, "cantidad": 6})
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("cantidad", r.data)
        self.client.post("/api/carrito/agregar/", {"producto": self.dell.pk, "cantidad": 5})
        r = self.client.post("/api/carrito/agregar/", {"producto": self.dell.pk, "cantidad": 1})  # 5 + 1 > stock
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        r = self.client.post("/api/carrito/actualizar/", {"producto": self.samsung.pk, "cantidad": 1})
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)  # no está en el carrito
        self.assertEqual(self.client.post("/api/carrito/aplicar-cupon/", {"codigo": "FALSO"}).status_code, 400)
        self.assertEqual(self.client.post("/api/carrito/checkout/", {"direccion_envio": "corta", "metodo_pago": "yape"}).status_code, 400)

    def test_un_solo_carrito_activo(self):
        carrito = services.obtener_carrito(self.cliente)
        self.assertEqual(services.obtener_carrito(self.cliente).pk, carrito.pk)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Carrito.objects.create(usuario=self.cliente, activo=True)

    def test_carrito_requiere_autenticacion(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get("/api/carrito/").status_code, status.HTTP_401_UNAUTHORIZED)

    def test_checkout_crea_orden_con_snapshot(self):
        self.client.post("/api/carrito/agregar/", {"producto": self.dell.pk, "cantidad": 2})
        r = self.client.post("/api/carrito/checkout/", {"direccion_envio": "Jr. Ica 450, Huancayo", "metodo_pago": "culqi"})
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        self.assertEqual(r.data["estado"], "pendiente")
        self.assertEqual(Decimal(r.data["total"]), Decimal("8496.00"))
        self.assertIn("desde", r.data["tiempo_estimado_entrega"])
        self.dell.refresh_from_db()
        self.assertEqual(self.dell.stock, 3)
        # el precio del producto cambia, pero la orden conserva el precio histórico
        self.dell.precio = Decimal("9999.00")
        self.dell.save()
        detalle = self.client.get(f"/api/ordenes/{r.data['id']}/").data
        self.assertEqual(Decimal(detalle["items"][0]["precio_unitario"]), Decimal("3600.00"))
        self.assertEqual(self.client.get("/api/carrito/").data["items"], [])  # nuevo carrito vacío
        self.assertEqual(self.client.post("/api/ordenes/", {"direccion_envio": "Jr. Ica 450, Huancayo",
                                                            "metodo_pago": "culqi"}).status_code, 400)  # vacío


class OrdenTests(BaseTienda):
    def test_crear_orden_desde_carrito_y_mis_ordenes(self):
        self.client.force_authenticate(self.cliente)
        self.client.post("/api/carrito/agregar/", {"producto": self.samsung.pk, "cantidad": 1})
        r = self.client.post("/api/ordenes/", {"direccion_envio": "Av. Larco 1150, Miraflores", "metodo_pago": "niubiz"})
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self._orden(self.otro_cliente, self.samsung)
        r = self.client.get("/api/ordenes/mis-ordenes/")
        self.assertEqual(r.data["count"], 1)
        self.assertEqual(self.client.get("/api/ordenes/").data["count"], 1)  # no ve órdenes ajenas

    def test_cancelar_solo_pendiente_y_restock(self):
        pendiente = self._orden(self.cliente, self.samsung, Orden.Estado.PENDIENTE, cantidad=2)
        pagada = self._orden(self.cliente, self.samsung)
        self.client.force_authenticate(self.otro_cliente)
        self.assertEqual(self.client.post(f"/api/ordenes/{pendiente.pk}/cancelar/").status_code, 404)
        self.client.force_authenticate(self.cliente)
        r = self.client.post(f"/api/ordenes/{pendiente.pk}/cancelar/")
        self.assertEqual(r.data["estado"], "cancelada")
        self.samsung.refresh_from_db()
        self.assertEqual(self.samsung.stock, 12)
        self.assertEqual(self.client.post(f"/api/ordenes/{pagada.pk}/cancelar/").status_code, 400)

    def test_flujo_de_estados_y_numero_seguimiento(self):
        orden = self._orden(self.cliente, self.dell, Orden.Estado.PENDIENTE)
        url = f"/api/ordenes/{orden.pk}/"
        self.client.force_authenticate(self.cliente)
        self.assertEqual(self.client.patch(url, {"estado": "pagada"}).status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_authenticate(self.u_otro_vendedor)  # no vende productos de esta orden
        self.assertEqual(self.client.patch(url, {"estado": "pagada"}).status_code, status.HTTP_404_NOT_FOUND)
        self.client.force_authenticate(self.u_vendedor)
        self.assertEqual(self.client.patch(url, {"estado": "entregada"}).status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.client.patch(url, {"estado": "pagada"}).data["numero_seguimiento"], "")
        enviada = self.client.patch(url, {"estado": "enviada"})
        self.assertEqual(enviada.status_code, status.HTTP_200_OK)
        self.assertTrue(enviada.data["numero_seguimiento"].startswith("TM-"))
        self.assertEqual(self.client.put(url, {"estado": "entregada"}).status_code, status.HTTP_405_METHOD_NOT_ALLOWED)


class ResenaTests(BaseTienda):
    def test_solo_comprador_verificado_puede_resenar(self):
        datos = {"producto": self.dell.pk, "calificacion": 5, "titulo": "Excelente", "comentario": "Muy rápida"}
        self.client.force_authenticate(self.cliente)
        self.assertEqual(self.client.post("/api/reseñas/", datos).status_code, status.HTTP_403_FORBIDDEN)
        self._orden(self.cliente, self.dell)
        r = self.client.post("/api/reseñas/", datos)
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        self.assertTrue(r.data["es_compra_verificada"])
        self.assertEqual(self.client.post("/api/reseñas/", datos).status_code, status.HTTP_400_BAD_REQUEST)  # duplicada

    def test_calificacion_entre_1_y_5(self):
        self._orden(self.cliente, self.dell)
        self.client.force_authenticate(self.cliente)
        r = self.client.post("/api/resenas/", {"producto": self.dell.pk, "calificacion": 6, "titulo": "x", "comentario": "x"})
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("calificacion", r.data)

    def test_listar_publico_eliminar_propio_y_action_en_productos(self):
        resena = Resena.objects.create(usuario=self.cliente, producto=self.dell, calificacion=4, titulo="t", comentario="c")
        self.assertEqual(self.client.get("/api/reseñas/").data["count"], 1)
        r = self.client.get(f"/api/productos/{self.dell.pk}/reseñas/")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data["results"][0]["id"], resena.pk)
        self.client.force_authenticate(self.otro_cliente)
        self.assertEqual(self.client.delete(f"/api/reseñas/{resena.pk}/").status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_authenticate(self.cliente)
        self.assertEqual(self.client.delete(f"/api/reseñas/{resena.pk}/").status_code, status.HTTP_204_NO_CONTENT)


class SeguridadTiendaTests(BaseTienda):
    def test_jwt_para_mobile(self):
        r = self.client.post("/api/auth/jwt/", {"username": "cliente", "password": "x"})
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
        self.assertEqual(self.client.get("/api/carrito/").status_code, status.HTTP_200_OK)

    def test_search_throttle_registra_log(self):
        with self.assertLogs("api.throttling", level="WARNING") as logs:
            codigos = [self.client.get("/api/productos/?search=laptop").status_code for _ in range(11)]
        self.assertEqual(codigos[-1], status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertTrue(any("scope=search" in linea for linea in logs.output))

    def test_checkout_throttle_configurado(self):
        from comun.throttling import CheckoutRateThrottle

        self.assertEqual(CheckoutRateThrottle().get_rate(), "10/hour")

    def test_cors_tecnomarket(self):
        for origen in ("https://tecnomarket.pe", "https://app.tecnomarket.pe", "https://admin.tecnomarket.pe"):
            r = self.client.options("/api/productos/", HTTP_ORIGIN=origen, HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST")
            self.assertEqual(r["Access-Control-Allow-Origin"], origen)

    def test_poblar_tienda(self):
        call_command("poblar_tienda", stdout=StringIO())
        self.assertGreaterEqual(Producto.objects.count(), 10)
        self.assertTrue(Orden.objects.filter(estado="entregada").exists())


class CancelacionPorVendedorTests(BaseTienda):
    def test_patch_cancelada_desde_pagada_devuelve_stock(self):
        orden = self._orden(self.cliente, self.dell, Orden.Estado.PAGADA, cantidad=2)
        self.client.force_authenticate(self.u_vendedor)
        r = self.client.patch(f"/api/ordenes/{orden.pk}/", {"estado": "cancelada"})
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data["estado"], "cancelada")
        self.dell.refresh_from_db()
        self.assertEqual(self.dell.stock, 7)
