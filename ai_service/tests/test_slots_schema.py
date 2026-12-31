from seller.agent import slots as S


def test_unknown_type_asks_type_first():
    assert S.missing_required({"brand": "Honda"}) == ["item_type"]


def test_bike_requires_model_year_km_city():
    u = {"item_type": "bike", "brand": "Honda", "condition": "good"}
    assert S.missing_required(u) == ["model", "year", "km", "city"]


def test_age_satisfies_year_and_gate_needs_confirm():
    u = {"item_type": "bike", "brand": "Honda", "model": "Shine", "age_months": 24, "km": 18000,
         "condition": "good", "city": "Mumbai"}
    assert S.missing_required(u) == []
    assert not S.ready_for_research(u, confirmed=False) and S.ready_for_research(u, confirmed=True)


def test_car_asks_fuel_and_transmission():
    assert {"fuel", "transmission"} <= set(S.missing_required({"item_type": "car"}))


def test_furniture_never_asks_model():
    assert "model" not in S.required("furniture")


def test_summary_card_shape():
    card = S.summary_card({"item_type": "mobile", "brand": "Apple", "model": "iPhone 13"})
    assert card["type"] == "details_summary" and card["details"]["model"] == "iPhone 13"
    assert "storage" in card["missing"] and card["labels"]["storage"] == "Storage (GB)"
