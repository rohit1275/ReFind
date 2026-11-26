"""Navbar badge counts injected into every template."""

from .models import Message, Request


def badge_counts(user):
    if not user.is_authenticated:
        return {'unread_messages': 0, 'pending_received': 0, 'wishlist_count': 0}
    return {
        'unread_messages': Message.objects.filter(recipient=user, is_read=False).count(),
        'pending_received': Request.objects.filter(listing__owner=user, status=Request.Status.PENDING).count(),
        'wishlist_count': user.saved_listings.count(),
    }


def nav_badges(request):
    user = getattr(request, 'user', None)
    if user is None:
        return {}
    return badge_counts(user)
