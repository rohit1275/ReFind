from decimal import Decimal

from django import forms
from django.conf import settings
from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError

from .images import validate_and_optimize
from .models import Listing, Message, Report, Request, User

MAX_DOCUMENT_SIZE = 10 * 1024 * 1024
DOCUMENT_EXTENSIONS = {'pdf', 'doc', 'docx'}
MAX_PRICE = Decimal('1000000')
IMAGE_ACCEPT = 'image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp'


def campus_domain_allowed(email):
    domains = getattr(settings, 'ALLOWED_CAMPUS_EMAIL_DOMAINS', [])
    if not domains:
        return True
    domain = email.rsplit('@', 1)[-1].lower()
    return any(domain == d or domain.endswith('.' + d) for d in domains)


def validate_document_upload(upload):
    if upload is None:
        return
    if upload.size > MAX_DOCUMENT_SIZE:
        raise ValidationError('Documents must be smaller than 10 MB.')
    extension = upload.name.rsplit('.', 1)[-1].lower() if '.' in upload.name else ''
    if extension not in DOCUMENT_EXTENSIONS:
        raise ValidationError('Please upload a PDF, DOC, or DOCX document.')
    upload.seek(0)
    head = upload.read(8)
    upload.seek(0)
    signatures = {'pdf': (b'%PDF',), 'docx': (b'PK\x03\x04',), 'doc': (b'\xd0\xcf\x11\xe0',)}
    if not head.startswith(signatures[extension]):
        raise ValidationError('That document appears to be corrupted or is not the file type it claims to be.')


class StyledFormMixin:
    def _style(self):
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, (forms.RadioSelect, forms.CheckboxInput, forms.FileInput)):
                continue
            css = widget.attrs.get('class', '')
            widget.attrs['class'] = f'{css} rf-input'.strip()


# ── Authentication ──────────────────────────────────────────────────────────
class RegistrationForm(StyledFormMixin, forms.Form):
    name = forms.CharField(max_length=120, label='Full name')
    email = forms.EmailField(label='Email')
    password = forms.CharField(widget=forms.PasswordInput, min_length=8)
    confirm_password = forms.CharField(widget=forms.PasswordInput, label='Confirm password')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style()

    def clean_name(self):
        name = ' '.join(self.cleaned_data['name'].split())
        if len(name) < 2:
            raise ValidationError('Please enter your name.')
        return name

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if not campus_domain_allowed(email):
            domains = ', '.join('@' + d for d in settings.ALLOWED_CAMPUS_EMAIL_DOMAINS)
            raise ValidationError(f'Please use an email address from {domains}.')
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError('An account with that email already exists. Try signing in.')
        return email

    def clean(self):
        cleaned = super().clean()
        password, confirm = cleaned.get('password'), cleaned.get('confirm_password')
        if password and confirm and password != confirm:
            self.add_error('confirm_password', 'Passwords do not match.')
        if password and cleaned.get('email'):
            probe = User(username=cleaned['email'], email=cleaned['email'], full_name=cleaned.get('name', ''))
            try:
                password_validation.validate_password(password, probe)
            except ValidationError as exc:
                self.add_error('password', exc)
        return cleaned


