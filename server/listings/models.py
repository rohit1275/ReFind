from decimal import Decimal

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Avg, Count, OuterRef, Q, Subquery
from django.urls import reverse

from .images import image_url


class User(AbstractUser):
    """One row per campus student or administrator."""

    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=160, blank=True)
    campus_verified = models.BooleanField(
        default=False, help_text='True once the student has confirmed their campus email.'
    )
    email_verified_at = models.DateTimeField(null=True, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    hostel = models.CharField(max_length=100, blank=True)
    role = models.CharField(
        max_length=20,
        choices=(('student', 'Student'), ('admin', 'Administrator')),
        default='student',
    )
    bio = models.TextField(blank=True)
    avatar = models.ImageField(upload_to='avatars/', max_length=255, null=True, blank=True)
    avatar_initials = models.CharField(max_length=4, blank=True)
    is_demo = models.BooleanField(
        default=False, db_index=True,
        help_text='Development/demo account created by seed_demo_marketplace.',
    )

    def save(self, *args, **kwargs):
        if self.first_name or self.last_name:
            computed = f'{self.first_name} {self.last_name}'.strip()
            if computed:
                self.full_name = computed
        if not self.avatar_initials:
            name = self.full_name or self.get_full_name() or self.username
            parts = name.split()
            self.avatar_initials = ''.join(p[0] for p in parts[:2]).upper() if parts else 'U'
        super().save(*args, **kwargs)

    def get_display_name(self):
        return self.full_name or self.get_full_name() or self.username.split('@')[0]

    @property
    def is_moderator(self):
        return self.is_staff or self.is_superuser or self.role == 'admin'

    @property
    def can_transact(self):
        """Verified, active students may create listings, requests and messages."""
        if not self.is_active:
            return False
        if not getattr(settings, 'REQUIRE_EMAIL_VERIFICATION', True):
            return True
        return self.campus_verified or self.is_moderator

    def avatar_url(self, size='avatar'):
        return image_url(self.avatar, size) if self.avatar else ''

    def get_absolute_url(self):
        return reverse('seller-profile', args=[self.pk])

    def get_avg_rating(self):
        value = Request.objects.filter(
            listing__owner=self, status=Request.Status.COMPLETED, rating__isnull=False,
        ).aggregate(avg=Avg('rating'))['avg']
        return round(value, 1) if value is not None else None

    def get_review_count(self):
        return Request.objects.filter(
            listing__owner=self, status=Request.Status.COMPLETED, rating__isnull=False,
        ).count()


class ListingQuerySet(models.QuerySet):
    def public(self):
        """Listings visible to everyone in the marketplace."""
        return self.filter(status=Listing.Status.AVAILABLE, is_removed=False, owner__is_active=True)

    def with_card_data(self):
        """Seller + rating annotations needed by listing cards, in one query."""
        rating = (
            Request.objects.filter(
                listing__owner=OuterRef('owner'),
                status=Request.Status.COMPLETED,
                rating__isnull=False,
            )
            .values('listing__owner')
            .annotate(avg=Avg('rating'))
            .values('avg')[:1]
        )
        return self.select_related('owner').annotate(seller_rating=Subquery(rating))


class Listing(models.Model):
    """A product offered for sale (cash on delivery), exchange, or donation."""

    class Category(models.TextChoices):
        TEXTBOOKS = 'textbooks', 'Textbooks'
        ACADEMIC = 'academic', 'Academic Materials'
        ELECTRONICS = 'electronics', 'Electronics'
        LAPTOPS = 'laptops', 'Laptops & Accessories'
        FURNITURE = 'furniture', 'Furniture'
        BICYCLES = 'bicycles', 'Bicycles'
        SPORTS = 'sports', 'Sports Equipment'
        STATIONERY = 'stationery', 'Stationery'
        ESSENTIALS = 'essentials', 'Hostel Essentials'
        OTHER = 'other', 'Other'

    class Condition(models.TextChoices):
        NEW = 'new', 'New'
        LIKE_NEW = 'like-new', 'Like New'
        GOOD = 'good', 'Good'
        FAIR = 'fair', 'Fair'

    class ListingType(models.TextChoices):
        SELL = 'sell', 'For Sale'
        EXCHANGE = 'exchange', 'For Exchange'
        DONATE = 'donate', 'For Donation'

    class Status(models.TextChoices):
        AVAILABLE = 'available', 'Available'
        RESERVED = 'reserved', 'Reserved'
        SOLD = 'sold', 'Sold'
        EXCHANGED = 'exchanged', 'Exchanged'
        DONATED = 'donated', 'Donated'
        INACTIVE = 'inactive', 'Inactive'

    CATEGORY_ICONS = {
        'textbooks': 'book-open', 'academic': 'graduation-cap', 'electronics': 'headphones',
        'laptops': 'laptop', 'furniture': 'armchair', 'bicycles': 'bike', 'sports': 'dumbbell',
        'stationery': 'pen-tool', 'essentials': 'lamp', 'other': 'package',
    }

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='listings')
    title = models.CharField(max_length=160)
    description = models.TextField()
    category = models.CharField(max_length=20, choices=Category.choices)
    condition = models.CharField(max_length=20, choices=Condition.choices)
    listing_type = models.CharField(max_length=20, choices=ListingType.choices)
    price = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(Decimal('0'))],
    )
    wanted_item_text = models.CharField(max_length=200, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.AVAILABLE)
    image = models.ImageField(upload_to='listings/', max_length=255, null=True, blank=True)
    image2 = models.ImageField(upload_to='listings/', max_length=255, null=True, blank=True)
    image3 = models.ImageField(upload_to='listings/', max_length=255, null=True, blank=True)
    document = models.FileField(upload_to='documents/', max_length=255, null=True, blank=True)
    # Hotlinked stock photo (Unsplash API guidelines require serving from Unsplash's CDN).
    # Used only when the listing has no uploaded photo of its own.
    remote_image_url = models.URLField(max_length=600, blank=True)
    image_provider = models.CharField(max_length=20, blank=True, help_text='e.g. "unsplash" for hotlinked photos.')
    image_credit = models.CharField(max_length=255, blank=True, help_text='Photographer / author name.')
    image_source_url = models.URLField(max_length=500, blank=True, help_text='Photographer profile or source page.')
    remote_download_tracked = models.BooleanField(
        default=False, help_text='Unsplash download endpoint has been triggered for this photo.',
    )
    saved_by = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name='saved_listings', blank=True)
    is_featured = models.BooleanField(default=False, help_text='Shown in Recommended Finds.')
    is_removed = models.BooleanField(
        default=False, help_text='Removed by a moderator; the owner cannot reactivate it.'
    )
    is_demo = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ListingQuerySet.as_manager()

    class Meta:
        ordering = ('-created_at',)
        indexes = [
            models.Index(fields=('status', 'category', 'created_at')),
            models.Index(fields=('status', 'listing_type', 'created_at')),
            models.Index(fields=('price',)),
            models.Index(fields=('listing_type',)),
            models.Index(fields=('owner', 'status')),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(listing_type='sell', price__isnull=False) | ~Q(listing_type='sell'),
                name='sell_listings_require_price',
            ),
            models.CheckConstraint(
                condition=Q(price__isnull=True) | Q(price__gte=0),
                name='listing_price_non_negative',
            ),
        ]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse('listing-detail', args=[self.pk])

    def clean(self):
        if self.listing_type == self.ListingType.SELL and self.price is None:
            raise ValidationError({'price': 'A sale listing must include a price.'})
        if self.price is not None and self.price < 0:
            raise ValidationError({'price': 'Price cannot be negative.'})
        if self.listing_type == self.ListingType.EXCHANGE and not self.wanted_item_text:
            raise ValidationError({'wanted_item_text': 'Exchange listings must say what you want in return.'})
        if self.listing_type != self.ListingType.EXCHANGE:
            self.wanted_item_text = ''
        if self.listing_type == self.ListingType.DONATE:
            self.price = Decimal('0')

    # ── Presentation helpers ────────────────────────────────────────────────
    @property
    def kind(self):
        return self.listing_type

    @property
    def kind_label(self):
        return self.get_listing_type_display()

    @property
    def category_icon(self):
        return self.CATEGORY_ICONS.get(self.category, 'package')

    @property
    def price_label(self):
        if self.listing_type == self.ListingType.DONATE:
            return 'Free'
        if self.listing_type == self.ListingType.EXCHANGE:
            return 'Exchange'
        if self.price is not None:
            return f'₹{self.price:,.0f}'
        return '–'

    @property
    def seller(self):
        return self.owner.get_display_name()

    @property
    def seller_initial(self):
        return self.owner.avatar_initials or self.seller[:2].upper()

    @property
    def rating(self):
        value = getattr(self, 'seller_rating', None)
        if value is None and not hasattr(self, 'seller_rating'):
            value = self.owner.get_avg_rating()
        return f'{value:.1f}' if value is not None else 'New'

    @property
    def image_fields(self):
        return [f for f in (self.image, self.image2, self.image3) if f]

    @property
    def uses_remote_image(self):
        return bool(self.remote_image_url) and not self.image_fields

    def remote_image(self, size='card'):
        """Resized, auto-format hotlink URL (imgix parameters on images.unsplash.com)."""
        from .images import SIZES
        width, height = SIZES.get(size, SIZES['card'])
        sep = '&' if '?' in self.remote_image_url else '?'
        params = f'w={width}&h={height}&fit=crop&crop=entropy&auto=format&q=75' if height else f'w={width}&auto=format&q=80'
        return f'{self.remote_image_url}{sep}{params}'

    def card_image_url(self):
        if self.uses_remote_image:
            return self.remote_image('card')
        fields = self.image_fields
        return image_url(fields[0] if fields else None, 'card')

    def card_image_url_2x(self):
        if self.uses_remote_image:
            return self.remote_image('card2x')
        fields = self.image_fields
        return image_url(fields[0] if fields else None, 'card2x')

    def gallery(self):
        """[(detail_url, thumb_url), ...] for the product gallery."""
        if self.uses_remote_image:
            return [(self.remote_image('detail'), self.remote_image('thumb'))]
        return [(image_url(f, 'detail'), image_url(f, 'thumb')) for f in self.image_fields]

    def get_primary_image_url(self):
        return self.card_image_url()

    @property
    def image_url(self):  # legacy alias used by older templates
        return self.card_image_url()

    def is_available(self):
        return self.status == self.Status.AVAILABLE and not self.is_removed

    @property
    def accepts_requests(self):
        return self.is_available() and self.owner.is_active


