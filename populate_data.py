"""Genera los datos de prueba de ambos casos.

Uso:
    python populate_data.py            # Caso 1 + Caso 2
    python populate_data.py biblioteca # solo Caso 1
    python populate_data.py tienda     # solo Caso 2

Es idempotente: se puede ejecutar varias veces sin duplicar registros.
"""
import os
import sys

import django


def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "aguilar_semana13.settings")
    django.setup()
    from django.core.management import call_command

    call_command("migrate", verbosity=0)
    caso = sys.argv[1] if len(sys.argv) > 1 else "todos"
    comandos = {"biblioteca": ["poblar_biblioteca"], "tienda": ["poblar_tienda"]}
    for comando in comandos.get(caso, ["poblar_biblioteca", "poblar_tienda"]):
        call_command(comando)


if __name__ == "__main__":
    main()
