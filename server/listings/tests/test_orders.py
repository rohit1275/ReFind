"""COD order lifecycle, exchange/donation workflows, reviews and multi-student scenarios."""

import threading
import unittest
from decimal import Decimal

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, connection, transaction
from django.test import TestCase, TransactionTestCase
from django.urls import reverse

from listings import services
from listings.models import Listing, Message, Request

from .helpers import make_listing, make_user


class CodOrderWorkflowTests(TestCase):
    """Workflow A + continuation-prompt multi-user COD scenario with five students."""

    def setUp(self):
        self.seller = make_user('student.a')
        self.buyer = make_user('student.b')
        self.rival = make_user('student.c')
        self.rival2 = make_user('student.d')
        self.outsider = make_user('student.e')
        self.listing = make_listing(self.seller, 'Hero Sprint Bicycle', category='bicycles', price=Decimal('3500'))

    def checkout(self, user, **data):
        self.client.force_login(user)
        payload = {'payment_method': 'cod', 'confirm': 'on', 'message': 'Can meet at the library.'}
        payload.update(data)
        return self.client.post(reverse('checkout', args=[self.listing.pk]), payload)

    def act(self, user, order, action, **data):
        self.client.force_login(user)
        return self.client.post(reverse('request-action', args=[order.pk, action]), data)

    def test_complete_multi_student_cod_flow(self):
        # B discovers the listing, wishlists it and messages A.
        self.client.force_login(self.buyer)
        self.assertContains(self.client.get(reverse('home'), {'q': 'bicycle'}), 'Hero Sprint Bicycle')
        self.client.post(reverse('toggle-wishlist', args=[self.listing.pk]))
        self.assertTrue(self.listing.saved_by.filter(pk=self.buyer.pk).exists())
        self.client.post(reverse('send-message', args=[self.listing.pk, self.seller.pk]), {'body': 'Is it still available?'})
        self.assertEqual(Message.objects.filter(recipient=self.seller, is_read=False).count(), 1)

        # B and two rivals place COD orders.
        response = self.checkout(self.buyer)
        order = Request.objects.get(requester=self.buyer)
        self.assertRedirects(response, reverse('request-detail', args=[order.pk]) + '?placed=1')
        self.assertEqual(order.payment_method, 'cod')
        self.assertEqual(order.payment_status, 'pending')  # never auto-paid
        self.assertEqual(order.agreed_price, Decimal('3500'))
        self.assertEqual(order.status_label, 'Pending Confirmation')
        self.checkout(self.rival)
        self.checkout(self.rival2)
        rival_order = Request.objects.get(requester=self.rival)

        # A sees the orders in My Sales and confirms B's order.
        self.client.force_login(self.seller)
        sales = self.client.get(reverse('my-sales'))
        self.assertContains(sales, 'Hero Sprint Bicycle')
        self.assertEqual(sales.context['counts']['sales'], 3)
        self.act(self.seller, order, 'accept')
        order.refresh_from_db(); rival_order.refresh_from_db(); self.listing.refresh_from_db()
        self.assertEqual(order.status, 'accepted')
        self.assertEqual(order.status_label, 'Confirmed')
        self.assertEqual(self.listing.status, 'reserved')
        self.assertEqual(rival_order.status, 'rejected')
        self.assertEqual(Request.objects.filter(listing=self.listing, status='rejected').count(), 2)

        # Reserved listing accepts no new orders.
        self.checkout(self.outsider)
        self.assertFalse(Request.objects.filter(requester=self.outsider).exists())

        # Handover status, completion blocked until cash confirmed.
        self.act(self.seller, order, 'ready', handover_details='Library gate, 5 pm')
        order.refresh_from_db()
        self.assertEqual(order.status, 'ready')
        self.assertEqual(order.handover_details, 'Library gate, 5 pm')
        self.act(self.seller, order, 'complete')
        order.refresh_from_db()
        self.assertEqual(order.status, 'ready')
        self.assertEqual(order.payment_status, 'pending')

        # Buyer cannot mark payment received or complete a COD order.
        self.act(self.buyer, order, 'paid')
        self.act(self.buyer, order, 'complete')
        order.refresh_from_db()
        self.assertEqual(order.payment_status, 'pending')

        self.act(self.seller, order, 'paid')
        order.refresh_from_db()
        self.assertEqual(order.payment_status, 'paid')
        self.assertIsNotNone(order.paid_at)

        # Buyer sees the updated payment status; paid orders cannot be cancelled.
        self.client.force_login(self.buyer)
        detail = self.client.get(reverse('request-detail', args=[order.pk]))
        self.assertContains(detail, 'Payment: Paid')
        self.act(self.buyer, order, 'cancel')
        order.refresh_from_db()
        self.assertEqual(order.status, 'ready')

        self.act(self.seller, order, 'complete')
        order.refresh_from_db(); self.listing.refresh_from_db()
        self.assertEqual(order.status, 'completed')
        self.assertEqual(self.listing.status, 'sold')

        # Eligible review becomes available — once, by the buyer only.
        self.client.force_login(self.buyer)
        self.assertContains(self.client.get(reverse('request-detail', args=[order.pk])), 'Rate')
        self.client.force_login(self.seller)
        self.client.post(reverse('review-request', args=[order.pk]), {'rating': 5, 'review_text': 'self'})
        order.refresh_from_db()
        self.assertIsNone(order.rating)
        self.client.force_login(self.buyer)
        self.client.post(reverse('review-request', args=[order.pk]), {'rating': 4, 'review_text': 'Smooth handover'})
        self.client.post(reverse('review-request', args=[order.pk]), {'rating': 1, 'review_text': 'again'})
        order.refresh_from_db()
        self.assertEqual(order.rating, 4)
        self.assertEqual(self.seller.get_avg_rating(), 4.0)

    def test_order_privacy(self):
        self.checkout(self.buyer)
        order = Request.objects.get()
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(reverse('request-detail', args=[order.pk])).status_code, 404)
        self.assertEqual(self.act(self.outsider, order, 'accept').status_code, 404)
        self.assertEqual(self.client.get(reverse('my-purchases')).context['items'].__len__(), 0)
        order.refresh_from_db()
        self.assertEqual(order.status, 'pending')

    def test_marketplace_rules(self):
        # Own listing.
        self.checkout(self.seller)
        self.assertFalse(Request.objects.exists())
        # COD confirmation required.
        self.checkout(self.buyer, confirm='')
        self.assertFalse(Request.objects.exists())
        # Duplicate pending order.
        self.checkout(self.buyer)
        self.checkout(self.buyer)
        self.assertEqual(Request.objects.filter(requester=self.buyer).count(), 1)
        with self.assertRaises(ValidationError):
            services.create_request(self.listing, self.buyer, payment_method='cod')
        # Seller-only actions.
        order = Request.objects.get()
        with self.assertRaises(PermissionDenied):
            services.accept_request(order, self.rival)
        # Unverified students cannot order.
        unverified = make_user('unverified', verified=False)
        with self.assertRaises(PermissionDenied):
            services.create_request(self.listing, unverified, payment_method='cod')

    def test_buyer_cancels_confirmed_order_restores_listing(self):
        self.checkout(self.buyer)
        order = Request.objects.get()
        self.act(self.seller, order, 'accept')
        self.act(self.buyer, order, 'cancel')
        order.refresh_from_db(); self.listing.refresh_from_db()
        self.assertEqual(order.status, 'cancelled')
        self.assertEqual(order.cancelled_by, self.buyer)
        self.assertEqual(self.listing.status, 'available')

    def test_seller_cannot_cancel_pending_but_can_cancel_no_show(self):
        self.checkout(self.buyer)
        order = Request.objects.get()
        with self.assertRaises(ValidationError):
            services.cancel_request(order, self.seller)
        services.accept_request(order, self.seller)
        services.cancel_request(order, self.seller)
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, 'available')

    def test_database_prevents_two_active_orders(self):
        a = Request.objects.create(listing=self.listing, requester=self.buyer, status='accepted', payment_method='cod', payment_status='pending')
        with self.assertRaises(IntegrityError), transaction.atomic():
            Request.objects.create(listing=self.listing, requester=self.rival, status='accepted', payment_method='cod', payment_status='pending')
        self.assertTrue(a.pk)

    def test_second_accept_fails_after_reservation(self):
        o1 = services.create_request(self.listing, self.buyer, payment_method='cod')
        o2 = services.create_request(self.listing, self.rival, payment_method='cod')
        services.accept_request(o1, self.seller)
        with self.assertRaises(ValidationError):
            services.accept_request(o2, self.seller)

    def test_paid_requires_cod_constraint(self):
        listing = make_listing(self.seller, 'Free chair', listing_type='donate')
        with self.assertRaises(IntegrityError), transaction.atomic():
            Request.objects.create(listing=listing, requester=self.buyer, payment_status='paid')


