from django.urls import path

from . import views

urlpatterns = [
    # Marketplace
    path('', views.home, name='home'),
    path('category/<slug:category_slug>/', views.home, name='category'),
    path('u/<int:pk>/', views.seller_profile, name='seller-profile'),

    # Authentication
    path('auth/', views.auth, name='auth'),
    path('auth/verify/pending/', views.verify_pending, name='verify-pending'),
    path('auth/verify/<uid>/<token>/', views.verify_email, name='verify-email'),
    path('logout/', views.logout_view, name='logout'),

    # Listings
    path('listings/new/', views.listing_create, name='listing-create'),
    path('listings/mine/', views.my_listings, name='my-listings'),
    path('listings/<int:pk>/', views.listing_detail, name='listing-detail'),
    path('listings/<int:pk>/edit/', views.listing_edit, name='listing-edit'),
    path('listings/<int:pk>/delete/', views.listing_delete, name='listing-delete'),
    path('listings/<int:pk>/status/<str:status>/', views.listing_set_status, name='listing-set-status'),
    path('listings/<int:pk>/wishlist/', views.toggle_wishlist, name='toggle-wishlist'),
    path('listings/<int:pk>/buy/', views.checkout, name='checkout'),
    path('listings/<int:pk>/request/', views.create_request, name='create-request'),
    path('listings/<int:pk>/report/', views.report_listing, name='report-listing'),
    path('listings/<int:pk>/message/', views.start_conversation, name='start-conversation'),

    # Wishlist
    path('wishlist/', views.wishlist, name='wishlist'),

    # Messaging
    path('inbox/', views.inbox, name='inbox'),
    path('inbox/<int:listing_id>/<int:partner_id>/', views.inbox, name='message-thread'),
    path('inbox/<int:listing_id>/<int:partner_id>/messages/', views.thread_messages, name='thread-messages'),
    path('inbox/<int:listing_id>/<int:partner_id>/send/', views.send_message, name='send-message'),
    path('badges/', views.nav_badges_partial, name='nav-badges'),

    # Requests & COD orders
    path('requests/', views.requests_dashboard, name='requests-dashboard'),
    path('orders/purchases/', views.requests_dashboard, {'tab': 'purchases'}, name='my-purchases'),
    path('orders/sales/', views.requests_dashboard, {'tab': 'sales'}, name='my-sales'),
    path('requests/<int:pk>/', views.request_detail, name='request-detail'),
    path('requests/<int:pk>/review/', views.review_request, name='review-request'),
    path('requests/<int:pk>/<str:action>/', views.request_action, name='request-action'),

    # Profile
    path('profile/', views.profile, name='profile'),
    path('profile/password/', views.password_change, name='password-change'),

    # Administrator dashboard (backend-enforced)
    path('dashboard/', views.admin_dashboard, name='admin-dashboard'),
    path('dashboard/reports/', views.dashboard_reports, name='dashboard-reports'),
    path('dashboard/listings/', views.dashboard_listings, name='dashboard-listings'),
    path('dashboard/users/', views.dashboard_users, name='dashboard-users'),
    path('dashboard/requests/', views.dashboard_requests, name='dashboard-requests'),
    path('dashboard/action/', views.dashboard_action, name='dashboard-action'),

    # Platform
    path('healthz/', views.healthz, name='healthz'),
]
