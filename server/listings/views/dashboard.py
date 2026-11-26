"""Administrator dashboard: real statistics, moderation, user and request management."""

from django.contrib import messages
from django.core.paginator import Paginator
from django.db import connection, transaction
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from ..decorators import moderator_required
from ..models import Listing, ModerationAction, Report, Request, User, marketplace_stats

A = ModerationAction.Action


@moderator_required
def admin_dashboard(request):
    category_rows = {
        row['category']: row for row in
        Listing.objects.values('category').annotate(
            total=Count('id'), available=Count('id', filter=Q(status='available', is_removed=False)),
        )
    }
    categories = [
        {'value': value, 'label': label,
         'total': category_rows.get(value, {}).get('total', 0),
         'available': category_rows.get(value, {}).get('available', 0)}
        for value, label in Listing.Category.choices
    ]
    max_total = max([c['total'] for c in categories] + [1])
    for c in categories:
        c['pct'] = round(100 * c['total'] / max_total)

    return render(request, 'listings/dashboard/overview.html', {
        'stats': marketplace_stats(),
        'categories': categories,
        'recent_actions': ModerationAction.objects.select_related('actor', 'listing', 'target_user')[:10],
        'recent_requests': Request.objects.select_related('listing', 'requester')[:8],
        'recent_listings': Listing.objects.select_related('owner')[:8],
        'recent_reports': Report.objects.filter(status='open').select_related('listing', 'reporter')[:6],
        'section': 'overview',
    })


@moderator_required
def dashboard_reports(request):
    status = request.GET.get('status', 'open')
    qs = Report.objects.select_related('listing', 'listing__owner', 'reporter', 'resolved_by')
    if status in dict(Report.Status.choices):
        qs = qs.filter(status=status)
    page_obj = Paginator(qs, 25).get_page(request.GET.get('page'))
    return render(request, 'listings/dashboard/reports.html', {
        'page_obj': page_obj, 'status': status, 'statuses': Report.Status.choices, 'section': 'reports',
    })


@moderator_required
def dashboard_listings(request):
    q = request.GET.get('q', '').strip()[:100]
    status = request.GET.get('status', '')
    qs = Listing.objects.select_related('owner').annotate(open_reports=Count('reports', filter=Q(reports__status='open')))
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(owner__email__icontains=q) | Q(owner__full_name__icontains=q))
    if status == 'removed':
        qs = qs.filter(is_removed=True)
    elif status == 'featured':
        qs = qs.filter(is_featured=True)
    elif status == 'demo':
        qs = qs.filter(is_demo=True)
    elif status in dict(Listing.Status.choices):
        qs = qs.filter(status=status)
    page_obj = Paginator(qs.order_by('-created_at'), 25).get_page(request.GET.get('page'))
    return render(request, 'listings/dashboard/listings.html', {
        'page_obj': page_obj, 'q': q, 'status': status, 'statuses': Listing.Status.choices, 'section': 'listings',
    })


@moderator_required
def dashboard_users(request):
    q = request.GET.get('q', '').strip()[:100]
    status = request.GET.get('status', '')
    qs = User.objects.annotate(
        listing_total=Count('listings', distinct=True),
    )
    if q:
        qs = qs.filter(Q(email__icontains=q) | Q(full_name__icontains=q) | Q(username__icontains=q))
    if status == 'unverified':
        qs = qs.filter(campus_verified=False)
    elif status == 'suspended':
        qs = qs.filter(is_active=False)
    elif status == 'staff':
        qs = qs.filter(Q(is_staff=True) | Q(role='admin'))
    elif status == 'demo':
        qs = qs.filter(is_demo=True)
    page_obj = Paginator(qs.order_by('-date_joined'), 25).get_page(request.GET.get('page'))
    return render(request, 'listings/dashboard/users.html', {
        'page_obj': page_obj, 'q': q, 'status': status, 'section': 'users',
    })


@moderator_required
def dashboard_requests(request):
    status = request.GET.get('status', '')
    kind = request.GET.get('kind', '')
    qs = Request.objects.select_related('listing', 'listing__owner', 'requester')
    if status in dict(Request.Status.choices):
        qs = qs.filter(status=status)
    if kind in dict(Listing.ListingType.choices):
        qs = qs.filter(listing__listing_type=kind)
    page_obj = Paginator(qs, 25).get_page(request.GET.get('page'))
    return render(request, 'listings/dashboard/requests.html', {
        'page_obj': page_obj, 'status': status, 'kind': kind,
        'statuses': Request.Status.choices, 'kinds': Listing.ListingType.choices, 'section': 'requests',
    })