class Request(models.Model):
    """A buy (cash-on-delivery order), exchange, or donation request on a listing."""

    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        ACCEPTED = 'accepted', 'Accepted'
        READY = 'ready', 'Ready for Handover'
        REJECTED = 'rejected', 'Rejected'
        CANCELLED = 'cancelled', 'Cancelled'
        COMPLETED = 'completed', 'Completed'

    class PaymentMethod(models.TextChoices):
        NONE = '', 'Not applicable'
        COD = 'cod', 'Cash on Delivery'

    class PaymentStatus(models.TextChoices):
        NOT_APPLICABLE = 'na', 'Not applicable'
        PENDING = 'pending', 'Pending'
        PAID = 'paid', 'Paid'

    ACTIVE_STATUSES = ('accepted', 'ready')
    OPEN_STATUSES = ('pending', 'accepted', 'ready')

    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name='requests')
    requester = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='requests')
    offered_listing = models.ForeignKey(
        Listing, on_delete=models.SET_NULL, null=True, blank=True, related_name='exchange_requests',
    )
    message = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)

    # Cash-on-delivery order fields (sell listings only)
    payment_method = models.CharField(max_length=10, choices=PaymentMethod.choices, blank=True, default='')
    payment_status = models.CharField(
        max_length=10, choices=PaymentStatus.choices, default=PaymentStatus.NOT_APPLICABLE,
    )
    agreed_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    handover_details = models.CharField(
        max_length=255, blank=True, help_text='Agreed meeting place/time for the offline handover.',
    )
    confirmed_at = models.DateTimeField(null=True, blank=True)
    ready_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )

    # Review left by the requester for the seller after completion
    rating = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    review_text = models.TextField(blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('-created_at',)
        indexes = [
            models.Index(fields=('requester', 'status')),
            models.Index(fields=('listing', 'status')),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=('listing', 'requester'), condition=Q(status='pending'),
                name='one_pending_request_per_user',
            ),
            # Database-level guarantee that a listing is never reserved twice.
            models.UniqueConstraint(
                fields=('listing',), condition=Q(status__in=('accepted', 'ready')),
                name='one_active_request_per_listing',
            ),
            models.CheckConstraint(
                condition=Q(rating__isnull=True) | Q(rating__gte=1, rating__lte=5),
                name='request_rating_between_one_and_five',
            ),
            models.CheckConstraint(
                condition=~Q(payment_status='paid') | Q(payment_method='cod'),
                name='paid_requires_cod',
            ),
            models.CheckConstraint(
                condition=Q(rating__isnull=True) | Q(status='completed'),
                name='review_requires_completion',
            ),
        ]

    def __str__(self):
        return f'{self.get_kind_label()} #{self.pk} · {self.listing.title}'

    def get_absolute_url(self):
        return reverse('request-detail', args=[self.pk])

    def clean(self):
        # listing/requester are assigned by the service layer, so they may be unset during form validation.
        if self.listing_id and self.requester_id and self.requester_id == self.listing.owner_id:
            raise ValidationError('You cannot request your own listing.')
        if self.requester_id and self.offered_listing and self.offered_listing.owner_id != self.requester_id:
            raise ValidationError('An exchange offer must belong to the requester.')

    @property
    def is_order(self):
        return self.payment_method == self.PaymentMethod.COD

    def get_kind_label(self):
        return {
            Listing.ListingType.SELL: 'Order',
            Listing.ListingType.EXCHANGE: 'Exchange request',
            Listing.ListingType.DONATE: 'Donation request',
        }.get(self.listing.listing_type, 'Request')

    @property
    def status_label(self):
        """Order-specific wording for COD orders; generic wording otherwise."""
        if self.is_order:
            return {
                'pending': 'Pending Confirmation',
                'accepted': 'Confirmed',
                'ready': 'Ready for Handover',
            }.get(self.status, self.get_status_display())
        return self.get_status_display()

    @property
    def is_open(self):
        return self.status in self.OPEN_STATUSES

    @property
    def can_review(self):
        return self.status == self.Status.COMPLETED and self.rating is None


