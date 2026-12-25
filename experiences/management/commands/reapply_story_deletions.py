from django.core.management.base import BaseCommand

from experiences.models import Experience


class Command(BaseCommand):
    help = "After a restore, delete stories their authors deleted since the backup."

    def add_arguments(self, parser):
        parser.add_argument(
            "numbers", nargs="+", type=int, help="Story numbers from the deletion emails"
        )

    def handle(self, *args, numbers, **options):
        stories = Experience.objects.filter(pk__in=numbers)
        found = sorted(stories.values_list("pk", flat=True))
        stories.delete()
        gone = sorted(set(numbers) - set(found))
        self.stdout.write(f"Deleted again: {found or 'none'}. Already gone: {gone or 'none'}.")
