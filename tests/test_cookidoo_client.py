from types import SimpleNamespace

from cookidoo_calendar_sync.cookidoo_client import (
    extract_nutrition_per_portion,
    extract_servings,
)


def _nutrition(number, type_, unittype=None):
    return SimpleNamespace(number=number, type=type_, unittype=unittype or type_)


def _block(nutritions, quantity=1, unit_notation="Portion"):
    return SimpleNamespace(nutritions=nutritions, quantity=quantity, unit_notation=unit_notation)


def _details(*blocks):
    return SimpleNamespace(
        nutrition_groups=[SimpleNamespace(name="Nährwerte", recipe_nutritions=list(blocks))]
    )


FULL_BLOCK = _block(
    [
        _nutrition(1505.0, "kJ"),
        _nutrition(359.6, "kcal"),
        _nutrition(40.2, "carb", "g"),
        _nutrition(17.6, "protein", "g"),
        _nutrition(11.0, "fat", "g"),
    ]
)


def test_extracts_kcal_and_macros_per_portion():
    nutrition = extract_nutrition_per_portion(_details(FULL_BLOCK))
    assert nutrition is not None
    assert nutrition.kcal == 359.6
    assert nutrition.carb_g == 40.2
    assert nutrition.protein_g == 17.6
    assert nutrition.fat_g == 11.0
    assert nutrition.reference == "pro Portion"
    assert nutrition.quantity == 1
    assert nutrition.calories_text == "360 kcal pro Portion"


def test_prefers_portion_block_over_per_100g():
    per_100g = _block([_nutrition(120.0, "kcal")], quantity=100, unit_notation="g")
    nutrition = extract_nutrition_per_portion(_details(per_100g, FULL_BLOCK))
    assert nutrition.kcal == 359.6
    assert nutrition.reference == "pro Portion"


def test_excludes_sub_nutrients():
    block = _block(
        [
            _nutrition(359.6, "kcal"),
            _nutrition(5.0, "sugar", "g"),  # "davon Zucker" zählt nicht als Kohlenhydrate
            _nutrition(3.0, "saturated fat", "g"),  # gesättigte Fette zählen nicht als Fett
            _nutrition(11.0, "fat", "g"),
        ]
    )
    nutrition = extract_nutrition_per_portion(_details(block))
    assert nutrition.carb_g is None
    assert nutrition.fat_g == 11.0


def test_german_type_names_are_matched():
    block = _block(
        [
            _nutrition(420.0, "energy", "kcal"),
            _nutrition(50.0, "Kohlenhydrate", "g"),
            _nutrition(20.0, "Eiweiß", "g"),
            _nutrition(12.0, "Fett", "g"),
            _nutrition(4.0, "gesättigte Fettsäuren", "g"),
        ]
    )
    nutrition = extract_nutrition_per_portion(_details(block))
    assert (nutrition.kcal, nutrition.carb_g, nutrition.protein_g, nutrition.fat_g) == (
        420.0,
        50.0,
        20.0,
        12.0,
    )


def test_quantity_greater_one_reference():
    block = _block([_nutrition(95.0, "kcal")], quantity=2, unit_notation="Stück")
    nutrition = extract_nutrition_per_portion(_details(block))
    assert nutrition.reference == "pro 2 Stück"
    assert nutrition.quantity == 2
    assert nutrition.calories_text == "95 kcal pro 2 Stück"


def test_no_kcal_entry_returns_none():
    block = _block([_nutrition(1505.0, "kJ"), _nutrition(12.0, "protein", "g")])
    assert extract_nutrition_per_portion(_details(block)) is None


def test_no_nutrition_groups_returns_none():
    assert extract_nutrition_per_portion(SimpleNamespace(nutrition_groups=[])) is None
    assert extract_nutrition_per_portion(SimpleNamespace(nutrition_groups=None)) is None


def test_extract_servings():
    assert extract_servings(SimpleNamespace(serving_size=4)) == 4
    # Die Bibliothek liefert 0, wenn Cookidoo keine Angabe hat.
    assert extract_servings(SimpleNamespace(serving_size=0)) is None
    assert extract_servings(SimpleNamespace(serving_size=None)) is None
    assert extract_servings(SimpleNamespace()) is None
