from django.core.management.base import BaseCommand

from core.models import ApiKey


class Command(BaseCommand):
    help = "Create an API key and print the plaintext once."

    def add_arguments(self, parser):
        parser.add_argument("--name", required=True, help="Label for the key (e.g. 'dashboard')")

    def handle(self, *args, **options):
        key, plaintext = ApiKey.generate(options["name"])
        self.stdout.write(f"Created API key '{key.name}' (prefix {key.prefix}).")
        self.stdout.write("Store this now; it will not be shown again:")
        self.stdout.write(plaintext)
