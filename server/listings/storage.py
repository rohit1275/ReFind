import cloudinary
import cloudinary.uploader
import cloudinary.utils
from django.core.files.storage import Storage

from refind.settings import CLOUDINARY_URI


def _cloudinary_credentials():
    from urllib.parse import unquote, urlparse

    if not CLOUDINARY_URI.startswith('cloudinary://'):
        return None
    parsed = urlparse(CLOUDINARY_URI)
    cloud_name = parsed.hostname
    api_key = unquote(parsed.username or '')
    api_secret = unquote(parsed.password or '')
    if not all((cloud_name, api_key, api_secret)):
        return None
    return {
        'cloud_name': cloud_name,
        'api_key': api_key,
        'api_secret': api_secret,
    }


credentials = _cloudinary_credentials()
if credentials:
    cloudinary.config(**credentials)


class CloudinaryMediaStorage(Storage):
    """Store Django media, including images and future document FileFields, in Cloudinary."""

    def _open(self, name, mode='rb'):
        raise NotImplementedError('Cloudinary media is served directly; it is not opened locally.')

    def _save(self, name, content):
        result = cloudinary.uploader.upload(
            content,
            folder=name.rsplit('/', 1)[0] if '/' in name else None,
            use_filename=True,
            unique_filename=True,
            resource_type='auto',
            overwrite=True,
        )
        secure_url = result.get('secure_url')
        if not secure_url:
            raise OSError('Cloudinary did not return a secure URL for the uploaded file.')
        return secure_url

    def exists(self, name):
        return False

    def url(self, name):
        if str(name).startswith(('http://', 'https://')):
            return str(name)
        url, _ = cloudinary.utils.cloudinary_url(
            name,
            resource_type='auto',
            secure=True,
        )
        return url

    def delete(self, name):
        # Cloudinary assets are delivered by durable secure URL; deletion is handled
        # explicitly outside Django so replacing a listing or avatar never deletes
        # an unrelated asset accidentally.
        return

    def get_available_name(self, name, max_length=None):
        return name
