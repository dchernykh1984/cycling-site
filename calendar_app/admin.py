from __future__ import annotations

from typing import ClassVar

from django.contrib import admin
from django.db import models
from django.forms import Textarea

from .forms import CompetitionMaterialForm
from .models import (
    Competition,
    CompetitionComment,
    CompetitionFavorite,
    CompetitionMaterial,
    CompetitionReport,
    CompetitionScheduleItem,
)


class CompetitionMaterialInline(admin.TabularInline):
    """The coverage links, so staff can fix or pull a bad one without going through the event page."""

    model = CompetitionMaterial
    form = CompetitionMaterialForm  # a link or a file, as the event's edit page takes them
    extra = 0


class CompetitionScheduleItemInline(admin.TabularInline):
    """The event's own schedule rows (issue #614), beside its materials; a virtual ride's starts are the ride's."""

    model = CompetitionScheduleItem
    fields = ("day", "time", "text_ru", "text_kk", "text_en", "is_start", "location", "lat", "lng")
    # the start's mark is moved in the site's form, which takes it off one row as it puts it on another; here rows
    # saved one by one would meet the one-start rule halfway
    readonly_fields = ("is_start",)
    raw_id_fields = ("location",)
    extra = 0


@admin.register(Competition)
class CompetitionAdmin(admin.ModelAdmin):
    list_display = ("title", "date_start", "status", "submitted_by")
    list_filter = ("status",)
    readonly_fields = ("upload_token",)
    search_fields = ("title_ru", "title_kk", "title_en")
    inlines: ClassVar[list] = [CompetitionMaterialInline, CompetitionScheduleItemInline]


@admin.register(CompetitionComment)
class CompetitionCommentAdmin(admin.ModelAdmin):
    list_display = ("competition", "author", "created_at")
    list_filter = ("competition",)
    readonly_fields = ("created_at",)
    search_fields = ("body", "author__email")
    formfield_overrides: ClassVar[dict] = {
        models.CharField: {"widget": Textarea(attrs={"rows": 4, "cols": 80})},
    }


@admin.register(CompetitionFavorite)
class CompetitionFavoriteAdmin(admin.ModelAdmin):
    list_display = ("user", "competition", "created_at")
    readonly_fields = ("created_at",)
    search_fields = ("user__email", "competition__title_ru", "competition__title_en")


@admin.register(CompetitionReport)
class CompetitionReportAdmin(admin.ModelAdmin):
    list_display = ("competition", "reported_by", "created_at", "resolved", "resolved_by")
    list_filter = ("resolved",)
    readonly_fields = ("created_at",)
    search_fields = ("reason", "reported_by__email", "competition__title_ru", "competition__title_en")
