from django.db import migrations

# Three sports the calendar is to carry (the maintainer, 2026-11-30), each a direction of its own:
# - orienteering, its kinds by how the course is covered -- on foot, by bike, on skis, at the
#   control points of a trail course -- and rogaines on foot and by bike; the format (sprint,
#   middle, long, score, night) goes into an event's description, a city sprint excepted, which is
#   most often an event of its own;
# - adventure racing: teams navigating across several sports -- trekking, mountain bike, paddling --
#   by length, as the races are told apart;
# - obstacle course racing (OCR): a run over obstacles, a sport of its own and no adventure race.
# Every name in all three locales and in the shape each direction has: (order, name_ru, name_en,
# name_kk), the catch-all last. Each comes after the directions there are, in this order.
_DIRECTIONS = [
    (
        ("Спортивное ориентирование", "Orienteering", "Спорттық бағдарлау"),
        [
            (1, "Ориентирование бегом (кросс)", "Foot Orienteering", "Жүгіріп бағдарлау (кросс)"),
            (2, "Спринт и городское ориентирование", "Sprint and Urban Orienteering", "Спринт және қалалық бағдарлау"),
            (3, "Велоориентирование (MTB-O)", "Mountain Bike Orienteering (MTB-O)", "Велобағдарлау (MTB-O)"),
            (4, "Лыжное ориентирование (Ski-O)", "Ski Orienteering (Ski-O)", "Шаңғымен бағдарлау (Ski-O)"),
            (5, "Трейл-ориентирование (Trail-O)", "Trail Orienteering (Trail-O)", "Трейл-бағдарлау (Trail-O)"),
            (6, "Рогейн", "Rogaining", "Рогейн"),
            (7, "Велорогейн", "Bike Rogaining", "Велорогейн"),
            (8, "Эстафета", "Relay", "Эстафета"),
            (9, "Другое (Спортивное ориентирование)", "Other (Orienteering)", "Басқа (Спорттық бағдарлау)"),
        ],
    ),
    (
        ("Приключенческие гонки", "Adventure Racing", "Шытырман оқиғалы жарыстар"),
        [
            (1, "Спринт (до 12 часов)", "Sprint Adventure Race (up to 12 h)", "Спринт (12 сағатқа дейін)"),
            (2, "Суточная гонка (12–36 часов)", "24-Hour Adventure Race (12–36 h)", "Тәуліктік жарыс (12–36 сағат)"),
            (
                3,
                "Экспедиционная гонка (многодневная)",
                "Expedition Race (multi-day)",
                "Экспедициялық жарыс (көпкүндік)",
            ),
            (4, "Другое (Приключенческие гонки)", "Other (Adventure Racing)", "Басқа (Шытырман оқиғалы жарыстар)"),
        ],
    ),
    (
        ("Забеги с препятствиями (OCR)", "Obstacle Course Racing (OCR)", "Кедергілі жарыстар (OCR)"),
        [
            (1, "Спринт (OCR)", "Sprint OCR", "Спринт (OCR)"),
            (2, "Классическая дистанция (OCR)", "Classic Distance OCR", "Классикалық қашықтық (OCR)"),
            (3, "Ультра (OCR)", "Ultra OCR", "Ультра (OCR)"),
            (4, "Эстафета и командный зачёт (OCR)", "Relay and Team OCR", "Эстафета және командалық есеп (OCR)"),
            (5, "Другое (Забеги с препятствиями)", "Other (Obstacle Course Racing)", "Басқа (Кедергілі жарыстар)"),
        ],
    ),
]


def add_directions(apps, schema_editor):
    DisciplineCategory = apps.get_model("calendar_app", "DisciplineCategory")
    Discipline = apps.get_model("calendar_app", "Discipline")
    for (name_ru, name_en, name_kk), kinds in _DIRECTIONS:
        last = DisciplineCategory.objects.exclude(name_en=name_en).order_by("-order").first()
        category, _ = DisciplineCategory.objects.get_or_create(
            name_en=name_en,
            defaults={
                "name": name_ru,
                "name_ru": name_ru,
                "name_kk": name_kk,
                "order": (last.order + 1) if last else 1,
            },
        )
        for order, kind_ru, kind_en, kind_kk in kinds:
            Discipline.objects.get_or_create(
                name_en=kind_en,
                category=category,
                defaults={"name": kind_ru, "name_ru": kind_ru, "name_kk": kind_kk, "order": order},
            )


def remove_directions(apps, schema_editor):
    """Reverse: drop the directions and their disciplines -- but refuse if any competition uses one,
    so a rollback never silently strips a competition of its discipline."""
    Discipline = apps.get_model("calendar_app", "Discipline")
    DisciplineCategory = apps.get_model("calendar_app", "DisciplineCategory")
    for (_ru, name_en, _kk), kinds in _DIRECTIONS:
        qs = Discipline.objects.filter(category__name_en=name_en, name_en__in=[k[2] for k in kinds])
        linked = sorted(qs.filter(competitions__isnull=False).values_list("pk", flat=True).distinct())
        if linked:
            raise RuntimeError(f"Cannot reverse 0047: {name_en} disciplines {linked} are linked to competitions.")
    for (_ru, name_en, _kk), kinds in _DIRECTIONS:
        Discipline.objects.filter(category__name_en=name_en, name_en__in=[k[2] for k in kinds]).delete()
        DisciplineCategory.objects.filter(name_en=name_en, disciplines__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("calendar_app", "0046_material_file"),
    ]

    operations = [
        migrations.RunPython(add_directions, remove_directions),
    ]
