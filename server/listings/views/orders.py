"""COD checkout, exchange/donation requests, request detail and dashboards."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .. import services
from ..decorators import campus_verified_required
from ..forms import CheckoutForm, ExchangeRequestForm, HandoverForm, RequestForm, ReviewForm
from ..models import Listing, Request

TABS = {
    'purchases': ('My Purchases', 'Cash-on-delivery orders you placed'),
    'sales': ('My Sales', 'Orders placed on your sale listings'),
    'sent': ('Sent Requests', 'Exchange and donation requests you sent'),
    'received': ('Incoming Requests', 'Exchange and donation requests on your listings'),
}
STATUS_FILTERS = ('open', 'pending', 'accepted', 'ready', 'completed', 'rejected', 'cancelled')


def _error_text(exc):
    return exc.messages[0] if getattr(exc, 'messages', None) else str(exc)


def _participant_request(request, pk):
    req = get_object_or_404(
        Request.objects.select_related('listing', 'listing__owner', 'requester', 'offered_listing', 'cancelled_by'),
        pk=pk,
    )
    user = request.user
    if user.id not in (req.requester_id, req.listing.owner_id) and not user.is_moderator:
        raise Http404  # do not reveal that the order exists
    return req


@campus_verified_required
def checkout(request, pk):
    """Buy Now → review product & seller → choose Cash on Delivery → confirm."""
    listing = get_object_or_404(Listing.objects.with_card_data(), pk=pk, listing_type=Listing.ListingType.SELL)
    if listing.owner_id == request.user.id:
        messages.error(request, 'You cannot buy your own listing.')
        return redirect('listing-detail', pk=pk)
    open_request = Request.objects.filter(
        listing=listing, requester=request.user, status__in=Request.OPEN_STATUSES,
    ).first()
    if open_request:
        messages.info(request, 'You already have an open order for this item.')
        return redirect('request-detail', pk=open_request.pk)
    if not listing.accepts_requests:
        messages.error(request, 'This item is no longer available.')
        return redirect('listing-detail', pk=pk)

    form = CheckoutForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        try:
            order = services.create_request(
                listing, request.user,
                message=form.cleaned_data['message'],
                payment_method=form.cleaned_data['payment_method'],
            )
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, _error_text(exc))
            return redirect('listing-detail', pk=pk)
        messages.success(request, 'Order placed! The seller has been notified.')
        return redirect(f"{reverse('request-detail', args=[order.pk])}?placed=1")
    return render(request, 'listings/checkout.html', {
        'listing': listing, 'form': form, 'seller_avg': listing.owner.get_avg_rating(),
    })


@require_POST
@campus_verified_required
def create_request(request, pk):
    """Exchange or donation request (sale listings go through checkout)."""
    listing = get_object_or_404(Listing, pk=pk)
    if listing.listing_type == Listing.ListingType.SELL:
        return redirect('checkout', pk=pk)
    if listing.listing_type == Listing.ListingType.EXCHANGE:
        form = ExchangeRequestForm(request.POST, requester=request.user)
    else:
        form = RequestForm(request.POST)
    if not form.is_valid():
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
        return redirect('listing-detail', pk=pk)
    try:
        req = services.create_request(
            listing, request.user,
            message=form.cleaned_data.get('message', ''),
            offered_listing=form.cleaned_data.get('offered_listing'),
        )
    except (ValidationError, PermissionDenied) as exc:
        messages.error(request, _error_text(exc))
        return redirect('listing-detail', pk=pk)
    messages.success(request, 'Request sent to the owner!')
    return redirect('request-detail', pk=req.pk)


@campus_verified_required
def request_detail(request, pk):
    req = _participant_request(request, pk)
    context = {
        'req': req,
        'is_seller': req.listing.owner_id == request.user.id,
        'is_buyer': req.requester_id == request.user.id,
        'handover_form': HandoverForm(initial={'handover_details': req.handover_details}),
        'review_form': ReviewForm(),
        'just_placed': request.GET.get('placed') == '1',
    }
    if request.headers.get('HX-Request'):
        return render(request, 'listings/partials/request_status.html', context)
    return render(request, 'listings/request_detail.html', context)


ACTIONS = {
    'accept': (services.accept_request, 'Request accepted — the listing is now reserved and competing requests were declined.'),
    'reject': (services.reject_request, 'Request declined.'),
    'cancel': (services.cancel_request, 'Request cancelled.'),
    'ready': (None, 'Marked ready for handover.'),
    'paid': (services.mark_payment_received, 'Cash payment marked as received.'),
    'complete': (services.complete_request, 'Handover completed. Thank you for using ReFind!'),
}


@require_POST
@campus_verified_required
def request_action(request, pk, action):
    if action not in ACTIONS:
        raise Http404
    req = _participant_request(request, pk)
    func, success = ACTIONS[action]
    try:
        if action == 'ready':
            form = HandoverForm(request.POST)
            details = form.cleaned_data['handover_details'] if form.is_valid() else ''
            services.mark_ready_for_handover(req, request.user, details)
        else:
            func(req, request.user)
        messages.success(request, success)
    except (ValidationError, PermissionDenied) as exc:
        messages.error(request, _error_text(exc))

    next_url = request.POST.get('next')
    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return redirect(next_url)
    return redirect('request-detail', pk=req.pk)


@require_POST
@campus_verified_required
def review_request(request, pk):
    req = _participant_request(request, pk)
    form = ReviewForm(request.POST)
    try:
        if not form.is_valid():
            raise ValidationError('Please choose a rating between 1 and 5.')
        services.submit_review(req, request.user, form.cleaned_data['rating'], form.cleaned_data['review_text'])
        messages.success(request, 'Thanks for reviewing the seller!')
    except (ValidationError, PermissionDenied) as exc:
        messages.error(request, _error_text(exc))
    return redirect('request-detail', pk=req.pk)


@campus_verified_required
def requests_dashboard(request, tab=None):
    user = request.user
    tab = tab or request.GET.get('tab', 'purchases')
    if tab not in TABS:
        tab = 'purchases'
    base = Request.objects.select_related('listing', 'listing__owner', 'requester', 'offered_listing')
    querysets = {
        'purchases': base.filter(requester=user, listing__listing_type='sell'),
        'sales': base.filter(listing__owner=user, listing__listing_type='sell'),
        'sent': base.filter(requester=user).exclude(listing__listing_type='sell'),
        'received': base.filter(listing__owner=user).exclude(listing__listing_type='sell'),
    }
    counts = {key: qs.filter(status__in=Request.OPEN_STATUSES).count() for key, qs in querysets.items()}
    queryset = querysets[tab]
    status = request.GET.get('status', '')
    if status == 'open':
        queryset = queryset.filter(status__in=Request.OPEN_STATUSES)
    elif status in STATUS_FILTERS:
        queryset = queryset.filter(status=status)
    else:
        status = ''
    page_obj = Paginator(queryset.order_by('-created_at'), 20).get_page(request.GET.get('page'))
    return render(request, 'listings/requests.html', {
        'tab': tab, 'tabs': TABS, 'counts': counts, 'page_obj': page_obj,
        'items': page_obj.object_list, 'status_filter': status,
        'is_seller_tab': tab in ('sales', 'received'),
    })
