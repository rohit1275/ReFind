"""Business logic for marketplace requests and cash-on-delivery orders.

Every state change runs inside ``transaction.atomic()`` and locks the listing row
(then the request row) with ``select_for_update()`` so concurrent submissions cannot
reserve the same listing twice. A partial unique index
(``one_active_request_per_listing``) backs this up at the database level.

Lifecycle (COD orders use the wording in brackets):

    pending [Pending Confirmation] ─accept→ accepted [Confirmed] ─ready→ ready [Ready for Handover]
       │                                  │                              │
       ├─reject→ rejected                 ├──────────── complete ────────┴→ completed
       └─cancel→ cancelled  ←─cancel──────┘

COD payment status stays ``pending`` until the seller confirms the cash was received
(``mark_payment_received``); an order can only be completed after that.
"""

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import Listing, Request

FINAL_LISTING_STATUS = {
    Listing.ListingType.SELL: Listing.Status.SOLD,
    Listing.ListingType.EXCHANGE: Listing.Status.EXCHANGED,
    Listing.ListingType.DONATE: Listing.Status.DONATED,
}


def _lock(request_obj):
    """Lock listing then request (always in this order to avoid deadlocks)."""
    listing = Listing.objects.select_for_update().get(pk=request_obj.listing_id)
    locked = Request.objects.select_for_update().get(pk=request_obj.pk)
    locked.listing = listing
    return locked, listing


def _require_owner(listing, user, action):
    if listing.owner_id != user.id:
        raise PermissionDenied(f'Only the listing owner can {action}.')


def create_request(listing, requester, *, message='', offered_listing=None, payment_method=''):
    """Create a buy (COD order), exchange, or donation request."""
    message = (message or '').strip()
    if not requester.can_transact:
        raise PermissionDenied('Please verify your campus email before sending requests.')
    with transaction.atomic():
        listing = Listing.objects.select_for_update(of=('self',)).select_related('owner').get(pk=listing.pk)
        if listing.owner_id == requester.id:
            raise ValidationError('You cannot request your own listing.')
        if not listing.accepts_requests:
            raise ValidationError('This listing is no longer available.')
        if Request.objects.filter(listing=listing, requester=requester, status__in=Request.OPEN_STATUSES).exists():
            raise ValidationError('You already have an open request for this listing.')

        fields = {'listing': listing, 'requester': requester, 'message': message[:2000]}
        if listing.listing_type == Listing.ListingType.SELL:
            if payment_method != Request.PaymentMethod.COD:
                raise ValidationError('Please choose Cash on Delivery to place this order.')
            fields.update(
                payment_method=Request.PaymentMethod.COD,
                payment_status=Request.PaymentStatus.PENDING,
                agreed_price=listing.price,
            )
        elif listing.listing_type == Listing.ListingType.EXCHANGE:
            if offered_listing is not None:
                if offered_listing.owner_id != requester.id:
                    raise ValidationError('You can only offer your own listings.')
                if offered_listing.status != Listing.Status.AVAILABLE or offered_listing.pk == listing.pk:
                    raise ValidationError('The listing you offer must be one of your available listings.')
                fields['offered_listing'] = offered_listing
            if not message and offered_listing is None:
                raise ValidationError('Describe what you are offering in exchange.')
        try:
            with transaction.atomic():
                return Request.objects.create(**fields)
        except IntegrityError:
            raise ValidationError('You already have a pending request for this listing.')


@transaction.atomic
def accept_request(request_obj, owner):
    """Accept a pending request, reserve the listing, reject competing requests."""
    req, listing = _lock(request_obj)
    _require_owner(listing, owner, 'accept requests')
    if req.status != Request.Status.PENDING:
        raise ValidationError('Only pending requests can be accepted.')
    if listing.status != Listing.Status.AVAILABLE or listing.is_removed:
        raise ValidationError('This listing is no longer available.')
    if not req.requester.is_active:
        raise ValidationError('This student account is no longer active.')

    now = timezone.now()
    req.status = Request.Status.ACCEPTED
    req.confirmed_at = now
    req.save(update_fields=('status', 'confirmed_at', 'updated_at'))

    Request.objects.filter(listing=listing, status=Request.Status.PENDING).exclude(pk=req.pk).update(
        status=Request.Status.REJECTED, updated_at=now,
    )
    listing.status = Listing.Status.RESERVED
    listing.save(update_fields=('status', 'updated_at'))
    request_obj.status, request_obj.confirmed_at = req.status, req.confirmed_at
    return req


@transaction.atomic
def reject_request(request_obj, owner):
    req, listing = _lock(request_obj)
    _require_owner(listing, owner, 'reject requests')
    if req.status != Request.Status.PENDING:
        raise ValidationError('Only pending requests can be rejected.')
    req.status = Request.Status.REJECTED
    req.save(update_fields=('status', 'updated_at'))
    request_obj.status = req.status
    return req


