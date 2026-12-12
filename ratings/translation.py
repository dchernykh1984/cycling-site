from modeltranslation.translator import TranslationOptions, register

from ratings.models import AgeGroup, RatingGroup


@register(RatingGroup)
class RatingGroupTranslationOptions(TranslationOptions):
    fields = ("name",)


@register(AgeGroup)
class AgeGroupTranslationOptions(TranslationOptions):
    fields = ("name",)
