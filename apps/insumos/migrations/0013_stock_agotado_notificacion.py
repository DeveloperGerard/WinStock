from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("insumos", "0012_unidades_por_categoria"),
    ]

    operations = [
        migrations.AddField(
            model_name="insumo",
            name="stock_agotado_notificado",
            field=models.BooleanField(default=False, editable=False),
        ),
    ]