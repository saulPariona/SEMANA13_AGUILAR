"""Tests del Caso 1. Cada test hace menos de 10 peticiones por actor (límite de throttling del enunciado)."""
from datetime import timedelta
from io import StringIO
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.cache import cache
from django.core.management import call_command
from django.utils import timezone
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient, APITestCase

from .models import GRUPO_BIBLIOTECARIO, Autor, Libro, PerfilLector, Prestamo, Reserva

User = get_user_model()


class BaseBiblioteca(APITestCase):
    def setUp(self):
        cache.clear()
        self.admin = User.objects.create_user("jefe", password="x", is_staff=True)
        self.biblio = User.objects.create_user("biblio", password="x")
        self.biblio.groups.add(Group.objects.create(name=GRUPO_BIBLIOTECARIO))
        self.estudiante = self._lector("ana", "estudiante", "2021-001")
        self.otro = self._lector("beto", "estudiante", "2021-002")
        self.docente = self._lector("doc", "docente", "D-001")
        self.cormen = Autor.objects.create(nombre="Thomas Cormen", nacionalidad="Estadounidense", biografia="MIT")
        self.vargas = Autor.objects.create(nombre="Mario Vargas Llosa", nacionalidad="Peruana")
        self.algoritmos = Libro.objects.create(isbn="9780262046305", titulo="Algoritmos", autor=self.cormen, editorial="MIT",
                                               anio=2022, categoria="ingenieria", stock=2, estante="B-1", piso=2)
        self.novela = Libro.objects.create(isbn="9788420412146", titulo="La ciudad y los perros", autor=self.vargas,
                                           editorial="Alfaguara", anio=2012, categoria="humanidades", stock=0, estante="H-1")
        self.redes = Libro.objects.create(isbn="9780133591620", titulo="Redes", autor=self.cormen, editorial="Pearson",
                                          anio=2020, categoria="ingenieria", stock=1, estante="B-2", piso=2)

    def _lector(self, username, tipo, codigo):
        usuario = User.objects.create_user(username, password="x", email=f"{username}@uncp.edu.pe", first_name=username.title())
        PerfilLector.objects.create(usuario=usuario, codigo=codigo, tipo=tipo, carrera="Sistemas", telefono="964000000")
        return usuario

    def _prestamo(self, usuario=None, libro=None, dias_atras=0, plazo=14, estado="activo"):
        inicio = timezone.localdate() - timedelta(days=dias_atras)
        return Prestamo.objects.create(usuario=usuario or self.estudiante, libro=libro or self.algoritmos,
                                       fecha_prestamo=inicio, fecha_devolucion=inicio + timedelta(days=plazo), estado=estado)


