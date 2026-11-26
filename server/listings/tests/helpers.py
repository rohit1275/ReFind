import io
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from listings.models import Listing, User

PASSWORD = 'Campus-Pass-2026!'


def make_user(name='student', verified=True, **extra):
    email = extra.pop('email', f'{name}@campus.test')
    first, _, last = name.replace('.', ' ').title().partition(' ')
    return User.objects.create_user(
        username=email, email=email, password=PASSWORD, first_name=first, last_name=last,
        campus_verified=verified, **extra,
    )


def make_listing(owner, title='Engineering Mathematics Textbook', listing_type='sell', **extra):
    defaults = {
        'description': 'Well kept copy with minimal highlighting, all pages intact.',
        'category': 'textbooks',
        'condition': 'good',
        'price': Decimal('450') if listing_type == 'sell' else (Decimal('0') if listing_type == 'donate' else None),
        'wanted_item_text': 'A scientific calculator' if listing_type == 'exchange' else '',
    }
    defaults.update(extra)
    return Listing.objects.create(owner=owner, title=title, listing_type=listing_type, **defaults)


def image_upload(name='photo.jpg', fmt='JPEG', size=(1200, 900), color=(30, 120, 80)):
    buffer = io.BytesIO()
    Image.new('RGB', size, color).save(buffer, format=fmt)
    content_type = {'JPEG': 'image/jpeg', 'PNG': 'image/png', 'WEBP': 'image/webp'}[fmt]
    return SimpleUploadedFile(name, buffer.getvalue(), content_type=content_type)
