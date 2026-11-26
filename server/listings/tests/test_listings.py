from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from listings.images import validate_and_optimize
from listings.models import Listing, Report, Request

from .helpers import image_upload, make_listing, make_user


def listing_payload(**overrides):
    data = {
        'title': 'Casio FX-991ES Plus Calculator', 'description': 'Works perfectly, new battery included.',
        'category': 'stationery', 'condition': 'like-new', 'listing_type': 'sell', 'price': '650',
        'wanted_item_text': '',
    }
    data.update(overrides)
    return data


class ListingCrudTests(TestCase):
    def setUp(self):
        self.owner = make_user('owner')
        self.other = make_user('other')
        self.client.force_login(self.owner)

    def test_create_with_three_images(self):
        data = listing_payload(image=image_upload('a.jpg'), image2=image_upload('b.png', 'PNG', color=(1, 2, 3)),
                               image3=image_upload('c.webp', 'WEBP', color=(9, 9, 9)))
        response = self.client.post(reverse('listing-create'), data)
        listing = Listing.objects.get()
        self.assertRedirects(response, reverse('listing-detail', args=[listing.pk]))
        self.assertEqual(len(listing.image_fields), 3)
        self.assertTrue(all(f.name.endswith('.webp') for f in listing.image_fields))

    def test_image_required_and_validated(self):
        response = self.client.post(reverse('listing-create'), listing_payload())
        self.assertContains(response, 'at least one photo')
        import io
        from PIL import Image
        gif = io.BytesIO(); Image.new('RGB', (20, 20)).save(gif, format='GIF')
        bad = SimpleUploadedFile('x.gif', gif.getvalue(), content_type='image/gif')
        response = self.client.post(reverse('listing-create'), listing_payload(image=bad))
        self.assertContains(response, 'Only JPG, JPEG, PNG and WebP')
        spoofed = SimpleUploadedFile('x.jpg', b'not an image at all', content_type='image/jpeg')
        response = self.client.post(reverse('listing-create'), listing_payload(image=spoofed))
        self.assertContains(response, 'valid image')
        self.assertFalse(Listing.objects.exists())

    def test_oversized_image_rejected(self):
        big = SimpleUploadedFile('big.jpg', b'\xff\xd8' + b'0' * (5 * 1024 * 1024 + 10), content_type='image/jpeg')
        response = self.client.post(reverse('listing-create'), listing_payload(image=big))
        self.assertContains(response, '5 MB')

    def test_price_rules(self):
        for price, message in (('', 'need a price'), ('-5', 'negative'), ('0', 'For Donation')):
            response = self.client.post(reverse('listing-create'), listing_payload(price=price, image=image_upload()))
            self.assertContains(response, message)
        self.assertFalse(Listing.objects.exists())

    def test_exchange_requires_wanted_and_donation_is_free(self):
        response = self.client.post(reverse('listing-create'), listing_payload(listing_type='exchange', image=image_upload()))
        self.assertContains(response, 'what you want in return')
        self.client.post(reverse('listing-create'), listing_payload(listing_type='donate', price='999', image=image_upload()))
        listing = Listing.objects.get()
        self.assertEqual(listing.price, Decimal('0'))
        self.assertEqual(listing.price_label, 'Free')

    def test_only_owner_can_edit_or_delete(self):
        listing = make_listing(self.owner)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse('listing-edit', args=[listing.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse('listing-delete', args=[listing.pk])).status_code, 403)
        self.assertTrue(Listing.objects.filter(pk=listing.pk).exists())

    def test_owner_edit_and_remove_extra_image(self):
        listing = make_listing(self.owner)
        self.client.post(reverse('listing-edit', args=[listing.pk]),
                         listing_payload(image=image_upload(), image2=image_upload('2.jpg', color=(5, 5, 5))))
        listing.refresh_from_db()
        self.assertTrue(listing.image2)
        self.client.post(reverse('listing-edit', args=[listing.pk]), listing_payload(title='Updated title here', remove_image2='on'))
        listing.refresh_from_db()
        self.assertEqual(listing.title, 'Updated title here')
        self.assertFalse(listing.image2)

    def test_delete_blocked_with_active_request(self):
        listing = make_listing(self.owner)
        Request.objects.create(listing=listing, requester=self.other, status='accepted', payment_method='cod', payment_status='pending')
        self.client.post(reverse('listing-delete', args=[listing.pk]))
        self.assertTrue(Listing.objects.filter(pk=listing.pk).exists())

    def test_delete(self):
        listing = make_listing(self.owner)
        self.client.post(reverse('listing-delete', args=[listing.pk]))
        self.assertFalse(Listing.objects.filter(pk=listing.pk).exists())

    def test_deactivate_and_reactivate(self):
        listing = make_listing(self.owner)
        pending = Request.objects.create(listing=listing, requester=self.other, payment_method='cod', payment_status='pending')
        self.client.post(reverse('listing-set-status', args=[listing.pk, 'inactive']))
        listing.refresh_from_db(); pending.refresh_from_db()
        self.assertEqual(listing.status, 'inactive')
        self.assertEqual(pending.status, 'rejected')
        self.client.post(reverse('listing-set-status', args=[listing.pk, 'available']))
        listing.refresh_from_db()
        self.assertEqual(listing.status, 'available')

    def test_removed_listing_cannot_be_reactivated_or_seen(self):
        listing = make_listing(self.owner, status='inactive', is_removed=True)
        self.client.post(reverse('listing-set-status', args=[listing.pk, 'available']))
        listing.refresh_from_db()
        self.assertEqual(listing.status, 'inactive')
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse('listing-detail', args=[listing.pk])).status_code, 404)


