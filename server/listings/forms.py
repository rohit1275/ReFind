from django import forms
from django.core.exceptions import ValidationError

from .models import Listing, Message, Report, Request, User

MAX_IMAGE_SIZE = 5 * 1024 * 1024
MAX_DOCUMENT_SIZE = 10 * 1024 * 1024
DOCUMENT_EXTENSIONS = {'pdf', 'doc', 'docx'}


def validate_image_upload(upload):
    if upload is None:
        return
    if upload.size > MAX_IMAGE_SIZE:
        raise ValidationError('Images must be smaller than 5 MB.')
    content_type = getattr(upload, 'content_type', '')
    if content_type and not content_type.startswith('image/'):
        raise ValidationError('Please upload a valid image file.')


def validate_document_upload(upload):
    if upload is None:
        return
    if upload.size > MAX_DOCUMENT_SIZE:
        raise ValidationError('Documents must be smaller than 10 MB.')
    extension = upload.name.rsplit('.', 1)[-1].lower() if '.' in upload.name else ''
    if extension not in DOCUMENT_EXTENSIONS:
        raise ValidationError('Please upload a PDF, DOC, or DOCX document.')


class ListingForm(forms.ModelForm):
    """Form for creating or editing a listing."""

    class Meta:
        model = Listing
        fields = (
            'title',
            'description',
            'category',
            'condition',
            'listing_type',
            'price',
            'wanted_item_text',
            'image',
            'image2',
            'image3',
            'document',
        )
        widgets = {
            'description': forms.Textarea(attrs={'rows': 4, 'placeholder': 'Describe your item: condition details, included accessories, reason for selling...'}),
            'price': forms.NumberInput(attrs={'min': '0', 'step': '1', 'placeholder': '₹ 0'}),
            'wanted_item_text': forms.TextInput(attrs={'placeholder': 'e.g. Programming textbook, DSA book...'}),
            'title': forms.TextInput(attrs={'placeholder': 'e.g. MacBook Air M1 2020'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Main image required on create; optional on edit when one already exists.
        has_existing_image = bool(self.instance and self.instance.pk and self.instance.image)
        self.fields['image'].required = not has_existing_image
        self.fields['image2'].required = False
        self.fields['image3'].required = False
        self.fields['document'].required = False
        self.fields['price'].required = False
        self.fields['wanted_item_text'].required = False
        self.fields['image'].label = 'Main Image (required)'
        self.fields['image2'].label = 'Second Image (optional)'
        self.fields['image3'].label = 'Third Image (optional)'
        self.fields['document'].label = 'Document (optional)'
        for name in self.fields:
            css = self.fields[name].widget.attrs.get('class', '')
            self.fields[name].widget.attrs['class'] = f'{css} rf-input'.strip()

    def clean(self):
        cleaned_data = super().clean()
        listing_type = cleaned_data.get('listing_type')
        price = cleaned_data.get('price')
        wanted = cleaned_data.get('wanted_item_text', '').strip()
        image = cleaned_data.get('image')

        for field_name in ('image', 'image2', 'image3'):
            uploaded = cleaned_data.get(field_name)
            if uploaded:
                try:
                    validate_image_upload(uploaded)
                except ValidationError as error:
                    self.add_error(field_name, error)
        document = cleaned_data.get('document')
        if document:
            try:
                validate_document_upload(document)
            except ValidationError as error:
                self.add_error('document', error)

        if listing_type == Listing.ListingType.SELL and price is None:
            self.add_error('price', 'Sale listings need a price.')
        if listing_type == Listing.ListingType.EXCHANGE and not wanted:
            self.add_error('wanted_item_text', 'Tell people what you want in return for the exchange.')
        if listing_type != Listing.ListingType.EXCHANGE:
            cleaned_data['wanted_item_text'] = ''
        if listing_type != Listing.ListingType.SELL:
            cleaned_data['price'] = None
        if not image and not (self.instance and self.instance.pk and self.instance.image):
            self.add_error('image', 'Please upload at least one photo of your item.')
        return cleaned_data


class ExchangeRequestForm(forms.ModelForm):
    """Form for submitting an exchange request, with optional offered_listing selection."""

    class Meta:
        model = Request
        fields = ('offered_listing', 'message')
        widgets = {
            'message': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Tell the owner what you are offering and why...'}),
        }

    def __init__(self, *args, requester=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['offered_listing'].required = False
        self.fields['offered_listing'].label = 'Your listing to offer (optional)'
        if requester is not None:
            # Any available listing owned by the requester can be offered in an exchange.
            self.fields['offered_listing'].queryset = Listing.objects.filter(
                owner=requester,
                status=Listing.Status.AVAILABLE,
            ).order_by('-created_at')
        else:
            self.fields['offered_listing'].queryset = Listing.objects.none()
        self.fields['offered_listing'].empty_label = 'Select one of your listings (optional)'


class RequestForm(forms.ModelForm):
    """Simple request form (buy / donate) with just a message note."""

    class Meta:
        model = Request
        fields = ('message',)
        widgets = {
            'message': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Add a note to the seller (optional)...'}),
        }


class ProfileForm(forms.ModelForm):
    """Form for editing user profile details."""

    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'phone', 'hostel', 'bio', 'avatar')
        widgets = {
            'bio': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Tell other students a little about yourself...'}),
            'phone': forms.TextInput(attrs={'placeholder': '+91 98765 43210'}),
            'hostel': forms.TextInput(attrs={'placeholder': 'e.g. Block A, Room 204'}),
        }

    def clean_avatar(self):
        avatar = self.cleaned_data.get('avatar')
        validate_image_upload(avatar)
        return avatar

    def save(self, commit=True):
        user = super().save(commit=False)
        # Keep full_name and avatar_initials in sync
        full = f'{user.first_name} {user.last_name}'.strip()
        if full:
            user.full_name = full
        parts = (user.full_name or user.username).split()
        user.avatar_initials = ''.join(p[0] for p in parts[:2]).upper() if parts else 'U'
        if commit:
            user.save()
        return user


class MessageForm(forms.ModelForm):
    class Meta:
        model = Message
        fields = ('body',)
        widgets = {
            'body': forms.Textarea(attrs={
                'rows': 2,
                'placeholder': 'Write a message...',
                'class': 'message-input',
            }),
        }


class ReportForm(forms.ModelForm):
    class Meta:
        model = Report
        fields = ('reason',)
        widgets = {
            'reason': forms.Textarea(attrs={
                'rows': 3,
                'placeholder': 'Tell us what is wrong with this listing...',
            }),
        }
