# Flujo de trabajo Git/GitHub del equipo

## Ramas
| Rama | Responsable | Uso |
|------|-------------|-----|
| `main` | Ambos | Versión entregable. Solo se actualiza por Pull Request aprobado. |
| `PARIONA-RAMOS` | Saul Anibal Pariona Ramos | Caso 1 · Biblioteca UNCP (`biblioteca/`) |
| `JANAMPA-JAIME` | Khaled Alejandro Janampa Jaime | Caso 2 · TecnoMarket Perú (`tienda/`) |

## Pasos
```bash
git checkout main && git pull
git checkout -b PARIONA-RAMOS        # o JANAMPA-JAIME
# ... cambios + tests ...
python manage.py test
git add . && git commit -m "feat(biblioteca): préstamos con límite de 5 y multas"
git push -u origin PARIONA-RAMOS
# En GitHub: Pull Request PARIONA-RAMOS -> main
```

## Code review
- Cada PR necesita **1 aprobación del otro integrante** (no del autor).
- El revisor usa el checklist de la plantilla de PR y deja comentarios en las líneas del código.
- El CI (GitHub Actions) debe estar en verde.
- Antes del merge: `git merge main` en la rama y resolver los conflictos localmente.
