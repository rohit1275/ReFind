"""Image validation, optimisation and delivery helpers.

* Uploads are validated by decoding the actual pixels with Pillow (not trusting the
  file name or the browser-supplied MIME type).
* Valid images are auto-rotated, stripped of metadata, downscaled to a sensible
  maximum and re-encoded as WebP. Images that are already small WebP files are kept
  as-is so they are never recompressed repeatedly.
* The optimised file is named after its SHA-256 content hash, so uploading the same
  picture twice reuses one stored asset instead of creating duplicates.
* Delivery URLs use Cloudinary transformations (``f_auto``/``q_auto`` plus resizing)
  so cards load small thumbnails and the detail page loads a larger version.
"""

import hashlib
import io
import logging

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.templatetags.static import static
from PIL import Image, ImageOps, UnidentifiedImageError

logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 40_000_000           # refuse decompression bombs
MAX_DIMENSION = 1600              # longest edge of the stored master image
WEBP_QUALITY = 82
ALLOWED_FORMATS = {'JPEG': 'jpg', 'PNG': 'png', 'WEBP': 'webp'}
ALLOWED_EXTENSIONS = {'jpg', 'jpeg', 'png', 'webp'}
PLACEHOLDER_STATIC = 'img/listing-placeholder.svg'

# Named delivery sizes (width, height). Height None keeps the aspect ratio.
SIZES = {
    'card': (480, 360),
    'card2x': (960, 720),
    'thumb': (160, 120),
    'detail': (1200, 900),
    'avatar': (96, 96),
    'avatar_lg': (240, 240),
}


def validate_and_optimize(upload, *, prefix='img'):
    """Validate an uploaded image and return an optimised ``ContentFile``.

    Raises ``ValidationError`` with a user-facing message for anything that is not a
    real JPG/PNG/WebP image under 5 MB.
    """
    if upload is None:
        return None
    if upload.size > MAX_UPLOAD_BYTES:
        raise ValidationError('Images must be 5 MB or smaller.')
    extension = upload.name.rsplit('.', 1)[-1].lower() if '.' in upload.name else ''
    if extension not in ALLOWED_EXTENSIONS:
        raise ValidationError('Only JPG, JPEG, PNG and WebP images are allowed.')

    upload.seek(0)
    raw = upload.read()
    try:
        with Image.open(io.BytesIO(raw)) as probe:
            probe.verify()  # structural check of the file
        image = Image.open(io.BytesIO(raw))
        if image.format not in ALLOWED_FORMATS:
            raise ValidationError('Only JPG, JPEG, PNG and WebP images are allowed.')
        if image.width * image.height > MAX_PIXELS:
            raise ValidationError('That image is too large to process. Please resize it.')
        image.load()  # decode the pixels; truncated/corrupt files fail here
    except ValidationError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise ValidationError('That file is not a valid image. Please upload a JPG, PNG or WebP photo.')

    original_format, original_size = image.format, image.size
    already_optimal = (
        image.format == 'WEBP'
        and max(image.size) <= MAX_DIMENSION
        and len(raw) <= 600 * 1024
        and not image.getexif()
    )
    if already_optimal:
        data = raw
    else:
        image = ImageOps.exif_transpose(image)
        has_alpha = image.mode in ('RGBA', 'LA') or (image.mode == 'P' and 'transparency' in image.info)
        image = image.convert('RGBA' if has_alpha else 'RGB')
        image.thumbnail((MAX_DIMENSION, MAX_DIMENSION), Image.LANCZOS)
        buffer = io.BytesIO()
        image.save(buffer, format='WEBP', quality=WEBP_QUALITY, method=6)
        data = buffer.getvalue()
        if original_format == 'WEBP' and len(raw) < len(data) and max(original_size) <= MAX_DIMENSION:
            data = raw  # never make an already-compressed image bigger

    digest = hashlib.sha256(data).hexdigest()[:24]
    return ContentFile(data, name=f'{prefix}-{digest}.webp')


def _is_cloudinary_storage():
    return default_storage.__class__.__name__ == 'CloudinaryMediaStorage'


def image_url(field, size='card'):
    """Return a delivery URL for an ImageField value at a named size."""
    if not field:
        return static(PLACEHOLDER_STATIC)
    name = str(field.name if hasattr(field, 'name') else field)
    width, height = SIZES.get(size, SIZES['card'])
    if _is_cloudinary_storage():
        return default_storage.transformed_url(name, width=width, height=height)
    try:
        return field.url
    except ValueError:
        return static(PLACEHOLDER_STATIC)


def placeholder_url():
    return static(PLACEHOLDER_STATIC)


def cloudinary_enabled():
    return bool(getattr(settings, 'CLOUDINARY_CREDENTIALS', None))
