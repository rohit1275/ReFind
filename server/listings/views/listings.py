"""Listing detail and management, wishlist and reporting."""

import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from ..decorators import campus_verified_required
from ..forms import ExchangeRequestForm, ListingForm, ReportForm, RequestForm
from ..models import Listing, Report, Request
from .marketplace import remember_viewed, saved_ids_for

logger = logging.getLogger(__name__)


def _safe_next(request, fallback):
    next_url = request.POST.get('next') or ''
    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return next_url
    return fallback
UPLOAD_ERROR = ('Your photos could not be uploaded right now (image service unavailable). '
                'Nothing was saved — please try again.')


def _listing_for_editor(request, pk):
    """Owner or moderator only; everyone else gets a 404 (no ID probing)."""
    listing = get_object_or_404(Listing.objects.select_related('owner'), pk=pk)
    if listing.owner_id != request.user.id and not request.user.is_moderator:
        raise PermissionDenied
    return listing


def listing_detail(request, pk):
    listing = get_object_or_404(Listing.objects.with_card_data(), pk=pk)
    user = request.user
    is_owner = user.is_authenticated and listing.owner_id == user.id
    hidden = listing.is_removed or not listing.owner.is_active
    if hidden and not (is_owner or (user.is_authenticated and user.is_moderator)):
        return render(request, 'listings/errors/404.html', status=404)

    existing_request = None
    if user.is_authenticated and not is_owner:
        existing_request = (
            Request.objects.filter(listing=listing, requester=user)
            .exclude(status__in=('rejected', 'cancelled')).order_by('-created_at').first()
        )
    remember_viewed(request, listing.pk)

    seller_reviews = (
        Request.objects.filter(listing__owner=listing.owner, status='completed', rating__isnull=False)
        .select_related('requester', 'listing').order_by('-reviewed_at', '-updated_at')[:4]
    )
    more_from_seller = list(
        Listing.objects.public().with_card_data().filter(owner=listing.owner).exclude(pk=listing.pk)[:4]
    )
    similar = list(
        Listing.objects.public().with_card_data().filter(category=listing.category)
        .exclude(pk=listing.pk).exclude(owner=listing.owner)[:4]
    )
    saved_ids = saved_ids_for(user)
    incoming = []
    if is_owner:
        incoming = list(
            listing.requests.filter(status__in=Request.OPEN_STATUSES).select_related('requester').order_by('created_at')
        )

    return render(request, 'listings/detail.html', {
        'listing': listing,
        'is_owner': is_owner,
        'existing_request': existing_request,
        'request_form': RequestForm(),
        'exchange_form': ExchangeRequestForm(requester=user if user.is_authenticated else None),
        'seller_reviews': seller_reviews,
        'seller_avg': listing.owner.get_avg_rating(),
        'seller_review_count': listing.owner.get_review_count(),
        'gallery': listing.gallery(),
        'is_saved': listing.pk in saved_ids,
        'saved_ids': saved_ids,
        'more_from_seller': more_from_seller,
        'similar': similar,
        'incoming_requests': incoming,
    })


@campus_verified_required
def listing_create(request):
    form = ListingForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        try:
            with transaction.atomic():
                listing = form.save(commit=False)
                listing.owner = request.user
                listing.save()
        except OSError as exc:
            logger.warning('Listing image upload failed for user %s: %s', request.user.pk, exc)
            form.add_error(None, UPLOAD_ERROR)
        else:
            messages.success(request, 'Your listing is live on ReFind!')
            return redirect('listing-detail', pk=listing.pk)
    return render(request, 'listings/listing_form.html', {'form': form, 'editing': False})


@campus_verified_required
def listing_edit(request, pk):
    listing = _listing_for_editor(request, pk)
    form = ListingForm(request.POST or None, request.FILES or None, instance=listing)
    if request.method == 'POST':
        if listing.status not in (Listing.Status.AVAILABLE, Listing.Status.INACTIVE) and \
                request.POST.get('listing_type') != listing.listing_type:
            form.add_error('listing_type', 'You cannot change the listing type while a request is in progress or completed.')
        if form.is_valid():
            try:
                with transaction.atomic():
                    form.save()
            except OSError as exc:
                logger.warning('Listing image upload failed on edit %s: %s', listing.pk, exc)
                form.add_error(None, UPLOAD_ERROR)
            else:
                messages.success(request, 'Listing updated.')
                return redirect('listing-detail', pk=listing.pk)
        listing.refresh_from_db()
    return render(request, 'listings/listing_form.html', {'form': form, 'editing': True, 'listing': listing})


