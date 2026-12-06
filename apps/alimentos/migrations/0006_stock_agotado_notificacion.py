from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("alimentos", "0005_stock_minimo_notificacion"),
    ]

    operations = [
        migrations.AddField(
            model_name="alimento",
            name="stock_agotado_notificado",
            field=models.BooleanField(default=False, editable=False),
        ),
    ]