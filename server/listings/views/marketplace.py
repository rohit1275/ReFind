"""Public marketplace: home sections, search/filter/sort, categories, seller profiles."""

from decimal import Decimal, InvalidOperation

from django.contrib.postgres.search import SearchQuery, SearchRank, SearchVector
from django.core.paginator import Paginator
from django.db import connection
from django.db.models import F, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, render

from ..models import Listing, Request, User

PAGE_SIZE = 24
KIND_ALIASES = {
    'sale': 'sell', 'sell': 'sell', 'buy': 'sell',
    'exchange': 'exchange',
    'donation': 'donate', 'donate': 'donate', 'free': 'donate',
}
SORTS = {
    'newest': 'Newest first',
    'oldest': 'Oldest first',
    'price-low': 'Price: low to high',
    'price-high': 'Price: high to low',
}
AFFORDABLE_MAX = Decimal('500')
RECENTLY_VIEWED_KEY = 'recently_viewed'
FILTER_KEYS = ('q', 'category', 'kind', 'condition', 'min_price', 'max_price', 'sort', 'availability', 'page')


def _parse_price(value):
    try:
        price = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        return None
    if price.is_nan() or price < 0 or price > Decimal('10000000'):
        return None
    return price.quantize(Decimal('1'))


def clean_filters(params):
    """Validate GET parameters; invalid values are ignored instead of erroring."""
    categories = dict(Listing.Category.choices)
    conditions = dict(Listing.Condition.choices)
    q = ' '.join(params.get('q', '').split())[:100]
    category = params.get('category', '').strip().lower()
    kind = KIND_ALIASES.get(params.get('kind', '').strip().lower(), '')
    condition = params.get('condition', '').strip().lower()
    sort = params.get('sort', '').strip().lower()
    availability = params.get('availability', '').strip().lower()
    min_price = _parse_price(params.get('min_price', '')) if params.get('min_price') else None
    max_price = _parse_price(params.get('max_price', '')) if params.get('max_price') else None
    if min_price is not None and max_price is not None and min_price > max_price:
        min_price, max_price = max_price, min_price
    return {
        'q': q,
        'category': category if category in categories else '',
        'kind': kind,
        'condition': condition if condition in conditions else '',
        'min_price': min_price,
        'max_price': max_price,
        'sort': sort if sort in SORTS else ('relevance' if q else 'newest'),
        'availability': availability if availability in {'available', 'reserved', 'all'} else 'available',
    }


def _search(queryset, q):
    category_hits = [value for value, label in Listing.Category.choices if q.lower() in label.lower() or q.lower() == value]
    text_q = Q(title__icontains=q) | Q(description__icontains=q) | Q(wanted_item_text__icontains=q)
    if category_hits:
        text_q |= Q(category__in=category_hits)
    if connection.vendor == 'postgresql':
        vector = SearchVector('title', weight='A', config='english') + SearchVector('description', weight='B', config='english')
        query = SearchQuery(q, search_type='websearch', config='english')
        queryset = queryset.annotate(search_rank=SearchRank(vector, query))
        return queryset.filter(Q(search_rank__gt=0) | text_q)
    return queryset.filter(text_q)


def filter_listings(filters, queryset=None):
    if queryset is None:
        queryset = Listing.objects.filter(is_removed=False, owner__is_active=True)
    status = {
        'available': [Listing.Status.AVAILABLE],
        'reserved': [Listing.Status.RESERVED],
        'all': [Listing.Status.AVAILABLE, Listing.Status.RESERVED],
    }[filters['availability']]
    queryset = queryset.filter(status__in=status)
    if filters['category']:
        queryset = queryset.filter(category=filters['category'])
    if filters['kind']:
        queryset = queryset.filter(listing_type=filters['kind'])
    if filters['condition']:
        queryset = queryset.filter(condition=filters['condition'])
    if filters['min_price'] is not None:
        queryset = queryset.filter(price__gte=filters['min_price'])
    if filters['max_price'] is not None:
        queryset = queryset.filter(Q(price__lte=filters['max_price']) | Q(listing_type='donate'))
    if filters['q']:
        queryset = _search(queryset, filters['q'])

    sort = filters['sort']
    if sort == 'oldest':
        queryset = queryset.order_by('created_at', 'id')
    elif sort == 'price-low':
        queryset = queryset.order_by(F('price').asc(nulls_last=True), '-created_at')
    elif sort == 'price-high':
        queryset = queryset.order_by(F('price').desc(nulls_last=True), '-created_at')
    elif sort == 'relevance' and connection.vendor == 'postgresql':
        queryset = queryset.order_by('-search_rank', '-created_at')
    else:
        queryset = queryset.order_by('-created_at', '-id')
    return queryset.with_card_data()


def saved_ids_for(user):
    if not user.is_authenticated:
        return set()
    return set(user.saved_listings.values_list('id', flat=True))


def _querystring_without_page(request):
    params = request.GET.copy()
    params.pop('page', None)
    for key in list(params.keys()):
        if key not in FILTER_KEYS or not params.get(key):
            params.pop(key)
    return params.urlencode()


