from decimal import Decimal

import django.core.validators
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("alimentos", "0004_alter_alimento_nombre"),
    ]

    operations = [
        migrations.AddField(
            model_name="alimento",
            name="stock_minimo",
            field=models.DecimalField(
                decimal_places=2,
                default=Decimal("0.00"),
                blank=True,
                max_digits=10,
                validators=[django.core.validators.MinValueValidator(0)],
                help_text="Se enviará una alerta cuando el stock llegue a este nivel o baje de él.",
            ),
        ),
        migrations.AddField(
            model_name="alimento",
            name="stock_bajo_notificado",
            field=models.BooleanField(default=False, editable=False),
        ),
    ]
