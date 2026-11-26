from django.core.management import call_command
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Pobla los datos de prueba de ambos casos (biblioteca + tienda)."

    def handle(self, *args, **opciones):
        call_command("poblar_biblioteca", stdout=self.stdout)
        call_command("poblar_tienda", stdout=self.stdout)