class ExchangeDonationTests(TestCase):
    def setUp(self):
        self.owner = make_user('owner')
        self.student = make_user('student')

    def test_exchange_workflow(self):
        listing = make_listing(self.owner, 'Physics Lab Manual', listing_type='exchange')
        offer = make_listing(self.student, 'Chemistry Lab Coat', category='academic')
        self.client.force_login(self.student)
        # Offer description required.
        self.client.post(reverse('create-request', args=[listing.pk]), {'message': ''})
        self.assertFalse(Request.objects.exists())
        self.client.post(reverse('create-request', args=[listing.pk]), {'offered_listing': offer.pk, 'message': 'Swap?'})
        req = Request.objects.get()
        self.assertEqual(req.offered_listing, offer)
        self.assertFalse(req.is_order)
        self.assertEqual(req.payment_status, 'na')
        services.accept_request(req, self.owner)
        services.complete_request(req, self.student)
        listing.refresh_from_db()
        self.assertEqual(listing.status, 'exchanged')

    def test_cannot_offer_someone_elses_listing(self):
        listing = make_listing(self.owner, 'Lab Manual', listing_type='exchange')
        foreign = make_listing(make_user('third'), 'Not mine')
        with self.assertRaises(ValidationError):
            services.create_request(listing, self.student, offered_listing=foreign, message='x')

    def test_donation_workflow_with_optional_message(self):
        listing = make_listing(self.owner, 'Study Chair', listing_type='donate', category='furniture')
        self.client.force_login(self.student)
        self.client.post(reverse('create-request', args=[listing.pk]), {'message': ''})
        req = Request.objects.get()
        self.client.force_login(self.owner)
        self.client.post(reverse('request-action', args=[req.pk, 'accept']))
        self.client.post(reverse('request-action', args=[req.pk, 'complete']))
        listing.refresh_from_db(); req.refresh_from_db()
        self.assertEqual(req.status, 'completed')
        self.assertEqual(listing.status, 'donated')

    def test_sale_listing_request_redirects_to_checkout(self):
        listing = make_listing(self.owner)
        self.client.force_login(self.student)
        response = self.client.post(reverse('create-request', args=[listing.pk]), {'message': 'hi'})
        self.assertRedirects(response, reverse('checkout', args=[listing.pk]))
        self.assertFalse(Request.objects.exists())

    def test_dashboard_tabs_separate_cod_from_exchange(self):
        sale = make_listing(self.owner)
        gift = make_listing(self.owner, 'Old Kettle', listing_type='donate')
        services.create_request(sale, self.student, payment_method='cod')
        services.create_request(gift, self.student)
        self.client.force_login(self.student)
        self.assertEqual(len(self.client.get(reverse('my-purchases')).context['items']), 1)
        self.assertEqual(len(self.client.get(reverse('requests-dashboard') + '?tab=sent').context['items']), 1)


