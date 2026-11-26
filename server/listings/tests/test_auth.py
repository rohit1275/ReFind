import re

from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from listings.models import User

from .helpers import PASSWORD, make_listing, make_user


class RegistrationVerificationTests(TestCase):
    def register(self, email='new.student@campus.test', password='Very-Strong-Pass-91', **overrides):
        data = {'action': 'register', 'reg-name': 'New Student', 'reg-email': email,
                'reg-password': password, 'reg-confirm_password': password}
        data.update(overrides)
        return self.client.post(reverse('auth') + '?screen=register', data)

    def test_registration_requires_campus_domain(self):
        response = self.register(email='someone@gmail.com')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Please use an email address from @campus.test')
        self.assertFalse(User.objects.filter(email='someone@gmail.com').exists())

    def test_subdomain_of_campus_domain_is_accepted(self):
        self.register(email='a.b@cse.campus.test')
        self.assertTrue(User.objects.filter(email='a.b@cse.campus.test').exists())

    def test_weak_or_mismatched_passwords_rejected(self):
        self.register(password='12345678')
        self.assertFalse(User.objects.exists())
        self.register(**{'reg-confirm_password': 'different-Pass-1'})
        self.assertFalse(User.objects.exists())

    def test_duplicate_email_rejected(self):
        make_user('taken')
        response = self.register(email='TAKEN@campus.test')
        self.assertContains(response, 'already exists')

    def test_full_verification_flow(self):
        response = self.register()
        self.assertRedirects(response, reverse('verify-pending'))
        user = User.objects.get(email='new.student@campus.test')
        self.assertFalse(user.campus_verified)
        self.assertEqual(len(mail.outbox), 1)

        # Unverified users cannot create listings.
        response = self.client.get(reverse('listing-create'))
        self.assertRedirects(response, reverse('verify-pending'))

        link = re.search(r'https?://\S+/auth/verify/\S+/', mail.outbox[0].body).group(0)
        path = link.split('testserver', 1)[1]
        self.client.get(path)
        user.refresh_from_db()
        self.assertTrue(user.campus_verified)
        self.assertIsNotNone(user.email_verified_at)
        self.assertEqual(self.client.get(reverse('listing-create')).status_code, 200)

        # Token is single use: once verified it no longer validates.
        from listings.tokens import email_verification_token
        token = path.rstrip('/').rsplit('/', 1)[-1]
        self.assertFalse(email_verification_token.check_token(user, token))

    def test_invalid_token_rejected(self):
        user = make_user('pending', verified=False)
        self.client.force_login(user)
        self.client.get(reverse('verify-email', args=['MQ', 'bad-token']))
        user.refresh_from_db()
        self.assertFalse(user.campus_verified)

    def test_resend_verification_has_cooldown(self):
        user = make_user('pending', verified=False)
        self.client.force_login(user)
        self.client.post(reverse('verify-pending'))
        self.client.post(reverse('verify-pending'))
        self.assertEqual(len(mail.outbox), 1)

    @override_settings(REQUIRE_EMAIL_VERIFICATION=False)
    def test_verification_can_be_disabled_by_setting(self):
        response = self.register()
        self.assertRedirects(response, reverse('home'))
        user = User.objects.get(email='new.student@campus.test')
        self.assertTrue(user.can_transact)
        self.assertFalse(user.campus_verified)


