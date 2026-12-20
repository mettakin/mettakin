from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from experiences.models import Experience, Phenomenon, Practice, Resonance
from members.models import Member

# One more than fits on the home page, so there's a second page to look at.
PUBLIC_STORIES = 51


class Command(BaseCommand):
    help = "Populate the local database with demo data."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Demo data can only be created when DEBUG is enabled.")

        self.stdout.write("Creating demo data...")

        members = []

        for number in range(1, 4):
            username = f"test-demo-member-{number}"
            password = f"{username}-password"

            member, created = Member.objects.get_or_create(username=username)

            if created:
                member.set_password(password)
                member.give_consent()
                member.save(update_fields=["password"])
            elif not member.check_password(password):
                raise CommandError(f"Demo username {username} is already in use.")

            members.append(member)

        practice = Practice.named("Test practice 1")
        phenomenon = Phenomenon.named("Test phenomenon 1")

        experiences = []

        for number in range(1, 55):
            author = members[(number - 1) % len(members)]

            experience, created = Experience.objects.get_or_create(
                author=author,
                title=f"Test experience {number}",
                defaults={
                    "body": f"Test content {number}.",
                    "practice": practice,
                    "visibility": (
                        Experience.Visibility.PUBLIC
                        if number <= PUBLIC_STORIES
                        else Experience.Visibility.COMMUNITY
                    ),
                },
            )

            if created:
                experience.phenomena.add(phenomenon)

            experiences.append(experience)

        for number, experience in enumerate(experiences[:5], start=1):
            author = members[number % len(members)]

            Experience.objects.get_or_create(
                author=author,
                title=f"Test answer {number}",
                defaults={
                    "body": f"Test answer content {number}.",
                    "in_response_to": experience,
                    "visibility": Experience.Visibility.PUBLIC,
                },
            )

            Resonance.objects.get_or_create(
                member=author,
                experience=experience,
            )

        self.stdout.write(self.style.SUCCESS("Demo data is ready."))
        self.stdout.write("Username: test-demo-member-1")
        self.stdout.write("Password: test-demo-member-1-password")
