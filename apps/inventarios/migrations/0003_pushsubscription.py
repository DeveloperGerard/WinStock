from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("inventarios", "0002_auto_20261127_0154"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="PushSubscription",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("endpoint", models.URLField(max_length=1000, unique=True)),
                ("p256dh", models.CharField(max_length=200)),
                ("auth", models.CharField(max_length=100)),
                ("agente_usuario", models.CharField(blank=True, max_length=500)),
                ("creada", models.DateTimeField(auto_now_add=True)),
                ("actualizada", models.DateTimeField(auto_now=True)),
                ("usuario", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="suscripciones_push", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "verbose_name": "Suscripción de notificaciones",
                "verbose_name_plural": "Suscripciones de notificaciones",
                "ordering": ["-actualizada"],
            },
        ),
    ]
