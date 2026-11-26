"""Administrator bulk import of real product listings from a CSV file.

    python manage.py import_listings_csv products.csv --images-dir ./photos [--dry-run]

Required columns: owner_email, title, description, category, condition, listing_type
Optional columns: price, wanted_item_text, image1, image2, image3 (file names in --images-dir)

* Owners must be existing accounts (no accounts are invented).
* Categories/conditions accept either the stored value or the display label.
* Idempotent: a row whose (owner, title) already exists is skipped.
* Images go through the same validation/optimisation pipeline as web uploads.
"""

import csv
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from listings.images import validate_and_optimize
from listings.models import Listing, User

REQUIRED = {'owner_email', 'title', 'description', 'category', 'condition', 'listing_type'}


def _choice(value, choices):
    value = (value or '').strip().lower()
    for stored, label in choices:
        if value in (stored, label.lower()):
            return stored
    return None


class Command(BaseCommand):
    help = 'Import real listings from a CSV file (administrators only, via the server shell).'

    def add_arguments(self, parser):
        parser.add_argument('csv_path')
        parser.add_argument('--images-dir', default='.')
        parser.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **opts):
        path = Path(opts['csv_path'])
        if not path.exists():
            raise CommandError(f'{path} not found')
        images_dir = Path(opts['images_dir'])
        imported = skipped = failed = 0
        with path.open(newline='', encoding='utf-8-sig') as handle:
            reader = csv.DictReader(handle)
            missing = REQUIRED - set(reader.fieldnames or [])
            if missing:
                raise CommandError(f'Missing columns: {", ".join(sorted(missing))}')
            for line, row in enumerate(reader, start=2):
                try:
                    created = self._import_row(row, images_dir, opts['dry_run'])
                except (ValidationError, ValueError, OSError) as exc:
                    failed += 1
                    msg = exc.messages[0] if hasattr(exc, 'messages') else str(exc)
                    self.stdout.write(self.style.ERROR(f'line {line}: {msg}'))
                    continue
                if created:
                    imported += 1
                else:
                    skipped += 1
                    self.stdout.write(f'line {line}: skipped (duplicate)')
        verb = 'Would import' if opts['dry_run'] else 'Imported'
        self.stdout.write(self.style.SUCCESS(f'{verb} {imported}, skipped {skipped}, failed {failed}.'))

    def _import_row(self, row, images_dir, dry_run):
        owner = User.objects.filter(email__iexact=row['owner_email'].strip()).first()
        if owner is None:
            raise ValueError(f'unknown owner {row["owner_email"]!r} (create the account first)')
        title = ' '.join(row['title'].split())
        if not title or len(title) > 160:
            raise ValueError('title is empty or longer than 160 characters')
        if Listing.objects.filter(owner=owner, title__iexact=title).exists():
            return False
        category = _choice(row['category'], Listing.Category.choices)
        condition = _choice(row['condition'], Listing.Condition.choices)
        kind = _choice(row['listing_type'], Listing.ListingType.choices + [('sell', 'sale'), ('donate', 'donation')])
        if not (category and condition and kind):
            raise ValueError('invalid category, condition or listing_type')
        price = None
        if kind == 'sell':
            try:
                price = Decimal(str(row.get('price', '')).replace(',', '').replace('₹', '').strip())
            except InvalidOperation:
                raise ValueError('sale listings need a numeric price')
            if price <= 0:
                raise ValueError('price must be positive for sale listings')
        elif kind == 'donate':
            price = Decimal('0')
        wanted = (row.get('wanted_item_text') or '').strip()
        if kind == 'exchange' and not wanted:
            raise ValueError('exchange listings need wanted_item_text')

        images = []
        for key in ('image1', 'image2', 'image3'):
            name = (row.get(key) or '').strip()
            if name:
                file_path = images_dir / name
                upload = SimpleUploadedFile(file_path.name, file_path.read_bytes())
                images.append(validate_and_optimize(upload, prefix='listing'))
        if not images:
            raise ValueError('at least one image is required')
        if dry_run:
            return True
        with transaction.atomic():
            listing = Listing(owner=owner, title=title, description=row['description'].strip(),
                              category=category, condition=condition, listing_type=kind,
                              price=price, wanted_item_text=wanted if kind == 'exchange' else '')
            listing.full_clean(exclude=['image', 'image2', 'image3', 'document'])
            for field, content in zip(('image', 'image2', 'image3'), images):
                getattr(listing, field).save(content.name, content, save=False)
            listing.save()
        return True
