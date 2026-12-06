from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("insumos", "0010_stock_minimo_notificacion"),
    ]

    operations = [
        migrations.AddField(
            model_name="insumo",
            name="activo",
            field=models.BooleanField(default=True),
        ),
    ]
