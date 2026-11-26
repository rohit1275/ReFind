"""Authorization helpers enforced in views (never only in templates)."""

from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.shortcuts import redirect


def campus_verified_required(view_func):
    """Require a logged-in, active, campus-verified account for marketplace actions."""

    @login_required
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.can_transact:
            if request.headers.get('HX-Request'):
                response = HttpResponse(status=204)
                response['HX-Redirect'] = '/auth/verify/pending/'
                return response
            messages.warning(request, 'Please verify your campus email to use this feature.')
            return redirect('verify-pending')
        return view_func(request, *args, **kwargs)

    return wrapper


def moderator_required(view_func):
    """Backend enforcement of administrator-only routes."""

    @login_required
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_moderator:
            raise PermissionDenied('Administrator access required.')
        return view_func(request, *args, **kwargs)

    return wrapper
