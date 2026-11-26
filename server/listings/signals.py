"""Delete stored media that is no longer referenced by any row.

Images are content-addressed, so two listings may share one stored file; an asset
is only deleted when nothing references it any more. Deletion runs after the
transaction commits so a rolled-back delete never removes a live image.
"""

from django.db import transaction
from django.db.models import Q
from django.db.models.signals import post_delete, pre_save
from django.dispatch import receiver

from .models import Listing, User

LISTING_FILE_FIELDS = ('image', 'image2', 'image3', 'document')


def _is_referenced(name):
    return (
        Listing.objects.filter(Q(image=name) | Q(image2=name) | Q(image3=name) | Q(document=name)).exists()
        or User.objects.filter(avatar=name).exists()
    )


def _schedule_delete(storage, names):
    names = {n for n in names if n}
    if not names:
        return

    def _delete():
        for name in names:
            if not _is_referenced(name):
                storage.delete(name)

    transaction.on_commit(_delete)


@receiver(post_delete, sender=Listing)
def delete_listing_files(sender, instance, **kwargs):
    storage = instance.image.storage
    _schedule_delete(storage, [getattr(instance, f).name for f in LISTING_FILE_FIELDS])


@receiver(pre_save, sender=Listing)
def delete_replaced_listing_files(sender, instance, update_fields=None, **kwargs):
    if not instance.pk or (update_fields and not set(update_fields) & set(LISTING_FILE_FIELDS)):
        return
    old = Listing.objects.filter(pk=instance.pk).values(*LISTING_FILE_FIELDS).first()
    if not old:
        return
    replaced = [old[f] for f in LISTING_FILE_FIELDS if old[f] and old[f] != getattr(instance, f).name]
    _schedule_delete(instance.image.storage, replaced)


@receiver(pre_save, sender=User)
def delete_replaced_avatar(sender, instance, update_fields=None, **kwargs):
    if not instance.pk or (update_fields and 'avatar' not in update_fields):
        return
    old = User.objects.filter(pk=instance.pk).values_list('avatar', flat=True).first()
    if old and old != (instance.avatar.name if instance.avatar else ''):
        _schedule_delete(instance.avatar.storage, [old])
