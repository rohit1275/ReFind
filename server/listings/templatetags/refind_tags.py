from django import template

from ..images import image_url
from ..models import Listing

register = template.Library()


@register.filter
def category_icon(value):
    return Listing.CATEGORY_ICONS.get(value, 'package')


@register.filter
def img(field, size='card'):
    """{{ listing.image|img:'detail' }} → optimised Cloudinary/local URL."""
    return image_url(field, size)


@register.filter
def stars(value):
    """Rating (float) → list of 5 booleans for filled stars."""
    try:
        value = float(value)
    except (TypeError, ValueError):
        value = 0
    return [i < round(value) for i in range(5)]


@register.simple_tag(takes_context=True)
def query_with(context, **kwargs):
    """Current query string with some parameters replaced (used by pagination/tabs)."""
    params = context['request'].GET.copy()
    for key, value in kwargs.items():
        if value in (None, ''):
            params.pop(key, None)
        else:
            params[key] = value
    return params.urlencode()
