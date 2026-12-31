"""A virtual ride deleted -- by its rider, in the admin -- takes along what was made of a power that does not count."""

from django.db.models.signals import pre_delete
from django.dispatch import receiver

from trainer.models import VirtualRide

from . import ftp


@receiver(pre_delete, sender=VirtualRide)
def ride_deleted(sender, instance, **kwargs):
    ftp.ride_deleted(instance)