@unittest.skipUnless(connection.vendor == 'postgresql', 'Row locking needs PostgreSQL (set REFIND_TEST_POSTGRES=1).')
class ConcurrentAcceptanceTests(TransactionTestCase):
    """Two threads accept competing orders at the same time: exactly one may win."""

    def test_simultaneous_accepts(self):
        seller = make_user('seller')
        listing = make_listing(seller)
        orders = [services.create_request(listing, make_user(f'buyer{i}'), payment_method='cod') for i in range(2)]
        results, barrier = [], threading.Barrier(2)

        def accept(order):
            from django.db import connection as conn
            try:
                barrier.wait()
                services.accept_request(order, seller)
                results.append('ok')
            except (ValidationError, IntegrityError):
                results.append('blocked')
            finally:
                conn.close()

        threads = [threading.Thread(target=accept, args=(o,)) for o in orders]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(sorted(results), ['blocked', 'ok'])
        self.assertEqual(Request.objects.filter(listing=listing, status='accepted').count(), 1)
        listing.refresh_from_db()
        self.assertEqual(listing.status, Listing.Status.RESERVED)

    def test_simultaneous_duplicate_orders(self):
        seller, buyer = make_user('seller2'), make_user('buyer2')
        listing = make_listing(seller)
        results, barrier = [], threading.Barrier(2)

        def order():
            from django.db import connection as conn
            try:
                barrier.wait()
                services.create_request(listing, buyer, payment_method='cod')
                results.append('ok')
            except ValidationError:
                results.append('blocked')
            finally:
                conn.close()

        threads = [threading.Thread(target=order) for _ in range(2)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(Request.objects.filter(listing=listing, requester=buyer).count(), 1)
