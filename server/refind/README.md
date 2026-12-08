# ReFind – Campus-Based Pre-Owned Goods Marketplace

> **Find it again. Give it a new beginning.**

ReFind is a campus-based pre-owned goods marketplace designed to connect students within a university community. It provides a centralized platform where students can buy, sell, exchange, and donate used products such as books, electronics, furniture, bicycles, sports equipment, and hostel essentials.

The platform aims to make products more affordable, simplify student-to-student transactions, and encourage sustainable consumption by promoting the reuse of useful resources.

## Overview

Traditional marketplaces are often designed for commercial transactions and general audiences. ReFind focuses specifically on university communities, helping students discover products available within their campus.

Instead of relying on scattered WhatsApp groups, social media pages, and personal contacts, students can use ReFind to create listings, discover products, communicate with sellers, and manage requests.

### Key Highlights

- Campus-based student marketplace.
- Student registration and campus email verification.
- Buy, sell, exchange, and donate functionality.
- Product listings with images and descriptions.
- Category-based browsing, search, filtering, and sorting.
- Wishlist management.
- Listing-based messaging between buyers and sellers.
- Buy, exchange, and donation requests.
- Seller ratings and reviews.
- Administrative moderation and reporting.
- Responsive web interface.

## Problem Statement

Students frequently purchase products during their academic journey that they no longer need after completing semesters, changing accommodation, or graduating.

At the same time, other students may need those same products but cannot afford to purchase them new.

Existing informal methods have several limitations:

- Product listings are scattered across different groups.
- Finding specific products within a campus is difficult.
- Buyers have limited information about sellers.
- Communication between buyers and sellers is inefficient.
- There is no structured exchange or donation mechanism.
- Useful products often remain unused or are discarded.

ReFind addresses these challenges through a centralized digital marketplace dedicated to the university community.

## Objectives

1. Develop a centralized marketplace for pre-owned goods.
2. Enable students to create and manage product listings.
3. Improve product discovery through search and filters.
4. Facilitate communication between buyers and sellers.
5. Support selling, exchanging, and donating products.
6. Build trust through verified student accounts and reviews.
7. Allow users to save products through wishlists.
8. Encourage sustainable consumption and resource reuse.
9. Provide administrative controls for platform moderation.

## Features

### 1. User Authentication and Management
- Student registration and login.
- Campus email verification.
- Secure password handling.
- Password reset functionality.
- User profile management.
- Role-based access for students and administrators.

### 2. Product Management
- Create, edit, and delete product listings.
- Upload up to three product images.
- Add product title and description.
- Select product category and condition.
- Set prices for products listed for sale.
- Manage listing availability and status.

### 3. Product Discovery
- Browse available products.
- Search using keywords.
- Filter by category.
- Filter by product condition.
- Filter by price range.
- Filter by listing type.
- Sort by price and newest listings.

### 4. Buying, Selling, Exchange and Donation
ReFind supports three listing types:

- **Sell:** Students list products at an expected price.
- **Exchange:** Students offer products in return for other items.
- **Donate:** Students offer usable products free of cost.

Buyers can submit requests, and listing owners can accept or reject them.

### 5. Wishlist
- Save interesting product listings.
- Remove saved products.
- View all saved products in one place.

### 6. Messaging System
- Listing-based conversations.
- Direct communication between buyers and sellers.
- Inbox management.
- Unread message indicators.
- Previous conversation history.

### 7. Requests and Transactions
- Submit buy requests.
- Submit exchange proposals.
- Submit donation requests.
- Accept or reject incoming requests.
- Cancel pending requests.
- Mark accepted requests as completed.
- Automatically reject other pending requests after one request is accepted.

### 8. Ratings and Reviews
- Rate sellers after completed requests.
- Submit written reviews.
- Display seller ratings.

### 9. Administration
- Manage registered users.
- Moderate product listings.
- Review reported listings.
- Suspend or deactivate accounts.
- View platform statistics.

## Technology Stack

| Layer | Technology |
|---|---|
| Backend | Python, Django 5 |
| Architecture | Django MVT |
| Frontend | Django Templates |
| Styling | Tailwind CSS |
| Interactivity | HTMX |
| Database | PostgreSQL |
| ORM | Django ORM |
| Media Storage | Cloudinary / Local Media |
| Email | SMTP |
| Version Control | Git and GitHub |
| Development IDE | Visual Studio Code |
| Deployment | Render / Railway (planned options) |

## System Architecture

ReFind follows a three-tier layered architecture based on Django's Model–View–Template (MVT) pattern.

### Presentation Tier
- Web browser interface.
- Django Templates.
- Tailwind CSS.
- HTMX for partial page updates and interactive features.

### Application Tier
- Django middleware.
- URL dispatcher.
- Views and forms.
- Service layer for business logic.
- Django ORM.
- Modular Django applications.

### Data Tier
- PostgreSQL relational database.
- Cloudinary or local media storage.
- SMTP server for verification and password-reset emails.

## Database Design

The database design uses five main Django models, producing six database tables, including the automatically generated wishlist many-to-many join table.