def _remove_listing(listing, actor):
    """Hide a listing and close any open requests on it."""
    listing.is_removed = True
    listing.is_featured = False
    if listing.status in (Listing.Status.AVAILABLE, Listing.Status.RESERVED):
        listing.status = Listing.Status.INACTIVE
    listing.save(update_fields=('is_removed', 'is_featured', 'status', 'updated_at'))
    listing.requests.filter(status=Request.Status.PENDING).update(status=Request.Status.REJECTED)
    listing.requests.filter(status__in=Request.ACTIVE_STATUSES).exclude(payment_status='paid').update(
        status=Request.Status.CANCELLED, cancelled_by=actor,
    )


@require_POST
@moderator_required
def dashboard_action(request):
    actor = request.user
    action = request.POST.get('action', '')
    note = request.POST.get('note', '').strip()[:255]
    target = request.POST.get('target_id', '')
    log = {'actor': actor, 'note': note}

    with transaction.atomic():
        if action in ('resolve_report', 'dismiss_report', 'remove_reported_listing'):
            report = get_object_or_404(Report.objects.select_for_update(), pk=target)
            if action == 'remove_reported_listing':
                _remove_listing(report.listing, actor)
                ModerationAction.objects.create(action=A.REMOVE_LISTING, listing=report.listing, report=report, **log)
                # Resolve every open report on the same listing.
                Report.objects.filter(listing=report.listing, status='open').update(
                    status=Report.Status.RESOLVED, resolved_by=actor, resolved_at=timezone.now(),
                    resolution_note=note or 'Listing removed',
                )
                messages.success(request, f'Removed “{report.listing.title}” and resolved its reports.')
            else:
                report.status = Report.Status.RESOLVED if action == 'resolve_report' else Report.Status.DISMISSED
                report.resolved_by, report.resolved_at, report.resolution_note = actor, timezone.now(), note
                report.save(update_fields=('status', 'resolved_by', 'resolved_at', 'resolution_note'))
                ModerationAction.objects.create(
                    action=A.RESOLVE_REPORT if action == 'resolve_report' else A.DISMISS_REPORT,
                    listing=report.listing, report=report, **log,
                )
                messages.success(request, f'Report {report.get_status_display().lower()}.')

        elif action in ('remove_listing', 'restore_listing', 'feature_listing', 'unfeature_listing'):
            listing = get_object_or_404(Listing.objects.select_for_update(), pk=target)
            if action == 'remove_listing':
                _remove_listing(listing, actor)
                messages.success(request, f'Removed “{listing.title}”.')
            elif action == 'restore_listing':
                listing.is_removed = False
                if listing.status == Listing.Status.INACTIVE:
                    listing.status = Listing.Status.AVAILABLE
                listing.save(update_fields=('is_removed', 'status', 'updated_at'))
                messages.success(request, f'Restored “{listing.title}”.')
            else:
                if action == 'feature_listing' and not listing.is_available():
                    messages.error(request, 'Only available listings can be featured.')
                    return redirect(_next(request))
                listing.is_featured = action == 'feature_listing'
                listing.save(update_fields=('is_featured', 'updated_at'))
                messages.success(request, f'{"Featured" if listing.is_featured else "Unfeatured"} “{listing.title}”.')
            ModerationAction.objects.create(action=action, listing=listing, **log)

        elif action in ('suspend_user', 'activate_user', 'verify_user'):
            target_user = get_object_or_404(User.objects.select_for_update(), pk=target)
            if action == 'suspend_user':
                if target_user.is_moderator or target_user.pk == actor.pk:
                    messages.error(request, 'Administrator accounts cannot be suspended here.')
                    return redirect(_next(request))
                target_user.is_active = False
                target_user.save(update_fields=('is_active',))
                Request.objects.filter(requester=target_user, status='pending').update(status=Request.Status.CANCELLED)
                messages.success(request, f'Suspended {target_user.email}.')
            elif action == 'activate_user':
                target_user.is_active = True
                target_user.save(update_fields=('is_active',))
                messages.success(request, f'Reactivated {target_user.email}.')
            else:
                target_user.campus_verified = True
                target_user.email_verified_at = target_user.email_verified_at or timezone.now()
                target_user.save(update_fields=('campus_verified', 'email_verified_at'))
                messages.success(request, f'Marked {target_user.email} as verified.')
            ModerationAction.objects.create(action=action, target_user=target_user, **log)
        else:
            messages.error(request, 'Unknown moderation action.')
    return redirect(_next(request))


def _next(request):
    next_url = request.POST.get('next', '')
    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return next_url
    return reverse('admin-dashboard')


def healthz(request):
    """Liveness/readiness probe for Render/Railway. Never exposes connection details."""
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
            cursor.fetchone()
        db = 'ok'
    except Exception:
        db = 'unavailable'
    status = 200 if db == 'ok' else 503
    return JsonResponse({'status': 'ok' if status == 200 else 'degraded', 'database': db}, status=status)