class LibroTests(BaseBiblioteca):
    def test_catalogo_publico_con_hateoas_nested_y_disponible(self):
        r = self.client.get("/api/libros/")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        libro = next(item for item in r.data["results"] if item["id"] == self.algoritmos.pk)
        self.assertTrue(libro["url"].endswith(f"/api/libros/{self.algoritmos.pk}/"))
        self.assertEqual(libro["autor"]["nacionalidad"], "Estadounidense")
        self.assertIn("biografia", libro["autor"])
        self.assertTrue(libro["disponible"])
        self.assertEqual(libro["ubicacion"], "Piso 2 · Estante B-1")

    def test_filtros_busqueda_y_ordenamiento(self):
        def ids(url):
            return [x["id"] for x in self.client.get(url).data["results"]]

        self.assertEqual(set(ids("/api/libros/?categoria=ingenieria")), {self.algoritmos.pk, self.redes.pk})
        self.assertEqual(set(ids("/api/libros/?año_gte=2020")), {self.algoritmos.pk, self.redes.pk})
        self.assertNotIn(self.novela.pk, ids("/api/libros/?disponible=true"))
        self.assertEqual(ids("/api/libros/?search=algoritmos"), [self.algoritmos.pk])
        self.assertEqual(ids("/api/libros/?search=vargas"), [self.novela.pk])
        self.assertEqual(ids("/api/libros/?ordering=-año")[0], self.algoritmos.pk)
        self.assertEqual(ids("/api/libros/?ordering=título")[0], self.algoritmos.pk)

    def test_paginacion_maximo_10(self):
        for i in range(12):
            Libro.objects.create(isbn=f"978000000{i:04d}", titulo=f"Libro {i}", autor=self.cormen, editorial="X",
                                 anio=2000, categoria="ciencias", estante="Z")
        r = self.client.get("/api/libros/?page_size=50")
        self.assertEqual(len(r.data["results"]), 10)
        self.assertEqual(r.data["count"], 15)

    def test_permisos_por_actor(self):
        datos = {"isbn": "9780132350884", "titulo": "Clean Code", "autor_id": self.cormen.pk, "editorial": "PH",
                 "anio": 2008, "categoria": "ingenieria", "stock": 3, "estante": "B-30", "piso": 2}
        self.assertEqual(self.client.post("/api/libros/", datos).status_code, status.HTTP_401_UNAUTHORIZED)
        self.client.force_authenticate(self.estudiante)
        self.assertEqual(self.client.post("/api/libros/", datos).status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_authenticate(self.biblio)
        creado = self.client.post("/api/libros/", datos)
        self.assertEqual(creado.status_code, status.HTTP_201_CREATED)
        self.assertEqual(self.client.patch(f"/api/libros/{creado.data['id']}/", {"stock": 9}).data["stock"], 9)
        self.assertEqual(self.client.delete(f"/api/libros/{creado.data['id']}/").status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.delete(f"/api/libros/{creado.data['id']}/").status_code, status.HTTP_204_NO_CONTENT)

    def test_validacion_isbn_y_anio(self):
        self.client.force_authenticate(self.biblio)
        r = self.client.post("/api/libros/", {"isbn": "123", "titulo": "X", "autor_id": self.cormen.pk, "editorial": "X",
                                              "anio": 3000, "categoria": "ingenieria", "estante": "A"})
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("isbn", r.data)
        self.assertIn("anio", r.data)

    def test_docente_reserva_y_estudiante_no(self):
        self.client.force_authenticate(self.estudiante)
        self.assertEqual(self.client.post(f"/api/libros/{self.novela.pk}/reservar/").status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_authenticate(self.docente)
        self.assertEqual(self.client.post(f"/api/libros/{self.novela.pk}/reservar/").status_code, status.HTTP_201_CREATED)
        self.assertEqual(self.client.post(f"/api/libros/{self.novela.pk}/reservar/").status_code, status.HTTP_200_OK)
        self.assertEqual(Reserva.objects.count(), 1)
        r = self.client.post("/api/adquisiciones/", {"titulo": "Deep Learning", "autor": "Goodfellow",
                                                     "justificacion": "Curso IA", "cantidad": 2})
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r.data["estado"], "pendiente")


class PrestamoTests(BaseBiblioteca):
    def test_bibliotecario_registra_prestamo_y_descuenta_stock(self):
        self.client.force_authenticate(self.biblio)
        r = self.client.post("/api/prestamos/", {"usuario": self.estudiante.pk, "libro": self.algoritmos.pk})
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        self.assertEqual(r.data["estado"], "activo")
        self.assertEqual(r.data["dias_restantes"], 14)
        self.assertEqual(Decimal(r.data["multa"]), Decimal("0"))
        self.assertIn("devolver", r.data["links"])
        self.algoritmos.refresh_from_db()
        self.assertEqual(self.algoritmos.stock, 1)

    def test_estudiante_no_puede_crear_prestamo(self):
        self.client.force_authenticate(self.estudiante)
        r = self.client.post("/api/prestamos/", {"usuario": self.estudiante.pk, "libro": self.algoritmos.pk})
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_validacion_stock_y_limite_de_5(self):
        self.client.force_authenticate(self.biblio)
        sin_stock = self.client.post("/api/prestamos/", {"usuario": self.estudiante.pk, "libro": self.novela.pk})
        self.assertEqual(sin_stock.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("libro", sin_stock.data)
        for _ in range(5):
            self._prestamo(libro=self.redes)
        limite = self.client.post("/api/prestamos/", {"usuario": self.estudiante.pk, "libro": self.algoritmos.pk})
        self.assertEqual(limite.status_code, status.HTTP_403_FORBIDDEN)  # permiso PuedeCrearPrestamo
        self.assertIn("5 préstamos", str(limite.data["detail"]))

    def test_devolver_restaura_stock_y_calcula_multa(self):
        prestamo = self._prestamo(dias_atras=17)  # 3 días de atraso
        self.client.force_authenticate(self.biblio)
        r = self.client.post(f"/api/prestamos/{prestamo.pk}/devolver/")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data["estado"], "devuelto")
        self.assertEqual(Decimal(r.data["multa"]), Decimal("6.00"))
        self.algoritmos.refresh_from_db()
        self.assertEqual(self.algoritmos.stock, 3)
        self.assertEqual(self.client.post(f"/api/prestamos/{prestamo.pk}/devolver/").status_code, status.HTTP_400_BAD_REQUEST)
        self.client.force_authenticate(self.estudiante)
        self.assertEqual(self.client.post(f"/api/prestamos/{prestamo.pk}/devolver/").status_code, status.HTTP_403_FORBIDDEN)

    def test_vencidos_y_multa(self):
        vencido = self._prestamo(dias_atras=20)  # 6 días de atraso -> S/ 12.00
        self._prestamo(usuario=self.otro)
        self.client.force_authenticate(self.biblio)
        r = self.client.get("/api/prestamos/vencidos/")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual([p["id"] for p in r.data["results"]], [vencido.pk])
        self.assertEqual(r.data["results"][0]["estado"], "vencido")
        self.assertEqual(Decimal(r.data["results"][0]["multa"]), Decimal("12.00"))
        self.assertEqual(r.data["results"][0]["dias_restantes"], -6)

    def test_propietario_solo_ve_sus_prestamos(self):
        propio = self._prestamo()
        ajeno = self._prestamo(usuario=self.otro)
        self.client.force_authenticate(self.estudiante)
        self.assertEqual([p["id"] for p in self.client.get("/api/prestamos/").data["results"]], [propio.pk])
        self.assertEqual(self.client.get(f"/api/prestamos/{ajeno.pk}/").status_code, status.HTTP_404_NOT_FOUND)
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.get("/api/prestamos/").data["count"], 2)

    def test_renovar_no_permite_cambiar_libro(self):
        prestamo = self._prestamo()
        self.client.force_authenticate(self.biblio)
        nueva = (timezone.localdate() + timedelta(days=30)).isoformat()
        r = self.client.patch(f"/api/prestamos/{prestamo.pk}/", {"fecha_devolucion": nueva, "libro": self.redes.pk})
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data["fecha_devolucion"], nueva)
        self.assertEqual(r.data["libro"], self.algoritmos.pk)


