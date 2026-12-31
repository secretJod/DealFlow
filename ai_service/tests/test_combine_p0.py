"""P0 2026-12-29: on-road prices must not be shown as "Web · used"; a wide range is not "high" confidence."""
from seller.agent import combine as C

U = {"title": "Honda Shine", "brand": "Honda", "model": "Shine", "category": "Vehicles", "age_months": 24,
     "condition": "good", "km": 18000, "city": "Mumbai"}


def pt(price, url, title="Honda Shine used"):
    return {"price": price, "kind": "used", "url": url, "title": title, "year": None, "km": None, "condition": None}


def test_on_road_page_moves_to_new_reference():
    used = [pt(93000, "https://www.bikedekho.com/honda/shine/on-road-price-in-mumbai", "Honda Shine On Road Price"),
            pt(97000, "https://www.bikewale.com/honda-bikes/shine/price-in-mumbai/", "Shine ex-showroom price")]
    used += [pt(p, f"https://www.olx.in/item/{i}") for i, p in enumerate((52000, 55000, 54000))]
    est = C.combine(used, [], [], U)
    assert all(s["kind"] != "web_used" or "on-road" not in s["url"] for s in est["sources"])
    assert est["high"] < 80000


def test_used_page_mentioning_used_stays_used():
    p = pt(50000, "https://www.bikedekho.com/used-honda-shine-on-road", "Used Honda Shine")
    keep, new = C.split_new([p], [])
    assert keep and not new


def test_market_rows_never_reclassified():
    p = {**pt(90000, "https://x.in/on-road-price"), "kind": "market_used"}
    keep, _ = C.split_new([p], [])
    assert keep


def test_wide_range_caps_confidence():
    assert C.cap_confidence("high", 28000, 94000) == "low"
    assert C.cap_confidence("high", 40000, 70000) == "medium"
    assert C.cap_confidence("high", 50000, 60000) == "high"
    assert C.cap_confidence("medium", 40000, 70000) == "medium"


def test_combine_wide_spread_not_high():
    used = [pt(p, f"https://www.olx.in/item/{i}") for i, p in enumerate((28000, 30000, 60000, 90000, 94000, 92000))]
    used[3]["url"] = "https://www.cardekho.com/x"
    assert C.combine(used, [], [], U)["confidence"] != "high"
