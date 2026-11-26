"""Populate a development database with clearly-marked demo students and listings.

    python manage.py seed_demo_marketplace            # interactive confirmation
    python manage.py seed_demo_marketplace --yes      # non-interactive
    python manage.py seed_demo_marketplace --no-images

Safe to run repeatedly: students are matched by email and listings by (owner, title),
so re-running only fills in anything missing (including images that failed before).
Refuses to run unless DEBUG=True or ALLOW_DEMO_SEED=True.
Never creates reviews, messages, orders or other fabricated activity.
"""

import json
import logging
import os
import urllib.error
import urllib.request
from pathlib import Path
import random
import re
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from listings.demo_art import render
from listings.demo_data import LISTING_COUNTS, PRODUCTS, STUDENTS
from listings.models import Listing, User

logger = logging.getLogger(__name__)
DEFAULT_DOMAIN = 'demo.refind.test'
PHOTOS_FILE = Path(__file__).resolve().parents[2] / 'demo_photos.json'
UTM = 'utm_source=refind&utm_medium=referral'


def load_demo_photos():
    """{listing title: {id, raw, author, username, download_location}} — curated Unsplash photos.

    Photos are hotlinked from images.unsplash.com (required by the Unsplash API guidelines),
    never re-hosted, and credited to the photographer on the listing page."""
    if not PHOTOS_FILE.exists():
        return {}
    data = json.loads(PHOTOS_FILE.read_text(encoding='utf-8'))
    return {t: p for t, p in data.items()
            if str(p.get('raw', '')).startswith('https://images.unsplash.com/') and p.get('author')}


def unsplash_access_key():
    return (os.getenv('UNSPLASH_ACCESS_KEY') or os.getenv('UNSPLASH_ACCESS_API') or '').strip().strip('"\'')


def slugify(text):
    return re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')[:60]