class UsuarioTests(BaseBiblioteca):
    def test_listar_solo_admin(self):
        self.client.force_authenticate(self.estudiante)
        self.assertEqual(self.client.get("/api/usuarios/").status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_authenticate(self.admin)
        r = self.client.get("/api/usuarios/?limit=2")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data["count"], 3)
        self.assertEqual(len(r.data["results"]), 2)  # LimitOffsetPagination

    def test_serializacion_diferenciada(self):
        self._prestamo()
        self.client.force_authenticate(self.estudiante)
        propio = self.client.get(f"/api/usuarios/{self.estudiante.pk}/").data
        self.assertEqual(propio["email"], "ana@uncp.edu.pe")
        self.assertEqual(propio["prestamos_activos"], 1)
        self.assertEqual(len(propio["historial_prestamos"]), 1)
        ajeno = self.client.get(f"/api/usuarios/{self.otro.pk}/").data
        self.assertEqual(set(ajeno), {"url", "id", "nombre", "tipo", "carrera"})
        self.assertNotIn("password", propio)

    def test_perfil_y_owner_or_readonly(self):
        self.client.force_authenticate(self.estudiante)
        r = self.client.get("/api/usuarios/perfil/")
        self.assertEqual(r.data["username"], "ana")
        self.assertEqual(self.client.patch(f"/api/usuarios/{self.estudiante.pk}/", {"telefono": "999888777"}).status_code, 200)
        self.estudiante.perfil_lector.refresh_from_db()
        self.assertEqual(self.estudiante.perfil_lector.telefono, "999888777")
        self.assertEqual(self.client.patch(f"/api/usuarios/{self.otro.pk}/", {"email": "x@x.pe"}).status_code, 403)


class SeguridadTests(BaseBiblioteca):
    def test_token_auth_y_expiracion(self):
        r = self.client.post("/api/auth/token/", {"username": "ana", "password": "x"})
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {r.data['token']}")
        self.assertEqual(self.client.get("/api/usuarios/perfil/").status_code, status.HTTP_200_OK)
        Token.objects.filter(key=r.data["token"]).update(created=timezone.now() - timedelta(days=2))
        expirado = self.client.get("/api/usuarios/perfil/")
        self.assertEqual(expirado.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertIn("expirado", str(expirado.data["detail"]))

    def test_token_no_requiere_csrf(self):
        token = Token.objects.create(user=self.biblio)
        cliente = APIClient(enforce_csrf_checks=True)
        cliente.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        r = cliente.post("/api/prestamos/", {"usuario": self.estudiante.pk, "libro": self.algoritmos.pk}, format="json")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)

    def test_throttling_con_log(self):
        with self.assertLogs("api.throttling", level="WARNING") as logs:
            codigos = [self.client.get("/api/libros/").status_code for _ in range(11)]
        self.assertEqual(codigos[-1], status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertTrue(any("scope=anon" in linea for linea in logs.output))

    def test_cors_origenes_uncp(self):
        r = self.client.options("/api/libros/", HTTP_ORIGIN="https://campus.uncp.edu.pe",
                                HTTP_ACCESS_CONTROL_REQUEST_METHOD="GET")
        self.assertEqual(r["Access-Control-Allow-Origin"], "https://campus.uncp.edu.pe")
        self.assertEqual(r["Access-Control-Allow-Credentials"], "true")
        r = self.client.get("/api/libros/", HTTP_ORIGIN="https://otro-sitio.com")
        self.assertNotIn("Access-Control-Allow-Origin", r)

    def test_documentacion(self):
        for url in ("/api/schema/", "/api/docs/", "/api/redoc/"):
            self.assertEqual(self.client.get(url).status_code, status.HTTP_200_OK, url)

    def test_poblar_datos(self):
        call_command("poblar_biblioteca", stdout=StringIO())
        self.assertGreaterEqual(Libro.objects.count(), 10)
        self.assertGreaterEqual(PerfilLector.objects.count(), 10)
