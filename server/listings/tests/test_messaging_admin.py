from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from listings.models import Listing, Message, ModerationAction, Report, Request, User

from .helpers import make_listing, make_user


class MessagingTests(TestCase):
    """Workflow D."""

    def setUp(self):
        self.seller, self.buyer, self.stranger = make_user('seller'), make_user('buyer'), make_user('stranger')
        self.listing = make_listing(self.seller)

    def test_conversation_unread_and_read(self):
        self.client.force_login(self.buyer)
        response = self.client.get(reverse('start-conversation', args=[self.listing.pk]))
        self.assertRedirects(response, reverse('message-thread', args=[self.listing.pk, self.seller.pk]))
        response = self.client.post(reverse('send-message', args=[self.listing.pk, self.seller.pk]),
                                    {'body': 'Hi! Is this available?'}, HTTP_HX_REQUEST='true')
        self.assertContains(response, 'Is this available?')

        self.client.force_login(self.seller)
        self.assertEqual(self.client.get(reverse('home')).context['unread_messages'], 1)
        badges = self.client.get(reverse('nav-badges'))
        self.assertContains(badges, 'id="nav-unread"')
        inbox = self.client.get(reverse('inbox'))
        self.assertEqual(inbox.context['conversations'][0]['unread'], 1)
        self.client.get(reverse('thread-messages', args=[self.listing.pk, self.buyer.pk]))
        self.assertFalse(Message.objects.filter(is_read=False).exists())
        self.client.post(reverse('send-message', args=[self.listing.pk, self.buyer.pk]), {'body': 'Yes it is.'})
        self.assertEqual(Message.objects.count(), 2)

    def test_no_self_messaging_and_empty_messages(self):
        self.client.force_login(self.seller)
        self.client.get(reverse('start-conversation', args=[self.listing.pk]))
        self.client.post(reverse('send-message', args=[self.listing.pk, self.seller.pk]), {'body': 'me'})
        self.client.force_login(self.buyer)
        self.client.post(reverse('send-message', args=[self.listing.pk, self.seller.pk]), {'body': '   '})
        self.assertFalse(Message.objects.exists())

    def test_cannot_read_other_conversations(self):
        Message.objects.create(listing=self.listing, sender=self.buyer, recipient=self.seller, body='private')
        self.client.force_login(self.stranger)
        response = self.client.get(reverse('message-thread', args=[self.listing.pk, self.buyer.pk]))
        self.assertRedirects(response, reverse('inbox'))
        self.assertEqual(self.client.get(reverse('thread-messages', args=[self.listing.pk, self.buyer.pk])).status_code, 404)

    def test_owner_cannot_cold_message_strangers(self):
        self.client.force_login(self.seller)
        self.client.post(reverse('send-message', args=[self.listing.pk, self.stranger.pk]), {'body': 'spam'})
        self.assertFalse(Message.objects.exists())