class Command(BaseCommand):
    help = 'Create idempotent, clearly-marked demo students and listings (development only).'

    def add_arguments(self, parser):
        parser.add_argument('--yes', action='store_true', help='Do not ask for confirmation.')
        parser.add_argument('--no-images', action='store_true', help='Skip all images.')
        parser.add_argument('--illustrations', action='store_true',
                            help='Use generated illustrations instead of the curated Unsplash photos.')
        parser.add_argument('--domain', default=DEFAULT_DOMAIN,
                            help=f'Email domain for demo accounts (default: {DEFAULT_DOMAIN}, a reserved test domain).')
        parser.add_argument('--password', default=os.getenv('DEMO_PASSWORD', 'ReFind-Demo-2026'),
                            help='Password for all demo accounts (or set DEMO_PASSWORD).')

    def handle(self, *args, **opts):
        self.verbosity = opts.get('verbosity', 1)
        if not (settings.DEBUG or settings.ALLOW_DEMO_SEED):
            raise CommandError('Refusing to seed demo data: set DEBUG=True or ALLOW_DEMO_SEED=True explicitly.')
        assert len(PRODUCTS) == sum(LISTING_COUNTS) and len(STUDENTS) == len(LISTING_COUNTS)
        db = settings.DATABASES['default']
        if not opts['yes']:
            answer = input(f"Seed demo data into {db['ENGINE'].rsplit('.', 1)[-1]} database "
                           f"'{db.get('NAME')}'? Type 'yes' to continue: ")
            if answer.strip().lower() != 'yes':
                raise CommandError('Aborted.')

        domain = opts['domain'].lstrip('@').lower()
        photos = load_demo_photos()
        key = unsplash_access_key()
        stats = {'photos_applied': 0, 'photos_existing': 0, 'unsplash_downloads_tracked': 0, 'unsplash_downloads_pending': 0, 'users_created': 0, 'users_existing': 0, 'listings_created': 0, 'listings_existing': 0,
                 'images_uploaded': 0, 'images_existing': 0, 'images_failed': 0, 'images_skipped': 0}
        failures = []

        students = []
        for first, last, hostel, bio in STUDENTS:
            email = f'{first}.{last}@{domain}'.lower()
            user = User.objects.filter(email=email).first()
            if user and not user.is_demo:
                raise CommandError(f'{email} belongs to a non-demo account; refusing to touch it.')
            if user:
                stats['users_existing'] += 1
            else:
                user = User(username=email, email=email, first_name=first, last_name=last,
                            hostel=hostel, bio=bio, is_demo=True, campus_verified=True,
                            email_verified_at=timezone.now())
                user.set_password(opts['password'])
                user.save()
                stats['users_created'] += 1
            students.append(user)

        rng = random.Random(2026)  # deterministic assignment → idempotent
        order = list(range(len(PRODUCTS)))
        rng.shuffle(order)
        owners = [students[i] for i, n in enumerate(LISTING_COUNTS) for _ in range(n)]
        # Interleave sellers in the feed: k-th listing of every seller, then the (k+1)-th...
        owner_index = [i for i, n in enumerate(LISTING_COUNTS) for _ in range(n)]
        nth = [owner_index[:p].count(owner_index[p]) for p in range(len(owner_index))]
        feed_rank = {p: r for r, p in enumerate(sorted(range(len(owner_index)), key=lambda p: (nth[p], owner_index[p])))}
        now = timezone.now()
        categories = dict(Listing.Category.choices)

        for position, product_index in enumerate(order):
            title, category, art, kind, condition, price, wanted, description = PRODUCTS[product_index]
            owner = owners[position]
            listing = Listing.objects.filter(owner=owner, title=title, is_demo=True).first()
            if listing:
                stats['listings_existing'] += 1
            else:
                with transaction.atomic():
                    listing = Listing.objects.create(
                        owner=owner, title=title, description=description, category=category,
                        condition=condition, listing_type=kind,
                        price=Decimal(price) if price is not None else None,
                        wanted_item_text=wanted, is_demo=True,
                        is_featured=condition in ('new', 'like-new') and product_index % 4 == 0,
                    )
                    # Spread creation dates over the last ~5 weeks for a realistic feed.
                    Listing.objects.filter(pk=listing.pk).update(
                        created_at=now - timedelta(hours=6 + feed_rank[position] * 7 + (product_index % 5)))
                stats['listings_created'] += 1

            if opts['no_images']:
                stats['images_skipped'] += 1
                continue
            photo = None if opts['illustrations'] else photos.get(title)
            if photo:
                if listing.remote_image_url == photo['raw'] and not listing.image:
                    stats['photos_existing'] += 1
                else:
                    self._apply_photo(listing, photo)
                    stats['photos_applied'] += 1
                if not listing.remote_download_tracked:
                    if self._track_download(listing, photo, key):
                        stats['unsplash_downloads_tracked'] += 1
                    else:
                        stats['unsplash_downloads_pending'] += 1
                continue
            if opts['illustrations'] and listing.remote_image_url:
                listing.remote_image_url = listing.image_provider = listing.image_credit = listing.image_source_url = ''
                listing.save(update_fields=('remote_image_url', 'image_provider', 'image_credit',
                                            'image_source_url', 'updated_at'))
            if listing.image:
                stats['images_existing'] += 1
                continue
            try:
                data = render(title, art, categories[category], seed=title)
                listing.image.save(f'demo-{slugify(title)}.webp', ContentFile(data), save=False)
                listing.save(update_fields=('image', 'updated_at'))
                stats['images_uploaded'] += 1
                if self.verbosity >= 2:
                    self.stdout.write(f'  uploaded {listing.image.name}')
            except OSError as exc:  # Cloudinary rejected or unreachable: report, never pretend.
                stats['images_failed'] += 1
                failures.append(f'{title}: {exc}')
                logger.error('Demo image upload failed for %s: %s', title, exc)

        self._report(stats, failures, students, opts)

    def _apply_photo(self, listing, photo):
        """Hotlink the Unsplash photo and credit the photographer. Clearing ``image`` removes the
        generated illustration; the media signal deletes it from Cloudinary after commit."""
        listing.remote_image_url = photo['raw']
        listing.image_provider = 'unsplash'
        listing.image_credit = photo['author'][:255]
        listing.image_source_url = f"https://unsplash.com/@{photo['username']}?{UTM}"
        listing.remote_download_tracked = False
        listing.image = None
        with transaction.atomic():
            listing.save(update_fields=('remote_image_url', 'image_provider', 'image_credit', 'image_source_url',
                                        'remote_download_tracked', 'image', 'updated_at'))

    def _track_download(self, listing, photo, key):
        """Trigger Unsplash's download endpoint once per chosen photo (API guideline).
        Rate-limited calls are left pending and retried on the next run."""
        if not key or not photo.get('download_location'):
            return False
        request = urllib.request.Request(photo['download_location'],
                                         headers={'Authorization': f'Client-ID {key}', 'Accept-Version': 'v1'})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                ok = response.status == 200
        except (urllib.error.URLError, OSError) as exc:
            logger.warning('Unsplash download tracking deferred for %s: %s', listing.title, exc)
            return False
        if ok:
            listing.remote_download_tracked = True
            listing.save(update_fields=('remote_download_tracked',))
        return ok

    def _report(self, stats, failures, students, opts):
        out = self.stdout
        out.write(self.style.SUCCESS('Demo marketplace seeded.'))
        for key, value in stats.items():
            out.write(f'  {key.replace("_", " ")}: {value}')
        if failures:
            out.write(self.style.ERROR(f'{len(failures)} image upload(s) failed — re-run to retry:'))
            for line in failures:
                out.write(f'    {line}')
        if self.verbosity >= 1:
            out.write('Listings per demo student:')
            for user in students:
                out.write(f'  {user.email:<40} {user.listings.filter(is_demo=True).count()}')
            out.write('Listings per category:')
            for value, label in Listing.Category.choices:
                out.write(f'  {label:<24} {Listing.objects.filter(is_demo=True, category=value).count()}')
            out.write(f'Demo login password: {opts["password"]}  (development only)')
