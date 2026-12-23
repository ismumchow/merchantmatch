from django.apps import AppConfig
from django.conf import settings
from django.db.backends.signals import connection_created


def _set_trigram_threshold(sender, connection, **kwargs):
    """Make the pg_trgm `%` operator (and so the GIN index) use our configured threshold."""
    if connection.vendor != "postgresql":
        return
    # set_config works before the pg_trgm extension exists (e.g. on the connection that
    # creates the test database), where set_limit() would not.
    with connection.cursor() as cur:
        cur.execute(
            "SELECT set_config('pg_trgm.similarity_threshold', %s, false)",
            [str(settings.MATCH_SIMILARITY_THRESHOLD)],
        )


class EnrichmentConfig(AppConfig):
    name = "enrichment"

    def ready(self):
        connection_created.connect(_set_trigram_threshold, dispatch_uid="enrichment.set_limit")