def _home_sections(request):
    base = Listing.objects.public().with_card_data()
    sections = [
        ('recent', 'Recently Added', 'Fresh from your campus', base.order_by('-created_at'), ''),
        ('recommended', 'Recommended Finds', 'Well-kept items worth a look',
         base.filter(Q(is_featured=True) | Q(condition__in=('new', 'like-new'))).order_by('-is_featured', '-created_at'), '?condition=like-new'),
        ('study', 'Textbooks & Study Materials', 'Books, notes, lab gear and stationery',
         base.filter(category__in=('textbooks', 'academic', 'stationery')), '?category=textbooks'),
        ('electronics', 'Electronics & Laptops', 'Gadgets, laptops and accessories',
         base.filter(category__in=('electronics', 'laptops')), '?category=electronics'),
        ('home', 'Furniture & Hostel Essentials', 'Set up your room for less',
         base.filter(category__in=('furniture', 'essentials')), '?category=furniture'),
        ('active', 'Bicycles & Sports', 'Get moving around campus',
         base.filter(category__in=('bicycles', 'sports')), '?category=bicycles'),
        ('exchange', 'Exchange Corner', 'Swap what you have for what you need',
         base.filter(listing_type='exchange'), '?kind=exchange'),
        ('free', 'Free & Donation Items', 'Given away by fellow students',
         base.filter(listing_type='donate'), '?kind=donate'),
        ('affordable', 'Affordable Finds', f'Under ₹{AFFORDABLE_MAX:,.0f}',
         base.filter(listing_type='sell', price__lte=AFFORDABLE_MAX).order_by('price', '-created_at'),
         f'?kind=sell&max_price={AFFORDABLE_MAX:.0f}&sort=price-low'),
    ]
    result = []
    for key, title, subtitle, qs, link in sections:
        items = list(qs[:8])
        if items:  # never render empty sections
            result.append({'key': key, 'title': title, 'subtitle': subtitle, 'items': items, 'link': link})
    return result


def _recently_viewed(request):
    ids = request.session.get(RECENTLY_VIEWED_KEY, [])[:8]
    if not ids:
        return []
    found = {l.id: l for l in Listing.objects.public().with_card_data().filter(id__in=ids)}
    return [found[i] for i in ids if i in found]


def home(request, category_slug=None):
    params = request.GET.copy()
    if category_slug:
        if category_slug not in dict(Listing.Category.choices):
            raise Http404('Unknown category')
        params['category'] = category_slug
    filters = clean_filters(params)
    browsing = bool(category_slug) or any(request.GET.get(k) for k in FILTER_KEYS)

    queryset = filter_listings(filters)
    page_obj = Paginator(queryset, PAGE_SIZE).get_page(request.GET.get('page', 1))

    context = {
        'listings': page_obj,
        'page_obj': page_obj,
        'listing_count': page_obj.paginator.count,
        'filters': filters,
        'saved_ids': saved_ids_for(request.user),
        'page_query': _querystring_without_page(request),
        'sorts': SORTS,
        'categories': Listing.Category.choices,
        'conditions': Listing.Condition.choices,
        'category_icons': Listing.CATEGORY_ICONS,
        'active_category_label': dict(Listing.Category.choices).get(filters['category'], ''),
        'browsing': browsing,
        'category_slug': category_slug or '',
    }
    if request.headers.get('HX-Request') and not request.headers.get('HX-Boosted'):
        context['is_htmx'] = True
        return render(request, 'listings/partials/listing_grid.html', context)

    if not browsing:
        context['sections'] = _home_sections(request)
        context['recently_viewed'] = _recently_viewed(request)
        context['type_counts'] = {
            row: Listing.objects.public().filter(listing_type=row).count() for row in ('sell', 'exchange', 'donate')
        }
    return render(request, 'listings/home.html', context)


def remember_viewed(request, listing_id):
    ids = [i for i in request.session.get(RECENTLY_VIEWED_KEY, []) if i != listing_id]
    request.session[RECENTLY_VIEWED_KEY] = [listing_id] + ids[:11]


def seller_profile(request, pk):
    seller = get_object_or_404(User, pk=pk, is_active=True)
    listings = list(
        Listing.objects.filter(owner=seller, is_removed=False, status__in=('available', 'reserved'))
        .with_card_data().order_by('status', '-created_at')
    )
    reviews = (
        Request.objects.filter(listing__owner=seller, status=Request.Status.COMPLETED, rating__isnull=False)
        .select_related('requester', 'listing').order_by('-reviewed_at', '-updated_at')
    )
    completed_count = Request.objects.filter(listing__owner=seller, status=Request.Status.COMPLETED).count()
    return render(request, 'listings/seller_profile.html', {
        'seller': seller,
        'listings': listings,
        'reviews': reviews[:20],
        'review_count': reviews.count(),
        'avg_rating': seller.get_avg_rating(),
        'completed_count': completed_count,
        'saved_ids': saved_ids_for(request.user),
        'is_self': request.user.is_authenticated and request.user.pk == seller.pk,
    })