class AdminModerationTests(TestCase):
    """Workflow E and admin authorization."""

    def setUp(self):
        self.admin = make_user('moderator', is_staff=True)
        self.student = make_user('student')
        self.seller = make_user('seller')
        self.listing = make_listing(self.seller)

    def test_admin_routes_are_protected(self):
        for name in ('admin-dashboard', 'dashboard-reports', 'dashboard-listings', 'dashboard-users', 'dashboard-requests'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 302)  # login required
            self.client.force_login(self.student)
            self.assertEqual(self.client.get(reverse(name)).status_code, 403)
            self.client.logout()
        self.client.force_login(self.student)
        response = self.client.post(reverse('dashboard-action'), {'action': 'remove_listing', 'target_id': self.listing.pk})
        self.assertEqual(response.status_code, 403)
        self.listing.refresh_from_db()
        self.assertFalse(self.listing.is_removed)

    def test_dashboard_statistics_are_real(self):
        make_listing(self.seller, 'Second', status='reserved')
        self.client.force_login(self.admin)
        stats = self.client.get(reverse('admin-dashboard')).context['stats']
        self.assertEqual(stats['listings']['available'], 1)
        self.assertEqual(stats['listings']['reserved'], 1)
        self.assertEqual(stats['users']['total'], 2)  # staff excluded

    def test_report_to_removal_flow(self):
        Request.objects.create(listing=self.listing, requester=self.student, payment_method='cod', payment_status='pending')
        report = Report.objects.create(reporter=self.student, listing=self.listing, reason_category='suspicious', reason='Looks like a scam listing')
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse('dashboard-reports')), 'Looks like a scam')
        self.client.post(reverse('dashboard-action'), {'action': 'remove_reported_listing', 'target_id': report.pk, 'note': 'Confirmed scam'})
        self.listing.refresh_from_db(); report.refresh_from_db()
        self.assertTrue(self.listing.is_removed)
        self.assertEqual(self.listing.status, 'inactive')
        self.assertEqual(report.status, 'resolved')
        self.assertEqual(report.resolved_by, self.admin)
        self.assertEqual(Request.objects.get().status, 'rejected')
        self.assertTrue(ModerationAction.objects.filter(action='remove_listing', listing=self.listing).exists())
        self.assertNotIn(self.listing, Listing.objects.public())

    def test_dismiss_and_suspend(self):
        report = Report.objects.create(reporter=self.student, listing=self.listing, reason='not really a problem')
        self.client.force_login(self.admin)
        self.client.post(reverse('dashboard-action'), {'action': 'dismiss_report', 'target_id': report.pk})
        report.refresh_from_db()
        self.assertEqual(report.status, 'dismissed')
        self.client.post(reverse('dashboard-action'), {'action': 'suspend_user', 'target_id': self.seller.pk})
        self.seller.refresh_from_db()
        self.assertFalse(self.seller.is_active)
        self.assertEqual(Listing.objects.public().count(), 0)
        self.client.post(reverse('dashboard-action'), {'action': 'suspend_user', 'target_id': self.admin.pk})
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)


