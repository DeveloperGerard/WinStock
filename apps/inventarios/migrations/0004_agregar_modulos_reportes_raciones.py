from django.conf import settings
from django.db import migrations

NUEVOS_MODULOS = [
    ("raciones", "Raciones diarias"),
    ("reportes", "Reportes"),
]


def agregar_modulos(apps, schema_editor):
    Inventario = apps.get_model("inventarios", "Inventario")
    Usuario = apps.get_model(settings.AUTH_USER_MODEL)

    raciones_inv, _ = Inventario.objects.get_or_create(
        clave="raciones",
        defaults={"nombre": "Raciones diarias"},
    )
    Inventario.objects.get_or_create(
        clave="reportes",
        defaults={"nombre": "Reportes"},
    )

    # Quienes ya tenían acceso a alimentos y lotes conservan acceso a raciones diarias.
    usuarios_raciones = Usuario.objects.exclude(rol__nombre="adm").filter(
        inventarios__clave="alimentos"
    ).filter(
        inventarios__clave="lotes"
    ).distinct()
    raciones_inv.usuarios.add(*usuarios_raciones)


class Migration(migrations.Migration):
    dependencies = [("inventarios", "0003_pushsubscription")]
    operations = [migrations.RunPython(agregar_modulos, migrations.RunPython.noop)]
