"""A virtual ride deleted -- by its rider, in the admin -- leaves the numbers made of its power to its copies."""

from django.db.models.signals import pre_delete
from django.dispatch import receiver

from trainer.models import VirtualRide

from . import ftp


@receiver(pre_delete, sender=VirtualRide)
def ride_deleted(sender, instance, **kwargs):
    ftp.ride_deleted(instance)
