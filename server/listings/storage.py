"""Cloudinary-backed Django storage for user media.

Stored names look like ``refind/listings/listing-<hash>.webp``: the Cloudinary public
ID plus the file extension. Names are short (fit in a 255-char field), stable, and
content-addressed, so identical uploads reuse the same asset (``overwrite=False``).

Failures raise ``OSError`` so the calling view can show a clear error instead of
pretending the upload succeeded.
"""

import logging

import cloudinary
import cloudinary.exceptions
import cloudinary.uploader
import cloudinary.utils
from django.conf import settings
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible

logger = logging.getLogger(__name__)

IMAGE_EXTENSIONS = {'jpg', 'jpeg', 'png', 'webp', 'gif', 'avif'}

if getattr(settings, 'CLOUDINARY_CREDENTIALS', None):
    cloudinary.config(**settings.CLOUDINARY_CREDENTIALS)


def _split(name):
    """Return (public_id, extension, resource_type) for a stored name."""
    name = str(name)
    ext = name.rsplit('.', 1)[-1].lower() if '.' in name.rsplit('/', 1)[-1] else ''
    if ext in IMAGE_EXTENSIONS:
        return name[: -(len(ext) + 1)], ext, 'image'
    return name, ext, 'raw'


@deconstructible
class CloudinaryMediaStorage(Storage):
    """Store Django media (listing photos, avatars, documents) in Cloudinary."""

    def _open(self, name, mode='rb'):
        raise NotImplementedError('Cloudinary media is served directly by URL.')

    def _save(self, name, content):
        prefix = getattr(settings, 'CLOUDINARY_FOLDER_PREFIX', 'refind')
        name = str(name).replace('\\', '/')  # Windows path separators are invalid in public IDs
        public_id, ext, resource_type = _split(f'{prefix}/{name}' if prefix else name)
        if hasattr(content, 'seek'):
            content.seek(0)
        options = {
            'public_id': public_id,
            'resource_type': resource_type,
            'overwrite': False,        # same content hash → reuse the existing asset
            'unique_filename': False,
            'invalidate': False,
        }
        try:
            result = cloudinary.uploader.upload(content, **options)
        except cloudinary.exceptions.Error as exc:
            logger.error('Cloudinary upload failed for %s: %s', public_id, exc)
            raise OSError(f'Image upload to Cloudinary failed: {exc}') from exc
        except Exception as exc:  # network errors, timeouts
            logger.error('Cloudinary upload error for %s: %s', public_id, exc)
            raise OSError('Image upload failed because Cloudinary could not be reached.') from exc

        if not result.get('public_id') or not result.get('secure_url'):
            raise OSError('Cloudinary did not confirm the upload.')
        if resource_type == 'image':
            return f"{result['public_id']}.{result.get('format') or ext}"
        return result['public_id']

    def exists(self, name):
        return False

    def get_available_name(self, name, max_length=None):
        return name

    def size(self, name):
        return 0

    def url(self, name):
        name = str(name)
        if name.startswith(('http://', 'https://')):
            return name
        public_id, ext, resource_type = _split(name)
        if resource_type == 'image':
            url, _ = cloudinary.utils.cloudinary_url(
                public_id, resource_type='image', secure=True,
                transformation=[{'fetch_format': 'auto', 'quality': 'auto'}],
            )
            return url
        url, _ = cloudinary.utils.cloudinary_url(public_id, resource_type='raw', secure=True)
        return url

    def transformed_url(self, name, width, height=None):
        """Resized, auto-format (WebP/AVIF), auto-quality delivery URL."""
        name = str(name)
        transformation = {'width': width, 'crop': 'fill', 'gravity': 'auto',
                          'fetch_format': 'auto', 'quality': 'auto', 'dpr': '1.0'}
        if height:
            transformation['height'] = height
        else:
            transformation['crop'] = 'limit'
            transformation.pop('gravity')
        if name.startswith(('http://', 'https://')):
            # Legacy rows stored a full secure URL; inject the transformation.
            if '/image/upload/' in name:
                parts = ','.join(
                    f'{k}_{v}' for k, v in (
                        ('w', width), ('h', height), ('c', transformation['crop']),
                        ('f', 'auto'), ('q', 'auto'),
                    ) if v
                )
                return name.replace('/image/upload/', f'/image/upload/{parts}/', 1)
            return name
        public_id, _, resource_type = _split(name)
        if resource_type != 'image':
            return self.url(name)
        url, _ = cloudinary.utils.cloudinary_url(
            public_id, resource_type='image', secure=True, transformation=[transformation],
        )
        return url

    def delete(self, name):
        name = str(name)
        if not name or name.startswith(('http://', 'https://')):
            return
        public_id, _, resource_type = _split(name)
        try:
            cloudinary.uploader.destroy(public_id, resource_type=resource_type, invalidate=True)
        except Exception as exc:  # deletion failures must never break a request
            logger.warning('Cloudinary delete failed for %s: %s', public_id, exc)
