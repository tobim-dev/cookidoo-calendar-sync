from datetime import date

from cookidoo_calendar_sync.planner import PlannedRecipe, PortionNutrition
from cookidoo_calendar_sync.yazio_push import build_day_items

DAY = date(2026, 7, 5)


def _recipe(
    recipe_id: str = "r1",
    name: str = "Linsencurry",
    kcal: float = 360.0,
    servings: int | None = 4,
    nutrition_quantity: int = 1,
    with_nutrition: bool = True,
):
    nutrition = None
    if with_nutrition:
        nutrition = PortionNutrition(
            kcal=kcal,
            carb_g=40.0,
            protein_g=17.5,
            fat_g=11.0,
            reference="pro Portion",
            quantity=nutrition_quantity,
        )
    return PlannedRecipe(
        id=recipe_id,
        name=name,
        total_time_seconds=2700,
        url=None,
        nutrition=nutrition,
        servings=servings,
    )


def test_household_of_two_eats_half_the_servings():
    # 4 Portionen gekocht, geteilt durch 2 -> 2 Portionen gegessen -> Werte x2.
    items, skipped = build_day_items(DAY, [_recipe()], portion_divisor=2.0)
    assert skipped == 0
    assert items == [
        {
            "external_id": "2026-07-05:r1",
            "name": "Linsencurry",
            "kcal": 720.0,
            "carb": 80.0,
            "protein": 35.0,
            "fat": 22.0,
        }
    ]


def test_odd_servings_scale_fractionally():
    # 3 Portionen ÷ 2 = 1,5 Portionen gegessen.
    items, _ = build_day_items(DAY, [_recipe(servings=3)], portion_divisor=2.0)
    assert items[0]["kcal"] == 540.0


def test_missing_servings_tracks_one_portion():
    items, skipped = build_day_items(DAY, [_recipe(servings=None)], portion_divisor=2.0)
    assert skipped == 0
    assert items[0]["kcal"] == 360.0


def test_nutrition_reference_quantity_is_normalized():
    # Nährwerte "pro 2 Stück" (quantity=2), 12 Stück gekocht, ÷2 -> 6 Stück
    # gegessen = Faktor 3 auf die Bezugsmenge.
    recipe = _recipe(servings=12, nutrition_quantity=2, kcal=95.0)
    items, _ = build_day_items(DAY, [recipe], portion_divisor=2.0)
    assert items[0]["kcal"] == 285.0


def test_recipe_without_nutrition_is_skipped():
    items, skipped = build_day_items(
        DAY, [_recipe(with_nutrition=False), _recipe(recipe_id="r2")], portion_divisor=2.0
    )
    assert skipped == 1
    assert [item["external_id"] for item in items] == ["2026-07-05:r2"]


def test_duplicate_recipes_get_distinct_external_ids():
    items, _ = build_day_items(DAY, [_recipe(), _recipe()], portion_divisor=2.0)
    assert [item["external_id"] for item in items] == [
        "2026-07-05:r1",
        "2026-07-05:r1:2",
    ]


def test_missing_macros_stay_none():
    recipe = PlannedRecipe(
        id="r1",
        name="Testrezept",
        total_time_seconds=None,
        url=None,
        nutrition=PortionNutrition(
            kcal=300.0, carb_g=None, protein_g=None, fat_g=None, reference="pro Portion"
        ),
        servings=2,
    )
    items, _ = build_day_items(DAY, [recipe], portion_divisor=2.0)
    assert items[0]["kcal"] == 300.0
    assert items[0]["carb"] is None
    assert items[0]["protein"] is None
    assert items[0]["fat"] is None
