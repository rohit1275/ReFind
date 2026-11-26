"""Registration, email verification, login/logout, profile and password change."""

import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.core.cache import cache
from django.core.mail import send_mail
from django.db.models import Q
from django.shortcuts import redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import url_has_allowed_host_and_scheme, urlsafe_base64_decode, urlsafe_base64_encode
from django.views.decorators.http import require_POST

from ..forms import LoginForm, ProfileForm, RegistrationForm
from ..models import Request, User
from ..tokens import email_verification_token

logger = logging.getLogger(__name__)
LOGIN_ATTEMPT_LIMIT = 10
LOGIN_LOCK_SECONDS = 15 * 60
RESEND_COOLDOWN_SECONDS = 60


def _client_ip(request):
    return request.META.get('REMOTE_ADDR', '')


def _safe_next(request, fallback='home'):
    next_url = request.POST.get('next') or request.GET.get('next')
    if next_url and url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure(),
    ):
        return next_url
    return reverse(fallback)


def send_verification_email(request, user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = email_verification_token.make_token(user)
    link = request.build_absolute_uri(reverse('verify-email', args=[uid, token]))
    body = render_to_string('listings/emails/verify_email.txt', {
        'user': user, 'link': link, 'hours': settings.PASSWORD_RESET_TIMEOUT // 3600,
    })
    try:
        send_mail('Verify your ReFind email', body, settings.DEFAULT_FROM_EMAIL, [user.email])
        return True
    except Exception:  # SMTP failures must be reported, not hidden
        logger.exception('Could not send verification email to user %s', user.pk)
        return False


def auth(request):
    """Combined register / login page."""
    if request.user.is_authenticated:
        return redirect('home')

    screen = request.GET.get('screen', 'login')
    if screen not in {'register', 'login'}:
        screen = 'login'
    register_form = RegistrationForm(prefix='reg')
    login_form = LoginForm(prefix='login')

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'register':
            screen = 'register'
            register_form = RegistrationForm(request.POST, prefix='reg')
            if register_form.is_valid():
                data = register_form.cleaned_data
                first, _, last = data['name'].partition(' ')
                user = User.objects.create_user(
                    username=data['email'], email=data['email'], password=data['password'],
                    first_name=first, last_name=last, full_name=data['name'],
                )
                login(request, user, backend='django.contrib.auth.backends.ModelBackend')
                if not settings.REQUIRE_EMAIL_VERIFICATION:
                    messages.success(request, 'Welcome to ReFind! Your account is ready.')
                    return redirect('home')
                if send_verification_email(request, user):
                    messages.success(request, f'Account created. We sent a verification link to {user.email}.')
                else:
                    messages.error(request, 'Your account was created but the verification email could not be sent. '
                                            'Use “Resend link” to try again.')
                request.session['verify_sent_at'] = timezone.now().timestamp()
                return redirect('verify-pending')

        elif action == 'login':
            screen = 'login'
            login_form = LoginForm(request.POST, prefix='login')
            if login_form.is_valid():
                email = login_form.cleaned_data['email'].strip().lower()
                password = login_form.cleaned_data['password']
                throttle_key = f'login-fail:{_client_ip(request)}:{email}'
                if cache.get(throttle_key, 0) >= LOGIN_ATTEMPT_LIMIT:
                    messages.error(request, 'Too many failed sign-in attempts. Please wait 15 minutes and try again.')
                else:
                    account = User.objects.filter(Q(email__iexact=email) | Q(username__iexact=email)).first()
                    user = authenticate(request, username=account.username if account else email, password=password)
                    if user is not None:
                        cache.delete(throttle_key)
                        login(request, user)
                        if not request.POST.get('remember'):
                            request.session.set_expiry(0)  # expire when the browser closes
                        return redirect(_safe_next(request))
                    cache.set(throttle_key, cache.get(throttle_key, 0) + 1, LOGIN_LOCK_SECONDS)
                    if account and not account.is_active and account.check_password(password):
                        messages.error(request, 'This account has been suspended. Contact the ReFind team.')
                    else:
                        messages.error(request, 'Those sign-in details were not recognised. Check your email and password.')

    return render(request, 'listings/auth.html', {
        'screen': screen,
        'register_form': register_form,
        'login_form': login_form,
        'campus_domains': settings.ALLOWED_CAMPUS_EMAIL_DOMAINS,
        'next': request.GET.get('next', ''),
    })


@require_POST
def logout_view(request):
    logout(request)
    messages.success(request, 'You have been signed out.')
    return redirect('home')


def verify_email(request, uid, token):
    try:
        user = User.objects.get(pk=urlsafe_base64_decode(uid).decode())
    except (User.DoesNotExist, ValueError, TypeError, UnicodeDecodeError, OverflowError):
        user = None

    if user is not None and user.campus_verified:
        messages.info(request, 'Your email is already verified.')
        return redirect('home')
    if user is not None and email_verification_token.check_token(user, token):
        user.campus_verified = True
        user.email_verified_at = timezone.now()
        user.save(update_fields=('campus_verified', 'email_verified_at'))
        if user.is_active:
            login(request, user, backend='django.contrib.auth.backends.ModelBackend')
        messages.success(request, 'Email verified — welcome to ReFind!')
        return redirect('home')
    messages.error(request, 'That verification link is invalid or has expired. Request a new one below.')
    return redirect('verify-pending' if request.user.is_authenticated else 'auth')


@login_required
def verify_pending(request):
    if request.user.can_transact:
        return redirect('home')
    if request.method == 'POST':
        last = request.session.get('verify_sent_at', 0)
        if timezone.now().timestamp() - last < RESEND_COOLDOWN_SECONDS:
            messages.warning(request, 'Please wait a minute before requesting another link.')
        elif send_verification_email(request, request.user):
            request.session['verify_sent_at'] = timezone.now().timestamp()
            messages.success(request, f'A new verification link was sent to {request.user.email}.')
        else:
            messages.error(request, 'We could not send the email right now. Please try again shortly.')
        return redirect('verify-pending')
    return render(request, 'listings/verify_pending.html')


@login_required
def profile(request):
    if request.method == 'POST':
        form = ProfileForm(request.POST, request.FILES, instance=request.user)
        if form.is_valid():
            try:
                form.save()
            except OSError as exc:
                logger.warning('Avatar upload failed for user %s: %s', request.user.pk, exc)
                form.add_error('avatar', 'Your photo could not be uploaded right now. Please try again.')
            else:
                messages.success(request, 'Profile updated.')
                return redirect('profile')
        request.user.refresh_from_db()
    else:
        form = ProfileForm(instance=request.user)

    user = request.user
    return render(request, 'listings/profile.html', {
        'form': form,
        'listings_count': user.listings.exclude(is_removed=True).count(),
        'completed_count': Request.objects.filter(
            Q(requester=user) | Q(listing__owner=user), status=Request.Status.COMPLETED,
        ).count(),
        'avg_rating': user.get_avg_rating(),
    })


@login_required
def password_change(request):
    form = PasswordChangeForm(request.user, request.POST or None)
    for field in form.fields.values():
        field.widget.attrs['class'] = 'rf-input'
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)
        messages.success(request, 'Your password was changed.')
        return redirect('profile')
    return render(request, 'listings/password_change.html', {'form': form})
