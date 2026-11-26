"""Listing-based conversations with HTMX polling (no WebSockets)."""

from django.contrib import messages
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from ..context_processors import badge_counts
from ..decorators import campus_verified_required
from ..forms import MessageForm
from ..models import Listing, Message, Request, User

CONVERSATION_SCAN_LIMIT = 1000


def _can_access_thread(user, listing, partner):
    """Two distinct participants, one of whom owns the listing. An owner may only
    open a thread with someone who already contacted them or requested the item."""
    if user.id == partner.id or listing.owner_id not in (user.id, partner.id):
        return False
    if listing.owner_id == partner.id:
        return True  # buyer → seller is always allowed
    return (
        Message.objects.filter(listing=listing, sender=partner, recipient=user).exists()
        or Request.objects.filter(listing=listing, requester=partner).exists()
    )


def _conversations(user):
    unread = {
        (row['listing_id'], row['sender_id']): row['n']
        for row in Message.objects.filter(recipient=user, is_read=False)
        .values('listing_id', 'sender_id').annotate(n=Count('id'))
    }
    latest = (
        Message.objects.filter(Q(sender=user) | Q(recipient=user))
        .select_related('listing', 'sender', 'recipient').order_by('-sent_at')[:CONVERSATION_SCAN_LIMIT]
    )
    seen, result = set(), []
    for msg in latest:
        other = msg.recipient if msg.sender_id == user.id else msg.sender
        key = (msg.listing_id, other.id)
        if key in seen:
            continue
        seen.add(key)
        result.append({'listing': msg.listing, 'partner': other, 'last_message': msg,
                       'unread': unread.get(key, 0)})
    return result


def _thread(user, listing, partner):
    Message.objects.filter(listing=listing, sender=partner, recipient=user, is_read=False).update(is_read=True)
    return Message.objects.filter(
        Q(sender=user, recipient=partner) | Q(sender=partner, recipient=user), listing=listing,
    ).select_related('sender').order_by('sent_at')


def _resolve_thread(request, listing_id, partner_id):
    listing = get_object_or_404(Listing.objects.select_related('owner'), pk=listing_id)
    partner = get_object_or_404(User, pk=partner_id)
    if not _can_access_thread(request.user, listing, partner):
        raise Http404
    return listing, partner


@campus_verified_required
def inbox(request, listing_id=None, partner_id=None):
    user = request.user
    listing = partner = None
    thread = []
    if listing_id and partner_id:
        try:
            listing, partner = _resolve_thread(request, listing_id, partner_id)
        except Http404:
            messages.error(request, 'You are not a participant in that conversation.')
            return redirect('inbox')
        thread = _thread(user, listing, partner)

    if request.headers.get('HX-Request') and request.GET.get('partial') == 'list':
        return render(request, 'listings/partials/conversation_list.html', {
            'conversations': _conversations(user), 'listing': listing, 'partner': partner,
        })
    return render(request, 'listings/inbox.html', {
        'conversations': _conversations(user),
        'thread': thread,
        'listing': listing,
        'partner': partner,
        'message_form': MessageForm(),
    })


@campus_verified_required
def thread_messages(request, listing_id, partner_id):
    """HTMX polling endpoint: returns the message list and marks incoming as read."""
    listing, partner = _resolve_thread(request, listing_id, partner_id)
    return render(request, 'listings/partials/thread_messages.html', {
        'thread': _thread(request.user, listing, partner), 'listing': listing, 'partner': partner,
    })


@require_POST
@campus_verified_required
def send_message(request, listing_id, partner_id):
    try:
        listing, partner = _resolve_thread(request, listing_id, partner_id)
    except Http404:
        messages.error(request, 'You are not a participant in that conversation.')
        return redirect('inbox')
    if not partner.is_active:
        messages.error(request, 'This student account is no longer active.')
        return redirect('message-thread', listing_id=listing_id, partner_id=partner_id)

    form = MessageForm(request.POST)
    error = None
    if form.is_valid():
        msg = form.save(commit=False)
        msg.listing, msg.sender, msg.recipient = listing, request.user, partner
        msg.save()
    else:
        error = form.errors.get('body', ['Message could not be sent.'])[0]

    if request.headers.get('HX-Request'):
        return render(request, 'listings/partials/thread_messages.html', {
            'thread': _thread(request.user, listing, partner), 'listing': listing,
            'partner': partner, 'send_error': error,
        })
    if error:
        messages.error(request, error)
    return redirect('message-thread', listing_id=listing_id, partner_id=partner_id)


@campus_verified_required
def start_conversation(request, pk):
    listing = get_object_or_404(Listing, pk=pk)
    if listing.owner_id == request.user.id:
        messages.error(request, "You can't message yourself.")
        return redirect('listing-detail', pk=pk)
    return redirect('message-thread', listing_id=pk, partner_id=listing.owner_id)


def nav_badges_partial(request):
    """Polled by the header every 30 s to refresh unread/pending badges."""
    return render(request, 'listings/partials/nav_badges.html', badge_counts(request.user))
