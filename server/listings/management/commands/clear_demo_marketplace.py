"""Delete ONLY records flagged is_demo=True (demo students and demo listings).

Genuine student accounts and their listings are never touched. Requests or messages
that genuine students exchanged with demo accounts are removed with the demo records
(they reference rows that no longer exist); the command lists those counts first.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q

from listings.models import Listing, Message, Request, User


class Command(BaseCommand):
    help = 'Remove demo students and demo listings created by seed_demo_marketplace.'

    def add_arguments(self, parser):
        parser.add_argument('--yes', action='store_true', help='Do not ask for confirmation.')
        parser.add_argument('--keep-images', action='store_true', help='Do not delete stored demo images.')

    def handle(self, *args, **opts):
        demo_users = User.objects.filter(is_demo=True)
        demo_listings = Listing.objects.filter(Q(is_demo=True) | Q(owner__in=demo_users))
        # Safety net: a demo listing must never belong to a genuine account.
        foreign = demo_listings.filter(owner__is_demo=False)
        if foreign.exists():
            self.stdout.write(self.style.WARNING(
                f'{foreign.count()} listing(s) are flagged demo but owned by genuine users; they will be kept.'))
            demo_listings = demo_listings.exclude(owner__is_demo=False)

        related_requests = Request.objects.filter(Q(listing__in=demo_listings) | Q(requester__in=demo_users))
        real_requests = related_requests.exclude(requester__is_demo=True, listing__owner__is_demo=True)
        related_messages = Message.objects.filter(Q(sender__in=demo_users) | Q(recipient__in=demo_users))

        self.stdout.write(f'Demo students: {demo_users.count()}')
        self.stdout.write(f'Demo listings: {demo_listings.count()}')
        self.stdout.write(f'Requests involving demo records (incl. {real_requests.count()} by genuine students): {related_requests.count()}')
        self.stdout.write(f'Messages involving demo accounts: {related_messages.count()}')
        if not demo_users.exists() and not demo_listings.exists():
            self.stdout.write('Nothing to delete.')
            return
        if not opts['yes']:
            if input("Permanently delete these demo records? Type 'yes': ").strip().lower() != 'yes':
                raise CommandError('Aborted.')

        image_names = set()
        for listing in demo_listings:
            image_names.update(f.name for f in listing.image_fields)
        with transaction.atomic():
            deleted_listings = demo_listings.count()
            if opts['keep_images']:
                from django.db.models.signals import post_delete
                from listings.signals import delete_listing_files
                post_delete.disconnect(delete_listing_files, sender=Listing)
            try:
                for listing in demo_listings:
                    listing.delete()  # per-row delete so media cleanup signals run
            finally:
                if opts['keep_images']:
                    post_delete.connect(delete_listing_files, sender=Listing)
            deleted_users, _ = demo_users.delete()
        self.stdout.write(self.style.SUCCESS(
            f'Deleted {deleted_listings} demo listings and demo students '
            f'({deleted_users} rows incl. related). Images scheduled for removal: '
            f'{0 if opts["keep_images"] else len(image_names)}.'))