class Message(models.Model):
    """A single message in a listing-based conversation thread."""

    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name='messages')
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='sent_messages')
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='received_messages',
    )
    body = models.TextField(max_length=2000)
    sent_at = models.DateTimeField(auto_now_add=True)
    is_read = models.BooleanField(default=False)

    class Meta:
        ordering = ('sent_at',)
        indexes = [
            models.Index(fields=('listing', 'sender', 'recipient', 'sent_at')),
            models.Index(fields=('recipient', 'is_read')),
        ]
        constraints = [
            models.CheckConstraint(condition=~Q(sender=models.F('recipient')), name='no_self_messages'),
        ]


class Report(models.Model):
    """A user's report of a problematic listing."""

    class Status(models.TextChoices):
        OPEN = 'open', 'Open'
        RESOLVED = 'resolved', 'Resolved'
        DISMISSED = 'dismissed', 'Dismissed'

    class Reason(models.TextChoices):
        SUSPICIOUS = 'suspicious', 'Suspicious or fraudulent'
        INCORRECT = 'incorrect', 'Incorrect product information'
        INAPPROPRIATE = 'inappropriate', 'Inappropriate content'
        SPAM = 'spam', 'Spam or duplicate'
        OTHER = 'other', 'Other policy violation'

    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name='reports')
    reason_category = models.CharField(max_length=20, choices=Reason.choices, default=Reason.OTHER)
    reason = models.TextField('details')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolution_note = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-created_at',)
        constraints = [
            models.UniqueConstraint(
                fields=('reporter', 'listing'), condition=Q(status='open'),
                name='one_open_report_per_user_listing',
            ),
        ]


