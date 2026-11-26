"""Población automática del Caso 1: 10 libros, 10 revistas científicas y 10 usuarios activos."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from biblioteca.models import GRUPO_BIBLIOTECARIO, Autor, Libro, PerfilLector, Prestamo, Revista

User = get_user_model()

PASSWORD_ADMIN = "Admin2026!"
PASSWORD_BIBLIOTECARIO = "Biblio2026!"
PASSWORD_LECTOR = "Lector2026!"

AUTORES = [
    ("Thomas H. Cormen", "Estadounidense", "Profesor de Dartmouth, coautor de 'Introduction to Algorithms'."),
    ("Mario Vargas Llosa", "Peruana", "Premio Nobel de Literatura 2010."),
    ("Andrew S. Tanenbaum", "Neerlandesa-estadounidense", "Creador de MINIX, referente en sistemas operativos y redes."),
    ("Ian Sommerville", "Británica", "Profesor emérito de ingeniería de software en St Andrews."),
    ("Raymond A. Serway", "Estadounidense", "Autor de textos clásicos de física universitaria."),
    ("Arthur C. Guyton", "Estadounidense", "Fisiólogo, autor del Tratado de Fisiología Médica."),
    ("José Carlos Mariátegui", "Peruana", "Ensayista, autor de los 7 ensayos de interpretación de la realidad peruana."),
    ("N. Gregory Mankiw", "Estadounidense", "Economista de Harvard, autor de Principios de Economía."),
    ("Paulo Freire", "Brasileña", "Pedagogo, autor de Pedagogía del oprimido."),
    ("Robert C. Martin", "Estadounidense", "Ingeniero de software, autor de Clean Code."),
]

# isbn, título, autor_idx, editorial, año, categoría, stock, estante, piso
LIBROS = [
    ("978-0262046305", "Introduction to Algorithms", 0, "MIT Press", 2022, "ingenieria", 3, "B-12", 2),
    ("978-8420412146", "La ciudad y los perros", 1, "Alfaguara", 2012, "humanidades", 4, "H-03", 1),
    ("978-0133591620", "Modern Operating Systems", 2, "Pearson", 2014, "ingenieria", 2, "B-14", 2),
    ("978-0133943030", "Software Engineering", 3, "Pearson", 2015, "ingenieria", 2, "B-20", 2),
    ("978-6075228006", "Física para ciencias e ingeniería", 4, "Cengage", 2019, "ciencias", 5, "C-01", 3),
    ("978-8491130246", "Tratado de fisiología médica", 5, "Elsevier", 2021, "medicina", 3, "M-07", 3),
    ("978-6124199141", "7 ensayos de interpretación de la realidad peruana", 6, "Minerva", 2020, "humanidades", 1, "H-10", 1),
    ("978-6075269733", "Principios de economía", 7, "Cengage", 2022, "economia", 2, "E-02", 1),
    ("978-6070302664", "Pedagogía del oprimido", 8, "Siglo XXI", 2018, "educacion", 0, "D-04", 1),
    ("978-0132350884", "Clean Code", 9, "Prentice Hall", 2008, "ingenieria", 4, "B-30", 2),
]

# issn, título, editorial, área, volumen, número, año, indexada
REVISTAS = [
    ("1609-9117", "Revista de Investigación UNCP", "UNCP", "ciencias", 12, 2, 2025, "Latindex"),
    ("0718-3305", "Ingeniare. Revista chilena de ingeniería", "Universidad de Tarapacá", "ingenieria", 33, 1, 2025, "Scopus, SciELO"),
    ("1726-4634", "Revista Peruana de Medicina Experimental", "INS Perú", "medicina", 42, 3, 2025, "Scopus, WoS"),
    ("0012-9666", "Economía", "PUCP", "economia", 48, 95, 2025, "Scopus"),
    ("1405-6666", "Revista Mexicana de Investigación Educativa", "COMIE", "educacion", 30, 104, 2025, "Scopus, SciELO"),
    ("0001-0782", "Communications of the ACM", "ACM", "ingenieria", 68, 6, 2025, "WoS"),
    ("0028-0836", "Nature", "Springer Nature", "ciencias", 640, 8059, 2025, "WoS, Scopus"),
    ("2227-4731", "Apuntes Universitarios", "Universidad Peruana Unión", "educacion", 15, 2, 2025, "Latindex"),
    ("1025-5583", "Anales de la Facultad de Medicina", "UNMSM", "medicina", 86, 1, 2025, "SciELO"),
    ("2070-836X", "Revista de Filosofía y Letras", "UNMSM", "humanidades", 9, 1, 2024, "Latindex"),
]

# username, nombre, apellido, código, tipo, carrera, teléfono
LECTORES = [
    ("jquispe", "Juan", "Quispe Huamán", "2021100123A", "estudiante", "Ingeniería de Sistemas", "964111222"),
    ("mrojas", "María", "Rojas Cárdenas", "2020200456B", "estudiante", "Medicina Humana", "964222333"),
    ("lcanchari", "Luis", "Canchari Poma", "2022300789C", "estudiante", "Economía", "964333444"),
    ("aflores", "Ana", "Flores Ríos", "2023100321D", "estudiante", "Educación Primaria", "964444555"),
    ("ctaipe", "Carlos", "Taipe Meza", "2019400654E", "estudiante", "Ingeniería Civil", "964555666"),
    ("rhuaman", "Rosa", "Huamán Lazo", "2021500987F", "estudiante", "Antropología", "964666777"),
    ("pvilchez", "Pedro", "Vílchez Soto", "D-00451", "docente", "Ingeniería de Sistemas", "964777888"),
    ("emendoza", "Elena", "Mendoza Arias", "D-00872", "docente", "Medicina Humana", "964888999"),
    ("gcastro", "Gabriel", "Castro Ñahui", "I-00125", "investigador", "Instituto de Investigación", "964999000"),
    ("sparedes", "Sofía", "Paredes León", "I-00218", "investigador", "Ciencias Ambientales", "964000111"),
]


def crear_usuario(username, password, solo_si_nuevo=False, **campos):
    """Crea/actualiza el usuario. Con solo_si_nuevo=True no toca un usuario existente (p. ej. tu admin)."""
    if solo_si_nuevo and User.objects.filter(username=username).exists():
        return User.objects.get(username=username)
    usuario, _ = User.objects.update_or_create(username=username, defaults=campos)
    usuario.set_password(password)
    usuario.save()
    return usuario


class Command(BaseCommand):
    help = "Pobla la base con datos realistas de la Biblioteca Central UNCP (Caso 1)."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Elimina préstamos previos antes de poblar")

    @transaction.atomic
    def handle(self, *args, **opciones):
        if opciones["reset"]:
            Prestamo.objects.all().delete()

        crear_usuario("admin", PASSWORD_ADMIN, solo_si_nuevo=True, email="admin@uncp.edu.pe", first_name="Bibliotecario",
                      last_name="Jefe", is_staff=True, is_superuser=True)
        grupo, _ = Group.objects.get_or_create(name=GRUPO_BIBLIOTECARIO)
        bibliotecario = crear_usuario("bibliotecario", PASSWORD_BIBLIOTECARIO, email="atencion.biblioteca@uncp.edu.pe",
                                      first_name="Lucía", last_name="Ramos Ccanto")
        bibliotecario.groups.add(grupo)

        autores = [
            Autor.objects.update_or_create(nombre=n, defaults={"nacionalidad": na, "biografia": b})[0]
            for n, na, b in AUTORES
        ]
        libros = []
        for isbn, titulo, autor, editorial, anio, categoria, stock, estante, piso in LIBROS:
            libro, _ = Libro.objects.update_or_create(
                isbn=isbn,
                defaults=dict(titulo=titulo, autor=autores[autor], editorial=editorial, anio=anio,
                              categoria=categoria, stock=stock, estante=estante, piso=piso),
            )
            libros.append(libro)
        for issn, titulo, editorial, area, vol, num, anio, indexada in REVISTAS:
            Revista.objects.update_or_create(
                issn=issn,
                defaults=dict(titulo=titulo, editorial=editorial, area=area, volumen=vol, numero=num,
                              anio=anio, indexada_en=indexada),
            )

        lectores = []
        for username, nombre, apellido, codigo, tipo, carrera, telefono in LECTORES:
            usuario = crear_usuario(username, PASSWORD_LECTOR, first_name=nombre, last_name=apellido,
                                    email=f"{username}@uncp.edu.pe")
            PerfilLector.objects.update_or_create(
                usuario=usuario, defaults=dict(codigo=codigo, tipo=tipo, carrera=carrera, telefono=telefono)
            )
            lectores.append(usuario)

        if not Prestamo.objects.exists():
            hoy = timezone.localdate()
            # (lector, libro, días desde el préstamo, estado)
            casos = [(0, 0, 3, "activo"), (0, 2, 5, "activo"), (1, 5, 20, "vencido"),
                     (2, 7, 30, "devuelto"), (6, 3, 2, "activo"), (8, 4, 18, "vencido")]
            for lector, libro, dias, estado in casos:
                inicio = hoy - timedelta(days=dias)
                Prestamo.objects.create(
                    usuario=lectores[lector], libro=libros[libro], fecha_prestamo=inicio,
                    fecha_devolucion=inicio + timedelta(days=14), estado=estado,
                    fecha_entrega=inicio + timedelta(days=16) if estado == "devuelto" else None,
                    registrado_por=bibliotecario,
                )

        self.stdout.write(self.style.SUCCESS(
            f"Caso 1 listo: {Libro.objects.count()} libros, {Revista.objects.count()} revistas, "
            f"{PerfilLector.objects.count()} lectores, {Prestamo.objects.count()} préstamos."
        ))
        self.stdout.write(f"  admin / {PASSWORD_ADMIN}   bibliotecario / {PASSWORD_BIBLIOTECARIO}   "
                          f"lectores (jquispe, pvilchez, gcastro...) / {PASSWORD_LECTOR}")
