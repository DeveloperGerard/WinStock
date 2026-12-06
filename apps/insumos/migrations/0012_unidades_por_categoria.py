from django.db import migrations, models

UNIDADES_POR_CATEGORIA = {
    "Combustibles": ["Litros"],
    "Lubricantes y fluidos": ["Litros", "Kilogramos", "Bidón", "Tambor"],
    "Filtros": ["Unidades"],
    "Neumáticos": ["Unidades"],
    "Repuestos y accesorios": ["Unidades", "Metros", "Caja"],
    "Herramientas": ["Unidades", "Caja"],
    "Reparación y ferretería": ["Unidades", "Metros", "Caja", "Kilogramos", "Litros"],
    "Otros": [],
}


def poblar_unidades_permitidas(apps, schema_editor):
    Categoria = apps.get_model("insumos", "Categoria")
    for nombre, unidades in UNIDADES_POR_CATEGORIA.items():
        Categoria.objects.filter(nombre=nombre).update(unidades_permitidas=unidades)


class Migration(migrations.Migration):

    dependencies = [
        ("insumos", "0011_insumo_activo"),
    ]

    operations = [
        migrations.AddField(
            model_name="categoria",
            name="unidades_permitidas",
            field=models.JSONField(
                blank=True,
                default=list,
                help_text="Unidades permitidas para esta categoría. Si está vacío, se permiten todas.",
            ),
        ),
        migrations.AlterField(
            model_name="insumo",
            name="unidad",
            field=models.CharField(
                choices=[
                    ("Litros", "Litros"),
                    ("Kilogramos", "Kilogramos"),
                    ("Metros", "Metros"),
                    ("Unidades", "Unidades"),
                    ("Tambor", "Tambor"),
                    ("Bidón", "Bidón"),
                    ("Caja", "Caja"),
                ],
                max_length=20,
            ),
        ),
        migrations.RunPython(poblar_unidades_permitidas, migrations.RunPython.noop),
    ]
