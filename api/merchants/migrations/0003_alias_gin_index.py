import django.contrib.postgres.indexes
from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("merchants", "0002_trgm_extension"),
    ]

    operations = [
        migrations.AddIndex(
            model_name="merchantalias",
            index=django.contrib.postgres.indexes.GinIndex(
                fields=["alias"], name="alias_trgm_gin_idx", opclasses=["gin_trgm_ops"]
            ),
        ),
    ]
