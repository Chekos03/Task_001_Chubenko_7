import pytest
from pydantic import ValidationError

from practice1_shopping_agent.tools import (DiscountInput, PlaceOrderInput, PriceCompareInput, ProductSearchInput, ShippingCostInput, StockCheckInput)


def test_product_id_is_normalized():
    assert StockCheckInput(product_id=" hp-106 ", store="Rozetka").product_id == "HP-106"


def test_product_id_wrong_format_rejected():
    with pytest.raises(ValidationError, match="HP-123"):
        PriceCompareInput(product_id="Anker Q30")

def test_search_negative_price_rejected():
    with pytest.raises(ValidationError):
        ProductSearchInput(query="навушники", max_price=-100)


def test_unknown_store_rejected():
    with pytest.raises(ValidationError):
        StockCheckInput(product_id="HP-101", store="Epicentr")


def test_duplicate_stores_removed():
    assert PriceCompareInput(product_id="HP-101", stores=["Comfy", "Comfy", "Rozetka"]).stores == ["Comfy", "Rozetka"]


def test_city_is_capitalized_and_digits_rejected():
    assert ShippingCostInput(product_id="HP-101", city="львів").city == "Львів"
    with pytest.raises(ValidationError, match="без цифр"):
        ShippingCostInput(product_id="HP-101", city="Львів 79000")


def test_promo_code_uppercased_and_format_checked():
    assert DiscountInput(price=2000, promo_code=" student10 ").promo_code == "STUDENT10"
    with pytest.raises(ValidationError):
        DiscountInput(price=2000, promo_code="знижка!")


@pytest.mark.parametrize("qty", [0, 6, -1])
def test_order_quantity_out_of_range(qty):
    with pytest.raises(ValidationError, match="від 1 до 5"):
        PlaceOrderInput(product_id="HP-106", quantity=qty, address="Львів, НП №12", payment_method="card")


def test_order_short_address_rejected():
    with pytest.raises(ValidationError, match="адреса"):
        PlaceOrderInput(product_id="HP-106", quantity=1, address="Львів", payment_method="card")


def test_valid_order_input():
    order = PlaceOrderInput(product_id="hp-106", quantity=2, address="Львів,   НП №12", payment_method="card")
    assert (order.product_id, order.address) == ("HP-106", "Львів, НП №12")