class LoginLogoutTests(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()  # login throttle counters live in the cache
        self.user = make_user('aman')

    def login(self, password=PASSWORD, next_url=''):
        url = reverse('auth') + '?screen=login'
        return self.client.post(url, {'action': 'login', 'login-email': 'AMAN@campus.test',
                                      'login-password': password, 'next': next_url, 'remember': '1'})

    def test_login_success_and_logout_requires_post(self):
        self.assertRedirects(self.login(), reverse('home'))
        self.assertEqual(self.client.get(reverse('logout')).status_code, 405)
        self.client.post(reverse('logout'))
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_wrong_password(self):
        response = self.login(password='nope')
        self.assertContains(response, 'not recognised')

    def test_rejects_external_next(self):
        self.assertRedirects(self.login(next_url='https://evil.example/'), reverse('home'))

    def test_safe_next_is_followed(self):
        listing = make_listing(make_user('seller'))
        response = self.login(next_url=reverse('listing-detail', args=[listing.pk]))
        self.assertRedirects(response, reverse('listing-detail', args=[listing.pk]))

    def test_suspended_user_sees_message(self):
        self.user.is_active = False
        self.user.save()
        self.assertContains(self.login(), 'suspended')

    def test_brute_force_lockout(self):
        for _ in range(10):
            self.login(password='bad')
        self.assertContains(self.login(), 'Too many failed')


class PasswordAndProfileTests(TestCase):
    def setUp(self):
        self.user = make_user('priya')
        self.client.force_login(self.user)

    def test_password_reset_email_sent(self):
        self.client.post(reverse('logout'))
        self.client.post(reverse('password_reset'), {'email': 'priya@campus.test'})
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('/password-reset/', mail.outbox[0].body)

    def test_password_change(self):
        response = self.client.post(reverse('password-change'), {
            'old_password': PASSWORD, 'new_password1': 'Another-Strong-77', 'new_password2': 'Another-Strong-77',
        })
        self.assertRedirects(response, reverse('profile'))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('Another-Strong-77'))

    def test_profile_update_and_avatar_validation(self):
        from .helpers import image_upload
        response = self.client.post(reverse('profile'), {
            'first_name': 'Priya', 'last_name': 'Nair', 'phone': '+91 98765 43210', 'hostel': 'Block C',
            'bio': 'Final-year CSE', 'avatar': image_upload('me.png', 'PNG', (400, 400)),
        })
        self.assertRedirects(response, reverse('profile'))
        self.user.refresh_from_db()
        self.assertEqual(self.user.full_name, 'Priya Nair')
        self.assertTrue(self.user.avatar.name.endswith('.webp'))

        from django.core.files.uploadedfile import SimpleUploadedFile
        fake = SimpleUploadedFile('evil.jpg', b'<?php echo 1; ?>', content_type='image/jpeg')
        response = self.client.post(reverse('profile'), {'first_name': 'Priya', 'avatar': fake})
        self.assertContains(response, 'valid image')


class AnyEmailRegistrationTests(TestCase):
    """Default deployment: no domain allow-list, verification only when SMTP is configured."""

    @override_settings(ALLOWED_CAMPUS_EMAIL_DOMAINS=[], REQUIRE_EMAIL_VERIFICATION=False)
    def test_any_email_domain_can_register_and_list_immediately(self):
        for email in ('someone@gmail.com', 'student@outlook.in', 'a.b@yahoo.co.uk'):
            self.client.post(reverse('logout'))
            response = self.client.post(reverse('auth') + '?screen=register', {
                'action': 'register', 'reg-name': 'Any Student', 'reg-email': email,
                'reg-password': 'Very-Strong-Pass-91', 'reg-confirm_password': 'Very-Strong-Pass-91'})
            self.assertRedirects(response, reverse('home'))
            user = User.objects.get(email=email)
            self.assertTrue(user.can_transact)
            self.assertFalse(user.campus_verified)  # never claims a verification that did not happen
            self.assertEqual(self.client.get(reverse('listing-create')).status_code, 200)

    def test_verification_default_follows_smtp_configuration(self):
        import importlib, os
        from unittest import mock
        import refind.settings as s
        with mock.patch.dict(os.environ, {'EMAIL_HOST': '', 'DEBUG': 'True'}, clear=False):
            os.environ.pop('REQUIRE_EMAIL_VERIFICATION', None)
            self.assertFalse(importlib.reload(s).REQUIRE_EMAIL_VERIFICATION)
        with mock.patch.dict(os.environ, {'EMAIL_HOST': 'smtp.example.com', 'DEBUG': 'True'}, clear=False):
            self.assertTrue(importlib.reload(s).REQUIRE_EMAIL_VERIFICATION)
        importlib.reload(s)
