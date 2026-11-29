from django.apps import AppConfig


class ReflexiaAppConfig(AppConfig):
    name = 'reflexIA_App'

    def ready(self):
        # Conecta las señales que crean y borran la cuenta de Django junto
        # con la whitelist (signals.py).
        from . import signals  # noqa: F401