class ModerationAction(models.Model):
    """Audit log of administrator moderation actions."""

    class Action(models.TextChoices):
        REMOVE_LISTING = 'remove_listing', 'Removed listing'
        RESTORE_LISTING = 'restore_listing', 'Restored listing'
        FEATURE_LISTING = 'feature_listing', 'Featured listing'
        UNFEATURE_LISTING = 'unfeature_listing', 'Unfeatured listing'
        RESOLVE_REPORT = 'resolve_report', 'Resolved report'
        DISMISS_REPORT = 'dismiss_report', 'Dismissed report'
        SUSPEND_USER = 'suspend_user', 'Suspended user'
        ACTIVATE_USER = 'activate_user', 'Reactivated user'
        VERIFY_USER = 'verify_user', 'Verified user'

    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+')
    action = models.CharField(max_length=30, choices=Action.choices)
    listing = models.ForeignKey(Listing, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    target_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )
    report = models.ForeignKey(Report, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    note = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-created_at',)


def marketplace_stats():
    """Real database-backed counts for the admin dashboard."""
    listing_counts = Listing.objects.aggregate(
        total=Count('id'),
        active=Count('id', filter=Q(status__in=('available', 'reserved'), is_removed=False)),
        available=Count('id', filter=Q(status='available', is_removed=False)),
        reserved=Count('id', filter=Q(status='reserved')),
    )
    user_counts = User.objects.aggregate(
        total=Count('id', filter=Q(is_staff=False)),
        verified=Count('id', filter=Q(is_staff=False, campus_verified=True)),
        suspended=Count('id', filter=Q(is_active=False)),
        demo=Count('id', filter=Q(is_demo=True)),
    )
    request_counts = Request.objects.aggregate(
        total=Count('id'),
        pending=Count('id', filter=Q(status='pending')),
        active=Count('id', filter=Q(status__in=('accepted', 'ready'))),
        completed=Count('id', filter=Q(status='completed')),
        cod_paid=Count('id', filter=Q(payment_status='paid')),
    )
    return {
        'listings': listing_counts,
        'users': user_counts,
        'requests': request_counts,
        'open_reports': Report.objects.filter(status=Report.Status.OPEN).count(),
        'reported_listings': Report.objects.filter(status=Report.Status.OPEN).values('listing').distinct().count(),
    }
