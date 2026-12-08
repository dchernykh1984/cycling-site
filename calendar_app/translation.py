from modeltranslation.translator import TranslationOptions, register

from .models import Competition, CompetitionScheduleItem, Discipline, DisciplineCategory, EventType


@register(EventType)
class EventTypeTranslationOptions(TranslationOptions):
    fields = ("name",)


@register(DisciplineCategory)
class DisciplineCategoryTranslationOptions(TranslationOptions):
    fields = ("name",)


@register(Discipline)
class DisciplineTranslationOptions(TranslationOptions):
    fields = ("name",)


@register(Competition)
class CompetitionTranslationOptions(TranslationOptions):
    fields = ("title", "description", "preview_text")


@register(CompetitionScheduleItem)
class CompetitionScheduleItemTranslationOptions(TranslationOptions):
    fields = ("text",)