class LoginForm(StyledFormMixin, forms.Form):
    email = forms.EmailField()
    password = forms.CharField(widget=forms.PasswordInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style()


# ── Listings ────────────────────────────────────────────────────────────────
class ListingForm(StyledFormMixin, forms.ModelForm):
    remove_image2 = forms.BooleanField(required=False, label='Remove second photo')
    remove_image3 = forms.BooleanField(required=False, label='Remove third photo')

    class Meta:
        model = Listing
        fields = (
            'title', 'description', 'category', 'condition', 'listing_type',
            'price', 'wanted_item_text', 'image', 'image2', 'image3', 'document',
        )
        widgets = {
            'title': forms.TextInput(attrs={'placeholder': 'e.g. Engineering Mathematics – B.S. Grewal (44th ed.)', 'maxlength': 160}),
            'description': forms.Textarea(attrs={'rows': 5, 'placeholder': 'Condition details, edition/model, what is included, reason for selling…'}),
            'price': forms.NumberInput(attrs={'min': '0', 'step': '1', 'placeholder': '₹ 0', 'inputmode': 'numeric'}),
            'wanted_item_text': forms.TextInput(attrs={'placeholder': 'e.g. A DSA textbook or a study lamp'}),
            'image': forms.FileInput(attrs={'accept': IMAGE_ACCEPT}),
            'image2': forms.FileInput(attrs={'accept': IMAGE_ACCEPT}),
            'image3': forms.FileInput(attrs={'accept': IMAGE_ACCEPT}),
            'document': forms.FileInput(attrs={'accept': '.pdf,.doc,.docx'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        has_existing_image = bool(self.instance and self.instance.pk and self.instance.image)
        self.fields['image'].required = not has_existing_image
        for name in ('image2', 'image3', 'document', 'price', 'wanted_item_text'):
            self.fields[name].required = False
        self.fields['image'].label = 'Main photo'
        self.fields['image2'].label = 'Second photo'
        self.fields['image3'].label = 'Third photo'
        self.fields['document'].label = 'Document (optional)'
        self._style()

    def clean_title(self):
        title = ' '.join(self.cleaned_data['title'].split())
        if len(title) < 4:
            raise ValidationError('Please give your listing a descriptive title.')
        return title

    def clean_description(self):
        description = self.cleaned_data['description'].strip()
        if len(description) < 15:
            raise ValidationError('Add a few more details (at least 15 characters).')
        return description

    def _clean_image(self, name):
        upload = self.cleaned_data.get(name)
        if upload and hasattr(upload, 'content_type'):  # a new upload, not the existing file
            return validate_and_optimize(upload, prefix='listing')
        return upload

    def clean_image(self):
        return self._clean_image('image')

    def clean_image2(self):
        return self._clean_image('image2')

    def clean_image3(self):
        return self._clean_image('image3')

    def clean_document(self):
        document = self.cleaned_data.get('document')
        if document and hasattr(document, 'content_type'):
            validate_document_upload(document)
        return document

    def clean(self):
        cleaned = super().clean()
        listing_type = cleaned.get('listing_type')
        price = cleaned.get('price')
        wanted = (cleaned.get('wanted_item_text') or '').strip()

        if listing_type == Listing.ListingType.SELL:
            if price is None:
                self.add_error('price', 'Sale listings need a price.')
            elif price < 0:
                self.add_error('price', 'Price cannot be negative.')
            elif price == 0:
                self.add_error('price', 'Giving it away for free? Choose “For Donation” instead.')
            elif price > MAX_PRICE:
                self.add_error('price', 'Please enter a realistic price (up to ₹10,00,000).')
        if listing_type == Listing.ListingType.EXCHANGE and not wanted:
            self.add_error('wanted_item_text', 'Tell people what you want in return.')

        cleaned['wanted_item_text'] = wanted if listing_type == Listing.ListingType.EXCHANGE else ''
        if listing_type == Listing.ListingType.DONATE:
            cleaned['price'] = Decimal('0')
        elif listing_type == Listing.ListingType.EXCHANGE:
            cleaned['price'] = None

        if not cleaned.get('image') and not (self.instance.pk and self.instance.image):
            self.add_error('image', 'Please upload at least one photo of your item.')
        return cleaned

    def save(self, commit=True):
        listing = super().save(commit=False)
        listing.wanted_item_text = self.cleaned_data.get('wanted_item_text', '')
        listing.price = self.cleaned_data.get('price')
        if self.cleaned_data.get('remove_image2') and not self.files.get('image2'):
            listing.image2 = None
        if self.cleaned_data.get('remove_image3') and not self.files.get('image3'):
            listing.image3 = None
        if self.files.get('image'):
            listing.remote_image_url = listing.image_provider = listing.image_credit = listing.image_source_url = ''
        if commit:
            listing.save()
            self.save_m2m()
        return listing


# ── Requests & orders ───────────────────────────────────────────────────────
class CheckoutForm(StyledFormMixin, forms.Form):
    """Cash-on-delivery checkout for a sale listing."""

    payment_method = forms.ChoiceField(
        choices=[(Request.PaymentMethod.COD, 'Cash on Delivery')],
        widget=forms.RadioSelect, initial=Request.PaymentMethod.COD,
    )
    message = forms.CharField(
        required=False, max_length=1000,
        widget=forms.Textarea(attrs={'rows': 3, 'placeholder': 'Suggest a meeting spot or time on campus (optional)…'}),
    )
    confirm = forms.BooleanField(
        label='I will pay the seller in cash at the agreed in-person handover.',
        error_messages={'required': 'Please confirm you will pay in cash at the handover.'},
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style()


class ExchangeRequestForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Request
        fields = ('offered_listing', 'message')
        widgets = {
            'message': forms.Textarea(attrs={'rows': 3, 'maxlength': 1000, 'placeholder': 'Describe what you are offering in exchange…'}),
        }
        labels = {'message': 'Your offer'}

    def __init__(self, *args, requester=None, **kwargs):
        super().__init__(*args, **kwargs)
        field = self.fields['offered_listing']
        field.required = False
        field.label = 'Offer one of your listings (optional)'
        field.empty_label = 'None — I will describe my offer'
        field.queryset = (
            Listing.objects.filter(owner=requester, status=Listing.Status.AVAILABLE, is_removed=False)
            if requester is not None and requester.is_authenticated else Listing.objects.none()
        )
        self._style()


class RequestForm(StyledFormMixin, forms.ModelForm):
    """Donation request with an optional message."""

    class Meta:
        model = Request
        fields = ('message',)
        widgets = {
            'message': forms.Textarea(attrs={'rows': 3, 'maxlength': 1000, 'placeholder': 'Add a note for the donor (optional)…'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style()


class HandoverForm(StyledFormMixin, forms.Form):
    handover_details = forms.CharField(
        required=False, max_length=255,
        widget=forms.TextInput(attrs={'placeholder': 'e.g. Library entrance, Fri 5 pm'}),
        label='Meeting place & time',
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style()


class ReviewForm(StyledFormMixin, forms.Form):
    rating = forms.TypedChoiceField(choices=[(i, i) for i in range(1, 6)], coerce=int)
    review_text = forms.CharField(required=False, max_length=1000, widget=forms.Textarea(attrs={'rows': 3}))


# ── Profile ─────────────────────────────────────────────────────────────────
class ProfileForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'phone', 'hostel', 'bio', 'avatar')
        widgets = {
            'bio': forms.Textarea(attrs={'rows': 3, 'maxlength': 500, 'placeholder': 'Tell other students a little about yourself…'}),
            'phone': forms.TextInput(attrs={'placeholder': '+91 98765 43210'}),
            'hostel': forms.TextInput(attrs={'placeholder': 'e.g. Block A, Room 204'}),
            'avatar': forms.FileInput(attrs={'accept': IMAGE_ACCEPT}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['first_name'].required = True
        self._style()

    def clean_phone(self):
        phone = self.cleaned_data.get('phone', '').strip()
        digits = ''.join(c for c in phone if c.isdigit())
        if phone and not 8 <= len(digits) <= 15:
            raise ValidationError('Enter a valid phone number.')
        return phone

    def clean_avatar(self):
        avatar = self.cleaned_data.get('avatar')
        if avatar and hasattr(avatar, 'content_type'):
            return validate_and_optimize(avatar, prefix='avatar')
        return avatar

    def save(self, commit=True):
        user = super().save(commit=False)
        full = f'{user.first_name} {user.last_name}'.strip()
        if full:
            user.full_name = full
        parts = (user.full_name or user.username).split()
        user.avatar_initials = ''.join(p[0] for p in parts[:2]).upper() if parts else 'U'
        if commit:
            user.save()
        return user


# ── Messaging & reports ─────────────────────────────────────────────────────
class MessageForm(forms.ModelForm):
    class Meta:
        model = Message
        fields = ('body',)
        widgets = {
            'body': forms.Textarea(attrs={'rows': 2, 'maxlength': 2000, 'placeholder': 'Write a message…', 'class': 'message-input'}),
        }

    def clean_body(self):
        body = self.cleaned_data['body'].strip()
        if not body:
            raise ValidationError('Message cannot be empty.')
        return body


class ReportForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Report
        fields = ('reason_category', 'reason')
        widgets = {
            'reason_category': forms.RadioSelect,
            'reason': forms.Textarea(attrs={'rows': 4, 'maxlength': 1000, 'placeholder': 'Tell us what is wrong with this listing…'}),
        }
        labels = {'reason_category': 'Reason', 'reason': 'Details'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style()

    def clean_reason(self):
        reason = self.cleaned_data['reason'].strip()
        if len(reason) < 10:
            raise ValidationError('Please describe the problem (at least 10 characters).')
        return reason