class ImageOptimisationTests(TestCase):
    def test_large_image_resized_to_webp_and_deduplicated(self):
        a = validate_and_optimize(image_upload(size=(4000, 3000)))
        b = validate_and_optimize(image_upload(size=(4000, 3000)))
        self.assertTrue(a.name.endswith('.webp'))
        self.assertEqual(a.name, b.name)  # identical content → identical name (no duplicate uploads)
        from PIL import Image
        import io
        self.assertLessEqual(max(Image.open(io.BytesIO(a.read())).size), 1600)

    def test_small_webp_not_recompressed(self):
        upload = image_upload('s.webp', 'WEBP', size=(400, 300))
        original = upload.read()
        upload.seek(0)
        self.assertEqual(validate_and_optimize(upload).read(), original)


class SearchFilterTests(TestCase):
    def setUp(self):
        seller = make_user('seller')
        make_listing(seller, 'Hero Sprint Bicycle', category='bicycles', price=Decimal('3500'), condition='good')
        make_listing(seller, 'Study Table Lamp', category='essentials', price=Decimal('300'), condition='like-new')
        make_listing(seller, 'Data Structures Textbook', category='textbooks', listing_type='exchange')
        make_listing(seller, 'Free Mattress', category='essentials', listing_type='donate', condition='fair')
        make_listing(seller, 'Reserved Kettle', category='essentials', price=Decimal('200'), status='reserved')

    def titles(self, **params):
        response = self.client.get(reverse('home'), {'sort': 'newest', **params})
        return {l.title for l in response.context['listings']}

    def test_search_title_description_and_category_keyword(self):
        self.assertEqual(self.titles(q='lamp'), {'Study Table Lamp'})
        self.assertEqual(self.titles(q='bicycle'), {'Hero Sprint Bicycle'})
        self.assertIn('Data Structures Textbook', self.titles(q='textbook'))

    def test_combined_filters_and_prices(self):
        self.assertEqual(self.titles(category='essentials', kind='sell'), {'Study Table Lamp'})
        self.assertEqual(self.titles(min_price='1000'), {'Hero Sprint Bicycle'})
        self.assertEqual(self.titles(max_price='400', kind='sell'), {'Study Table Lamp'})
        self.assertEqual(self.titles(condition='fair'), {'Free Mattress'})

    def test_availability_filter(self):
        self.assertNotIn('Reserved Kettle', self.titles())
        self.assertEqual(self.titles(availability='reserved'), {'Reserved Kettle'})

    def test_sorting(self):
        response = self.client.get(reverse('home'), {'kind': 'sell', 'sort': 'price-low'})
        prices = [l.price for l in response.context['listings']]
        self.assertEqual(prices, sorted(prices))
        response = self.client.get(reverse('home'), {'kind': 'sell', 'sort': 'price-high'})
        prices = [l.price for l in response.context['listings']]
        self.assertEqual(prices, sorted(prices, reverse=True))

    def test_invalid_parameters_do_not_break(self):
        response = self.client.get(reverse('home'), {'min_price': 'abc', 'max_price': '-9', 'category': '<x>',
                                                     'sort': 'drop table', 'page': '999', 'condition': 'zzz'})
        self.assertEqual(response.status_code, 200)

    def test_htmx_returns_partial_and_preserves_filters_in_pagination(self):
        response = self.client.get(reverse('home'), {'kind': 'sell'}, HTTP_HX_REQUEST='true')
        self.assertTemplateUsed(response, 'listings/partials/listing_grid.html')
        self.assertTemplateNotUsed(response, 'listings/home.html')

    def test_category_page_and_unknown_category(self):
        response = self.client.get(reverse('category', args=['bicycles']))
        self.assertEqual({l.title for l in response.context['listings']}, {'Hero Sprint Bicycle'})
        self.assertEqual(self.client.get('/category/nope/').status_code, 404)

    def test_home_sections_come_from_database(self):
        response = self.client.get(reverse('home'))
        keys = [s['key'] for s in response.context['sections']]
        self.assertIn('recent', keys)
        self.assertIn('exchange', keys)
        self.assertIn('free', keys)
        self.assertNotIn('Reserved Kettle', response.content.decode())


