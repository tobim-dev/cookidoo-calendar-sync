from types import SimpleNamespace

from cookidoo_calendar_sync.cookidoo_client import (
    extract_calories_per_portion,
    extract_servings,
)


def _details(nutritions, quantity=1, unit_notation="Portion"):
    return SimpleNamespace(
        nutrition_groups=[
            SimpleNamespace(
                name="Nährwerte",
                recipe_nutritions=[
                    SimpleNamespace(
                        nutritions=nutritions,
                        quantity=quantity,
                        unit_notation=unit_notation,
                    )
                ],
            )
        ]
    )


def _nutrition(number, type_, unittype=None):
    return SimpleNamespace(number=number, type=type_, unittype=unittype or type_)


def test_extracts_kcal_per_portion():
    details = _details([_nutrition(1505.0, "kJ"), _nutrition(359.6, "kcal")])
    assert extract_calories_per_portion(details) == "360 kcal pro Portion"


def test_matches_kcal_in_type_or_unittype():
    details = _details([_nutrition(420.0, "energy", "kcal")])
    assert extract_calories_per_portion(details) == "420 kcal pro Portion"


def test_quantity_greater_one_is_included():
    details = _details([_nutrition(95.0, "kcal")], quantity=2, unit_notation="Stück")
    assert extract_calories_per_portion(details) == "95 kcal pro 2 Stück"


def test_missing_unit_falls_back_to_portion():
    details = _details([_nutrition(300.0, "kcal")], unit_notation="")
    assert extract_calories_per_portion(details) == "300 kcal pro Portion"


def test_no_kcal_entry_returns_none():
    details = _details([_nutrition(1505.0, "kJ"), _nutrition(12.0, "protein", "g")])
    assert extract_calories_per_portion(details) is None


def test_no_nutrition_groups_returns_none():
    assert extract_calories_per_portion(SimpleNamespace(nutrition_groups=[])) is None
    assert extract_calories_per_portion(SimpleNamespace(nutrition_groups=None)) is None


def test_extract_servings():
    assert extract_servings(SimpleNamespace(serving_size=4)) == 4
    # Die Bibliothek liefert 0, wenn Cookidoo keine Angabe hat.
    assert extract_servings(SimpleNamespace(serving_size=0)) is None
    assert extract_servings(SimpleNamespace(serving_size=None)) is None
    assert extract_servings(SimpleNamespace()) is None