@transaction.atomic
def mark_ready_for_handover(request_obj, owner, handover_details=''):
    req, listing = _lock(request_obj)
    _require_owner(listing, owner, 'update the handover status')
    if req.status != Request.Status.ACCEPTED:
        raise ValidationError('Only confirmed requests can be marked ready for handover.')
    req.status = Request.Status.READY
    req.ready_at = timezone.now()
    if handover_details:
        req.handover_details = handover_details.strip()[:255]
    req.save(update_fields=('status', 'ready_at', 'handover_details', 'updated_at'))
    request_obj.status = req.status
    return req


@transaction.atomic
def mark_payment_received(request_obj, owner):
    """Seller confirms the cash was received at the offline handover."""
    req, listing = _lock(request_obj)
    _require_owner(listing, owner, 'confirm payment')
    if not req.is_order:
        raise ValidationError('Only cash-on-delivery orders have a payment to confirm.')
    if req.status not in Request.ACTIVE_STATUSES:
        raise ValidationError('Payment can only be confirmed for confirmed orders.')
    if req.payment_status == Request.PaymentStatus.PAID:
        raise ValidationError('Payment was already marked as received.')
    req.payment_status = Request.PaymentStatus.PAID
    req.paid_at = timezone.now()
    req.save(update_fields=('payment_status', 'paid_at', 'updated_at'))
    request_obj.payment_status = req.payment_status
    return req


@transaction.atomic
def complete_request(request_obj, user):
    """Complete the offline handover and close the listing."""
    req, listing = _lock(request_obj)
    if req.is_order:
        _require_owner(listing, user, 'complete an order')
        if req.payment_status != Request.PaymentStatus.PAID:
            raise ValidationError('Confirm that you received the cash payment before completing the order.')
    elif user.id not in (listing.owner_id, req.requester_id):
        raise PermissionDenied('Only the participants can complete this request.')
    if req.status not in Request.ACTIVE_STATUSES:
        raise ValidationError('Only confirmed requests can be completed.')

    req.status = Request.Status.COMPLETED
    req.completed_at = timezone.now()
    req.save(update_fields=('status', 'completed_at', 'updated_at'))
    listing.status = FINAL_LISTING_STATUS.get(listing.listing_type, Listing.Status.SOLD)
    listing.save(update_fields=('status', 'updated_at'))
    request_obj.status = req.status
    return req


@transaction.atomic
def cancel_request(request_obj, user):
    """Requester cancels an open request, or owner cancels a confirmed one (e.g. no-show)."""
    req, listing = _lock(request_obj)
    is_requester = req.requester_id == user.id
    is_owner = listing.owner_id == user.id
    if not (is_requester or is_owner):
        raise PermissionDenied('You cannot cancel this request.')
    if is_owner and not is_requester and req.status == Request.Status.PENDING:
        raise ValidationError('Reject a pending request instead of cancelling it.')
    if req.status not in Request.OPEN_STATUSES:
        raise ValidationError('This request can no longer be cancelled.')
    if req.payment_status == Request.PaymentStatus.PAID:
        raise ValidationError('Paid orders cannot be cancelled; complete the handover instead.')

    was_active = req.status in Request.ACTIVE_STATUSES
    req.status = Request.Status.CANCELLED
    req.cancelled_by = user
    req.save(update_fields=('status', 'cancelled_by', 'updated_at'))
    if was_active and listing.status == Listing.Status.RESERVED:
        listing.status = Listing.Status.AVAILABLE
        listing.save(update_fields=('status', 'updated_at'))
    request_obj.status = req.status
    return req


# Backwards-compatible name used by older code/tests.
def cancel_request_restore_listing(request_obj, user=None):
    return cancel_request(request_obj, user or request_obj.requester)


@transaction.atomic
def submit_review(request_obj, user, rating, text=''):
    req = Request.objects.select_for_update().select_related('listing').get(pk=request_obj.pk)
    if req.requester_id != user.id:
        raise PermissionDenied('Only the buyer/requester can review this seller.')
    if req.listing.owner_id == user.id:
        raise ValidationError('You cannot review yourself.')
    if req.status != Request.Status.COMPLETED:
        raise ValidationError('You can review the seller after the handover is completed.')
    if req.rating is not None:
        raise ValidationError('You have already reviewed this transaction.')
    try:
        rating = int(rating)
    except (TypeError, ValueError):
        rating = 0
    if not 1 <= rating <= 5:
        raise ValidationError('Please choose a rating between 1 and 5.')
    req.rating = rating
    req.review_text = (text or '').strip()[:1000]
    req.reviewed_at = timezone.now()
    req.save(update_fields=('rating', 'review_text', 'reviewed_at', 'updated_at'))
    return req
