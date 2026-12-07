import json

from practice1_shopping_agent.tools import (discount_calculator, place_order, price_compare, product_search, shipping_cost, stock_check)


def run(tool, **args) -> dict:
    return json.loads(tool.invoke(args))


def test_search_respects_max_price_and_anc():
    res = run(product_search, query="бездротові навушники з ANC", max_price=3000)
    assert res["status"] == "ok"
    assert all(i["anc"] and i["min_price"] <= 3000 for i in res["data"]["items"])
    assert [i["product_id"] for i in res["data"]["items"]] == ["HP-103", "HP-102", "HP-106"]


def test_search_nothing_found_is_error():
    assert run(product_search, query="навушники", max_price=500)["status"] == "error"


def test_price_compare_sorted_cheapest_first():
    res = run(price_compare, product_id="HP-106")
    assert res["data"]["cheapest"] == {"store": "Rozetka", "price": 2799}


def test_unknown_product_returns_error_json():
    res = run(price_compare, product_id="HP-999")
    assert res == {"status": "error", "error": "Товар HP-999 не знайдено в каталозі"}


def test_stock_out_of_stock():
    assert run(stock_check, product_id="HP-103", store="Foxtrot")["data"]["in_stock"] is False


def test_shipping_total_to_lviv():
    res = run(shipping_cost, product_id="HP-106", city="Львів", item_price=2799)
    assert res["data"]["shipping_uah"] == 120 and res["data"]["total_uah"] == 2919


def test_shipping_unknown_city():
    assert run(shipping_cost, product_id="HP-106", city="Ужгород")["status"] == "error"


def test_discount_percent_with_cap():
    res = run(discount_calculator, price=5000, promo_code="STUDENT10")
    assert res["data"]["discount"] == 300 and res["data"]["final_price"] == 4700


def test_discount_min_price_not_met():
    assert run(discount_calculator, price=1500, promo_code="SAVE200")["status"] == "error"


def test_invalid_args_return_json_not_exception():
    res = run(discount_calculator, price=-1, promo_code="SAVE200")
    assert res["status"] == "error" and "price" in res["error"]


def test_place_order_picks_cheapest_store_in_stock():
    res = run(place_order, product_id="HP-105", quantity=1, address="Львів, НП №12", payment_method="card")
    assert res["data"]["store"] == "Foxtrot" and res["data"]["total_uah"] == 2099