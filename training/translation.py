from modeltranslation.translator import TranslationOptions, register

from training.models import ReadyWorkout


@register(ReadyWorkout)
class ReadyWorkoutTranslationOptions(TranslationOptions):
    fields = ("name", "description")