class PageRenderTests(TestCase):
    """Every important page renders for the right audience."""

    def test_pages(self):
        admin = make_user('admin', is_staff=True)
        seller, buyer = make_user('seller'), make_user('buyer')
        listing = make_listing(seller)
        order = Request.objects.create(listing=listing, requester=buyer, payment_method='cod', payment_status='pending')
        public = [reverse('home'), reverse('category', args=['textbooks']), reverse('listing-detail', args=[listing.pk]),
                  reverse('seller-profile', args=[seller.pk]), reverse('auth'), reverse('password_reset'), reverse('healthz')]
        for url in public:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.client.force_login(buyer)
        for url in [reverse('wishlist'), reverse('inbox'), reverse('my-purchases'), reverse('my-sales'),
                    reverse('requests-dashboard') + '?tab=received', reverse('profile'), reverse('password-change'),
                    reverse('request-detail', args=[order.pk]), reverse('listing-create'), reverse('my-listings'),
                    reverse('report-listing', args=[listing.pk])]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.client.force_login(seller)
        for url in [reverse('listing-edit', args=[listing.pk]), reverse('listing-delete', args=[listing.pk])]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.client.force_login(admin)
        for name in ('admin-dashboard', 'dashboard-reports', 'dashboard-listings', 'dashboard-users', 'dashboard-requests'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        self.assertEqual(self.client.get('/does-not-exist/').status_code, 404)

    def test_healthz(self):
        response = self.client.get(reverse('healthz'))
        self.assertEqual(response.json(), {'status': 'ok', 'database': 'ok'})


@override_settings(ALLOW_DEMO_SEED=True)
class DemoSeedTests(TestCase):
    def test_seed_is_idempotent_and_clear_only_removes_demo(self):
        real = make_user('real.student')
        real_listing = make_listing(real, 'Real listing')
        call_command('seed_demo_marketplace', '--no-images', '--yes', verbosity=0)
        users, listings = User.objects.filter(is_demo=True).count(), Listing.objects.filter(is_demo=True).count()
        self.assertGreaterEqual(users, 15)
        self.assertGreaterEqual(listings, 80)
        call_command('seed_demo_marketplace', '--no-images', '--yes', verbosity=0)
        self.assertEqual(User.objects.filter(is_demo=True).count(), users)
        self.assertEqual(Listing.objects.filter(is_demo=True).count(), listings)
        self.assertEqual(Listing.objects.filter(is_demo=True).values('title').distinct().count(), listings)
        # No fabricated activity.
        self.assertFalse(Request.objects.exists())
        self.assertFalse(Message.objects.exists())
        call_command('clear_demo_marketplace', '--yes', verbosity=0)
        self.assertFalse(User.objects.filter(is_demo=True).exists())
        self.assertFalse(Listing.objects.filter(is_demo=True).exists())
        self.assertTrue(User.objects.filter(pk=real.pk).exists())
        self.assertTrue(Listing.objects.filter(pk=real_listing.pk).exists())


@override_settings(ALLOW_DEMO_SEED=True)
class DemoPhotoSeedTests(TestCase):
    PHOTO = {'id': 'abc', 'raw': 'https://images.unsplash.com/photo-1?ixid=xyz', 'author': 'Jane Doe',
             'username': 'janedoe', 'download_location': 'https://api.unsplash.com/photos/abc/download?ixid=xyz'}

    def run_seed(self, photos, calls):
        import io
        from unittest import mock

        class FakeResponse(io.BytesIO):
            status = 200
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def fake_urlopen(request, *a, **k):
            calls.append((request.full_url, request.get_header('Authorization')))
            return FakeResponse(b'{}')

        cmd = 'listings.management.commands.seed_demo_marketplace'
        with mock.patch(f'{cmd}.load_demo_photos', return_value=photos),                 mock.patch(f'{cmd}.unsplash_access_key', return_value='test-key'),                 mock.patch(f'{cmd}.urllib.request.urlopen', side_effect=fake_urlopen),                 mock.patch(f'{cmd}.render', return_value=b'not-used'):
            call_command('seed_demo_marketplace', '--yes', '--no-images', verbosity=0)  # create rows
            call_command('seed_demo_marketplace', '--yes', verbosity=0)

    def test_unsplash_photo_is_hotlinked_credited_and_download_tracked(self):
        from listings.demo_data import PRODUCTS
        title = PRODUCTS[0][0]
        calls = []
        self.run_seed({title: self.PHOTO}, calls)
        listing = Listing.objects.get(title=title, is_demo=True)
        self.assertEqual(listing.remote_image_url, self.PHOTO['raw'])
        self.assertFalse(listing.image)  # never re-hosted
        self.assertTrue(listing.uses_remote_image)
        self.assertTrue(listing.card_image_url().startswith('https://images.unsplash.com/photo-1?ixid=xyz&w=480&h=360'))
        self.assertTrue(listing.remote_download_tracked)
        self.assertIn((self.PHOTO['download_location'], 'Client-ID test-key'), calls)
        page = self.client.get(f'/listings/{listing.pk}/')
        self.assertContains(page, 'Jane Doe')
        self.assertContains(page, 'https://unsplash.com/@janedoe?utm_source=refind&amp;utm_medium=referral')
        # Idempotent: a second run neither re-applies nor re-tracks.
        calls.clear()
        self.run_seed({title: self.PHOTO}, calls)
        self.assertNotIn((self.PHOTO['download_location'], 'Client-ID test-key'), calls)

    def test_owner_upload_replaces_stock_photo(self):
        from .helpers import image_upload
        owner = make_user('owner')
        listing = make_listing(owner, remote_image_url=self.PHOTO['raw'], image_provider='unsplash', image_credit='Jane Doe')
        self.client.force_login(owner)
        self.client.post(reverse('listing-edit', args=[listing.pk]), {
            'title': listing.title, 'description': listing.description, 'category': 'textbooks', 'condition': 'good',
            'listing_type': 'sell', 'price': '450', 'image': image_upload()})
        listing.refresh_from_db()
        self.assertTrue(listing.image)
        self.assertEqual(listing.remote_image_url, '')
        self.assertEqual(listing.image_credit, '')

    def test_only_unsplash_cdn_urls_are_loaded(self):
        import json, tempfile
        from pathlib import Path
        from unittest import mock
        from listings.management.commands import seed_demo_marketplace as seed
        data = {'a': self.PHOTO, 'b': dict(self.PHOTO, raw='https://evil.example/x.jpg'), 'c': dict(self.PHOTO, author='')}
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'p.json'
            path.write_text(json.dumps(data))
            with mock.patch.object(seed, 'PHOTOS_FILE', path):
                self.assertEqual(set(seed.load_demo_photos()), {'a'})
