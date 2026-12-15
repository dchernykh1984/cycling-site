from modeltranslation.translator import TranslationOptions, register

from tracking.models import Gate


@register(Gate)
class GateTranslationOptions(TranslationOptions):
    fields = ("name",)
