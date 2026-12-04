import django.core.validators
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("insumos", "0009_alter_insumo_unidad_movimientoinsumo"),
    ]

    operations = [
        migrations.AddField(
            model_name="insumo",
            name="stock_minimo",
            field=models.PositiveIntegerField(
                default=0,
                blank=True,
                validators=[django.core.validators.MinValueValidator(0)],
                help_text="Se enviará una alerta cuando la cantidad llegue a este nivel o baje de él.",
            ),
        ),
        migrations.AddField(
            model_name="insumo",
            name="stock_bajo_notificado",
            field=models.BooleanField(default=False, editable=False),
        ),
    ]
