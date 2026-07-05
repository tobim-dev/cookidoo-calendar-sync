from datetime import date, time, timedelta
from zoneinfo import ZoneInfo

from cookidoo_calendar_sync.planner import (
    PlannedRecipe,
    PortionNutrition,
    plan_day,
    recipe_duration,
)

TZ = ZoneInfo("Europe/Berlin")
SERVE = time(18, 0)


def _nutrition(kcal: float = 360.0) -> PortionNutrition:
    return PortionNutrition(
        kcal=kcal, carb_g=40.2, protein_g=17.6, fat_g=11.0, reference="pro Portion"
    )


def _recipe(
    recipe_id: str = "r1",
    name: str = "Testrezept",
    seconds: int | None = 2700,
    nutrition: PortionNutrition | None = None,
    servings: int | None = None,
):
    return PlannedRecipe(
        id=recipe_id,
        name=name,
        total_time_seconds=seconds,
        url=f"https://cookidoo.de/recipes/recipe/de-DE/{recipe_id}",
        nutrition=nutrition,
        servings=servings,
    )


def _plan(recipes, **overrides):
    kwargs = dict(
        serve_time=SERVE,
        tz=TZ,
        default_minutes=30,
        round_to_minutes=5,
        title_prefix="🍳 ",
    )
    kwargs.update(overrides)
    return plan_day(date(2026, 7, 3), recipes, **kwargs)


def test_single_recipe_ends_at_serve_time():
    events = _plan([_recipe(seconds=45 * 60)])
    assert len(events) == 1
    assert events[0].end.hour == 18 and events[0].end.minute == 0
    assert events[0].start.hour == 17 and events[0].start.minute == 15
    assert events[0].start.tzinfo is TZ


def test_two_recipes_are_sequential_and_last_ends_at_serve_time():
    main_course = _recipe("r1", "Hauptgericht", 45 * 60)
    dessert = _recipe("r2", "Dessert", 30 * 60)
    events = _plan([main_course, dessert])
    assert len(events) == 2
    # Erstes Rezept beginnt 75 Minuten vor der Servierzeit.
    assert events[0].start.strftime("%H:%M") == "16:45"
    assert events[0].end == events[1].start
    assert events[1].end.strftime("%H:%M") == "18:00"


def test_missing_total_time_uses_default_duration():
    events = _plan([_recipe(seconds=None)], default_minutes=40)
    duration = events[0].end - events[0].start
    assert duration == timedelta(minutes=40)


def test_duration_rounds_up_to_grid():
    assert recipe_duration(
        _recipe(seconds=47 * 60), default_minutes=30, round_to_minutes=5
    ) == timedelta(minutes=50)
    assert recipe_duration(
        _recipe(seconds=3720), default_minutes=30, round_to_minutes=5
    ) == timedelta(minutes=65)
    assert recipe_duration(
        _recipe(seconds=47 * 60), default_minutes=30, round_to_minutes=1
    ) == timedelta(minutes=47)


def test_duplicate_recipes_get_distinct_sync_ids():
    events = _plan([_recipe("r1"), _recipe("r1")])
    assert events[0].sync_id == "2026-07-03:r1"
    assert events[1].sync_id == "2026-07-03:r1:2"


def test_summary_and_description():
    events = _plan([_recipe(name="Linsencurry", seconds=45 * 60)])
    assert events[0].summary == "🍳 Linsencurry"
    assert "https://cookidoo.de/recipes/recipe/de-DE/r1" in events[0].description
    assert "45 Min." in events[0].description
    assert "18:00 Uhr" in events[0].description
    assert "Kalorien" not in events[0].description


def test_description_includes_calories_when_available():
    events = _plan([_recipe(nutrition=_nutrition(kcal=359.6))])
    assert "Kalorien: 360 kcal pro Portion" in events[0].description


def test_description_includes_servings_when_available():
    events = _plan([_recipe(nutrition=_nutrition(), servings=4)])
    description = events[0].description
    assert "Portionen: 4" in description
    # Portionen stehen vor den Kalorien.
    assert description.index("Portionen:") < description.index("Kalorien:")


def test_description_omits_servings_when_missing():
    events = _plan([_recipe()])
    assert "Portionen" not in events[0].description


def test_description_respects_show_flags():
    recipes = [_recipe(nutrition=_nutrition(), servings=4)]
    events = _plan(recipes, show_servings=False, show_calories=False)
    assert "Portionen" not in events[0].description
    assert "Kalorien" not in events[0].description


def test_custom_serve_time():
    events = _plan([_recipe(seconds=30 * 60)], serve_time=time(12, 30))
    assert events[0].end.strftime("%H:%M") == "12:30"
    assert events[0].start.strftime("%H:%M") == "12:00"


def test_empty_day_produces_no_events():
    assert _plan([]) == []