@campus_verified_required
def listing_delete(request, pk):
    listing = _listing_for_editor(request, pk)
    active = listing.requests.filter(status__in=Request.ACTIVE_STATUSES).exists()
    if request.method == 'POST':
        if active:
            messages.error(request, 'This listing has a confirmed request. Cancel or complete it before deleting.')
            return redirect('listing-detail', pk=listing.pk)
        title = listing.title
        listing.delete()
        messages.success(request, f'“{title}” was deleted.')
        return redirect('my-listings')
    return render(request, 'listings/confirm_delete.html', {'listing': listing, 'has_active_request': active})


@require_POST
@campus_verified_required
def listing_set_status(request, pk, status):
    """Owner toggles a listing between Available and Inactive."""
    listing = get_object_or_404(Listing, pk=pk, owner=request.user)
    if status == 'inactive':
        if listing.status != Listing.Status.AVAILABLE:
            messages.error(request, 'Only available listings can be deactivated.')
        else:
            with transaction.atomic():
                listing.status = Listing.Status.INACTIVE
                listing.save(update_fields=('status', 'updated_at'))
                listing.requests.filter(status=Request.Status.PENDING).update(status=Request.Status.REJECTED)
            messages.success(request, 'Listing deactivated. Pending requests were declined.')
    elif status == 'available':
        if listing.is_removed:
            messages.error(request, 'This listing was removed by a moderator and cannot be reactivated.')
        elif listing.status != Listing.Status.INACTIVE:
            messages.error(request, 'Only inactive listings can be reactivated.')
        else:
            listing.status = Listing.Status.AVAILABLE
            listing.save(update_fields=('status', 'updated_at'))
            messages.success(request, 'Listing is available again.')
    return redirect(_safe_next(request, reverse('my-listings')))


@login_required
def my_listings(request):
    status_filter = request.GET.get('status', '')
    queryset = request.user.listings.all()
    if status_filter in dict(Listing.Status.choices):
        queryset = queryset.filter(status=status_filter)
    else:
        status_filter = ''
    return render(request, 'listings/my_listings.html', {
        'listings': queryset,
        'status_filter': status_filter,
        'statuses': Listing.Status.choices,
    })


# ── Wishlist ────────────────────────────────────────────────────────────────
@require_POST
@login_required
def toggle_wishlist(request, pk):
    listing = get_object_or_404(Listing, pk=pk)
    if listing.saved_by.filter(pk=request.user.pk).exists():
        listing.saved_by.remove(request.user)
        saved = False
    elif not listing.is_available():
        saved = False
        if not request.headers.get('HX-Request'):
            messages.error(request, 'Only available listings can be saved.')
    else:
        listing.saved_by.add(request.user)  # M2M add is idempotent → no duplicates
        saved = True

    if request.headers.get('HX-Request'):
        variant = request.POST.get('variant', 'card')
        template = 'listings/partials/wishlist_button_detail.html' if variant == 'detail' else 'listings/partials/wishlist_button.html'
        response = render(request, template, {
            'listing': listing, 'saved': saved,
            'wishlist_count': request.user.saved_listings.count(), 'oob_count': True,
        })
        response['HX-Trigger'] = 'wishlistChanged'
        return response
    return redirect(_safe_next(request, reverse('wishlist')))


@login_required
def wishlist(request):
    queryset = request.user.saved_listings.with_card_data()
    q = request.GET.get('q', '').strip()[:100]
    if q:
        queryset = queryset.filter(Q(title__icontains=q) | Q(description__icontains=q))
    category = request.GET.get('category', '')
    if category in dict(Listing.Category.choices):
        queryset = queryset.filter(category=category)
    availability = request.GET.get('availability', '')
    if availability == 'available':
        queryset = queryset.filter(status=Listing.Status.AVAILABLE, is_removed=False)
    queryset = queryset.order_by('-created_at')
    listings = list(queryset)
    return render(request, 'listings/wishlist.html', {
        'listings': listings,
        'listing_count': len(listings),
        'saved_ids': {l.id for l in listings} | saved_ids_for(request.user),
        'categories': Listing.Category.choices,
    })


# ── Reports ─────────────────────────────────────────────────────────────────
@campus_verified_required
def report_listing(request, pk):
    listing = get_object_or_404(Listing, pk=pk)
    if listing.owner_id == request.user.id:
        messages.error(request, 'You cannot report your own listing.')
        return redirect('listing-detail', pk=pk)
    if Report.objects.filter(listing=listing, reporter=request.user, status=Report.Status.OPEN).exists():
        messages.info(request, 'You already reported this listing. Our moderators will review it.')
        return redirect('listing-detail', pk=pk)

    form = ReportForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        report = form.save(commit=False)
        report.listing = listing
        report.reporter = request.user
        report.save()
        messages.success(request, 'Thanks for the report. A moderator will review this listing.')
        return redirect('listing-detail', pk=pk)
    return render(request, 'listings/report.html', {'listing': listing, 'form': form})


def wishlist_count_partial(request):
    count = request.user.saved_listings.count() if request.user.is_authenticated else 0
    return HttpResponse(str(count))