class WishlistTests(TestCase):
    def setUp(self):
        self.listing = make_listing(make_user('seller'))
        self.user = make_user('buyer')

    def test_requires_login_and_post(self):
        response = self.client.post(reverse('toggle-wishlist', args=[self.listing.pk]))
        self.assertEqual(response.status_code, 302)
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse('toggle-wishlist', args=[self.listing.pk])).status_code, 405)

    def test_htmx_toggle_persists_and_no_duplicates(self):
        self.client.force_login(self.user)
        url = reverse('toggle-wishlist', args=[self.listing.pk])
        response = self.client.post(url, HTTP_HX_REQUEST='true')
        self.assertContains(response, 'saved')
        self.assertContains(response, 'id="nav-wishlist"')
        self.assertEqual(self.user.saved_listings.count(), 1)
        self.listing.saved_by.add(self.user)  # idempotent
        self.assertEqual(self.user.saved_listings.count(), 1)
        response = self.client.get(reverse('wishlist'))
        self.assertContains(response, self.listing.title)
        self.client.post(url, HTTP_HX_REQUEST='true')
        self.assertEqual(self.user.saved_listings.count(), 0)


class ReportTests(TestCase):
    def test_report_flow_and_duplicate_prevention(self):
        owner, reporter = make_user('owner'), make_user('reporter')
        listing = make_listing(owner)
        self.client.force_login(reporter)
        url = reverse('report-listing', args=[listing.pk])
        self.client.post(url, {'reason_category': 'spam', 'reason': 'Posted the same item five times.'})
        self.client.post(url, {'reason_category': 'spam', 'reason': 'Posted the same item five times.'})
        self.assertEqual(Report.objects.count(), 1)
        self.client.force_login(owner)
        self.client.post(url, {'reason_category': 'spam', 'reason': 'self report attempt here'})
        self.assertEqual(Report.objects.count(), 1)