### Main Models

| Model | Purpose |
|---|---|
| User | User accounts, profiles, roles and verification |
| Listing | Product information, images, price and availability |
| Request | Buy, exchange and donation requests |
| Message | Listing-based communication |
| Report | Reporting suspicious or inappropriate listings |

### Database Relationships

- One user can create multiple listings.
- Users can save multiple listings through wishlists.
- One listing can receive multiple requests.
- Users can send and receive messages.
- Listings can have multiple associated messages.
- Users can report listings.
- Exchange requests can reference another listing offered in return.

## Important Technical Implementation

### Transaction Concurrency Control

One important engineering challenge is preventing multiple students from successfully reserving the same product.

ReFind's proposed transaction-handling approach uses:

- `transaction.atomic()`
- `select_for_update()`
- Listing availability validation.
- Automatic rejection of other pending requests.

When a seller accepts a request, the listing is locked, its availability is checked, the selected request is accepted, and other pending requests are rejected before the transaction commits.

This helps maintain data consistency and prevents conflicting reservations.

### Database Integrity and Search Optimization

The database design includes:

- Conditional unique constraints to prevent duplicate pending requests.
- Check constraints for listing prices and ratings.
- Model-level validation.
- Composite database indexes.
- PostgreSQL GIN full-text search indexes.
- Aggregation queries for calculating seller ratings.

## Security

The project incorporates the following security considerations:

- Django password hashing.
- Session-based authentication.
- Role-based authorization.
- CSRF protection.
- Protection against SQL injection through Django ORM.
- XSS protection.
- Ownership checks for listing modifications.
- Restricted administrator functionality.
- Environment variables for sensitive credentials.

## Project Scope and Limitations

The initial project scope focuses on a single university community.

Important limitations include:

- Transactions and payments are completed offline between students.
- Product authenticity and condition are not independently guaranteed by the platform.
- Product availability depends on student-generated listings.
- Campus verification depends on the configured university email domain.

## Future Enhancements

The following features are considered for future development:

1. Real-time messaging using Django Channels and WebSockets.
2. Multi-university support.
3. Email and push notifications.
4. REST API integration using Django REST Framework.
5. Dedicated mobile application.
6. AI-based product price suggestions.
7. Image similarity matching.
8. Advanced product recommendations.
9. Automatic barter matching.
10. Optional online payment gateway integration.
11. Campus-wide product reuse analytics.
12. Two-way buyer and seller reviews.

## Project Screenshots

Add application screenshots in the `screenshots/` directory and display them here.

Suggested screenshots:

- Home page and product listings.
- Student registration and login.
- Email verification.
- Product detail page.
- Create and edit listing.
- Wishlist.
- Inbox and messaging.
- My requests and received requests.
- Admin dashboard.

## Getting Started

### Prerequisites

Make sure you have installed:

- Python 3.10 or compatible version.
- PostgreSQL.
- Git.
- pip.
- A code editor such as Visual Studio Code.

### Installation

**1. Clone the repository**

```bash
git clone https://github.com/YOUR_USERNAME/ReFind.git
cd ReFind
```

**2. Create a virtual environment**

```bash
python -m venv venv
```

**3. Activate the virtual environment**

Windows:

```bash
venv\Scripts\activate
```

macOS/Linux:

```bash
source venv/bin/activate
```

**4. Install dependencies**

```bash
pip install -r requirements.txt
```

**5. Configure environment variables**

Create a `.env` file and configure the database, Django secret key, allowed hosts, email settings, and media storage credentials according to the project's settings.

Do not upload your actual credentials or `.env` file to GitHub.

**6. Apply database migrations**

```bash
python manage.py makemigrations
python manage.py migrate
```

**7. Create an administrator account**

```bash
python manage.py createsuperuser
```

**8. Start the development server**

```bash
python manage.py runserver
```

Open the following address in your browser:

```text
http://127.0.0.1:8000/
```

*Note: These are standard Django setup steps. Update the configuration instructions and commands if your actual repository uses a different setup.*

## Project Information

**Project Name:** ReFind

**Project Type:** Web-Based E-Commerce Marketplace

**Project Domain:** Web Development, E-Commerce and Sustainable Technology

**Framework:** Django

**Database:** PostgreSQL

**Project Course:** INT-253

**Team Size:** 3 Members

**Institution:** Lovely Professional University

## Author and Contribution

This project was developed as a collaborative academic project by a team of three members.

Contributions include:
- Requirement analysis and planning.
- Frontend development.
- Backend development.
- Database design.
- Authentication and authorization.
- Product and transaction management.
- Testing and documentation.

## Conclusion

ReFind provides a structured solution to a common problem within university communities by connecting students who have unused products with students who need them.

By combining a campus-focused marketplace with selling, exchanging, donating, messaging, and administrative functionality, the platform encourages affordability, convenience, and sustainable resource reuse.

The project also demonstrates practical applications of full-stack web development, database management, secure authentication, transaction handling, and collaborative software engineering.

---

**ReFind – Find it again. Give it a new beginning.**
