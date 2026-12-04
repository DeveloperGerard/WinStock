from django.apps import AppConfig


class InventariosConfig(AppConfig):
    name = 'apps.inventarios'

    def ready(self):
        from . import stock_signals  # noqa: F401
