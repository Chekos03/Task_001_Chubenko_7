import json 
import re
import zlib
from typing import Literal

from langchain_core.tools import tool
from pydantic import BaseModel, Field, ValidationError, field_validator

from .catalog import (BIG_BOX_SURCHARGE, CITY_TARIFF, PRICES, PRODUCTS, PROMO_CODES, STOCK, STORES)


Store = Literal["Rozetka", "Comfy", "Foxtrot"]
Category = Literal["in_ear", "on_ear", "over_ear", "any"]
BRANDS = ("xiaomi", "samsung", "jbl", "sony", "anker", "apple", "marshall")


#дефолтна відповідь тула
def ok(data: dict) -> str:
    """Успіх: {"status": "ok", "data":{...}}"""
    return json.dumps({"status": "ok", "data": data}, ensure_ascii=False)

def err(message: str) -> str:
    """Помилка: {"status": "error", "error": "..."}"""
    return json.dumps({"status": "error", "error": message}, ensure_ascii=False)

def validation_error_to_json(error: ValidationError) -> str:
    """Помилку валідації аргуменітів повертаємо як json"""
    problems = [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors()]
    return err("Некоректні аргументи: " + "; ".join(problems))


#спільний валідатор
def normalize_product_id(value: str) -> str:
    """hp-103 -> HP-103, у разі якщо інший формат value error"""
    value = value.strip().upper()
    if not re.fullmatch(r"HP-\d{3}", value):
        raise ValueError("product_id має формат HP-123 (з результатів product_search)")
    return value


#пошук товарів
class ProductSearchInput(BaseModel):
    query: str = Field(description="Що шукаємо, наприклад 'бездротові навушники з ANC'")
    category: Category = Field(default="any", description="in_ear, on_ear, over_ear або any")
    max_price: float | None = Field(default=None, gt=0, le=200_000, description="Максимально ціна в грвинях")

    @field_validator("query")
    @classmethod
    def query_not_empty(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 2:
            raise ValueError("запит має містити хоча б два символи")
        return v[:100]


@tool(args_schema=ProductSearchInput)
def product_search(query: str, category: str = "any", max_price: float | None = None) -> str:
    """Шукає бездротові навушники в каталозі. Повертає id, назву, тип, ANC, батарею,
    рейтинг і мінімальну ціну серед магазинів. Наявність НЕ перевіряє (для цього stock_check).
    """
    q = query.lower()
    wants_anc = "anc" in q or "шумозаглуш" in q or "шумопод" in q
    brands = [b for b in BRANDS if b in q]  # бренди, названі в запиті
    found = []
    for pid, p in PRODUCTS.items():
        min_price = min(PRICES[pid].values())
        if category != "any" and p["category"] != category:
            continue
        if max_price is not None and min_price > max_price:
            continue
        if wants_anc and not p["anc"]:
            continue
        if brands and not any(b in p["name"].lower() for b in brands):
            continue
        found.append({"product_id": pid, **p, "min_price": min_price})
    found.sort(key=lambda x: (-x["rating"], x["min_price"]))
    if not found:
        return err("Нічого не знайдено. Спробуй ширший запит або більшу max_price.")
    return ok({"count": len(found), "items": found})


#порівняння цін
class PriceCompareInput(BaseModel):
    product_id: str = Field(description="Id товару з product_search, формат HP-123")
    stores: list[Store] = Field(default_factory=lambda: list(STORES), description="Магазини для порівняння")

    @field_validator("product_id")
    @classmethod
    def check_id(cls, v: str) -> str:
        return normalize_product_id(v)

    @field_validator("stores")
    @classmethod
    def unique_stores(cls, v: list[str]) -> list[str]:
        if not v:
            raise ValueError("потрібен хоча б один магазин")
        return list(dict.fromkeys(v))

@tool(args_schema=PriceCompareInput)
def price_compare(product_id: str, stores: list[str] | None = None) -> str:
    """Порівнює ціну одного товару в магазинах Rozetka, Comfy, Foxtrot, від найдешевшої"""
    if product_id not in PRODUCTS:
        return err(f"Товар {product_id} не знайдено в каталозі")
    stores = stores or list(STORES)
    offers = sorted(({"store": s, "price": PRICES[product_id][s]} for s in stores), key=lambda o: o["price"])
    return ok({"product_id": product_id, "name": PRODUCTS[product_id]["name"],
               "offers": offers, "cheapest": offers[0]})

#наявність
class StockCheckInput(BaseModel):
    product_id: str = Field(description="Id товару, формат HP-123")
    store: Store = Field(description="Магазин: Rozetka, Comfy або Foxtrot")

    @field_validator("product_id")
    @classmethod
    def check_id(cls, v: str) -> str:
        return normalize_product_id(v)

@tool(args_schema=StockCheckInput)
def stock_check(product_id: str, store: str) -> str:
    """Перевіряє, чи є товар у наявності в конкретному магазині і скільки штук."""
    if product_id not in PRODUCTS:
        return err(f"Товар {product_id} не знайдено в каталозі")
    qty = STOCK[product_id][store]
    return ok({"product_id": product_id, "store": store, "in_stock": qty > 0, "quantity": qty})


#доставка
class ShippingCostInput(BaseModel):
    product_id: str = Field(description="Id товару, формат HP-123")
    city: str = Field(description="Місто доставки українською, наприклад 'Львів'")
    item_price: float | None = Field(default=None, gt=0, le=200_000, description="Ціна товару, грн: тоді інструмент порахує повну вартість")

    @field_validator("product_id")
    @classmethod
    def check_id(cls, v: str) -> str:
        return normalize_product_id(v)

    @field_validator("city")
    @classmethod
    def clean_city(cls, v: str) -> str:
        v = v.strip()
        if not re.fullmatch(r"[А-Яа-яІіЇїЄєҐґ'’ -]{2,40}", v):
            raise ValueError("місто пишемо українськими літерами, без цифр")
        return v[0].upper() + v[1:]

@tool(args_schema=ShippingCostInput)
def shipping_cost(product_id: str, city: str, item_price: float | None = None) -> str:
    """Рахує вартість доставки Новою поштою до міста. Якщо передати item_price,
    поверне ще й повну вартість (товар + доставка). Сам НЕ додавай — використовуй цей інструмент.
    """
    if product_id not in PRODUCTS:
        return err(f"Товар {product_id} не знайдено в каталозі")
    if city not in CITY_TARIFF:
        return err(f"Доставка в місто '{city}' не підтримується. Є: {', '.join(CITY_TARIFF)}")
    cost = CITY_TARIFF[city] + BIG_BOX_SURCHARGE[PRODUCTS[product_id]["category"]]
    data = {"product_id": product_id, "city": city, "shipping_uah": cost}
    if item_price is not None:
        data["item_price"] = item_price
        data["total_uah"] = round(item_price + cost, 2)
    return ok(data)


#знижка
class DiscountInput(BaseModel):
    price: float = Field(gt=0, le=200_000, description="Ціна товару, грн")
    promo_code: str = Field(description="Промокод, наприклад STUDENT10")

    @field_validator("promo_code")
    @classmethod
    def code_format(cls, v: str) -> str:
        v = v.strip().upper()
        if not re.fullmatch(r"[A-Z0-9]{4,15}", v):
            raise ValueError("промокод: 4–15 латинських літер або цифр")
        return v


@tool(args_schema=DiscountInput)
def discount_calculator(price: float, promo_code: str) -> str:
    """Рахує ціну після промокоду. Невідомий або непридатний код -> status error"""
    promo = PROMO_CODES.get(promo_code)
    if promo is None:
        return err(f"Промокод {promo_code} не існує")
    if price < promo["min_price"]:
        return err(f"Промокод {promo_code} діє від {promo['min_price']} грн")
    raw = price * promo["value"] / 100 if promo["kind"] == "percent" else promo["value"]
    discount = round(min(raw, promo["max_discount"]), 2)
    return ok({"price": price, "promo_code": promo_code, "discount": discount,
               "final_price": round(price - discount, 2)})

#оформлення замовлення
class PlaceOrderInput(BaseModel):
    product_id: str = Field(description="Id товару, формат HP-123")
    quantity: int = Field(description="Кількість, 1–5")
    address: str = Field(description="Місто і відділення Нової пошти або адреса")
    payment_method: Literal["card", "cash_on_delivery"] = Field(description="card або cash_on_delivery")
    store: Store | None = Field(default=None, description="Магазин; якщо не вказано — найдешевший з наявністю")

    @field_validator("product_id")
    @classmethod
    def check_id(cls, v: str) -> str:
        return normalize_product_id(v)

    @field_validator("quantity")
    @classmethod
    def quantity_range(cls, v: int) -> int:
        if not 1 <= v <= 5:
            raise ValueError("кількість від 1 до 5 штук")
        return v

    @field_validator("address")
    @classmethod
    def address_is_real(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 10 or v.isdigit():
            raise ValueError("адреса занадто коротка: потрібні місто і відділення/вулиця")
        return v


@tool(args_schema=PlaceOrderInput)
def place_order(product_id: str, quantity: int, address: str, payment_method: str,
                store: str | None = None) -> str:
    """Оформлює і ОПЛАЧУЄ замовлення (РИЗИКОВА ДІЯ: виконується лише після підтвердження людини).
    Викликай, тільки коли користувач прямо просить купити чи замовити.
    """
    if product_id not in PRODUCTS:
        return err(f"Товар {product_id} не знайдено в каталозі")
    candidates = [store] if store else sorted(STORES, key=lambda s: PRICES[product_id][s])
    available = [s for s in candidates if STOCK[product_id][s] >= quantity]
    if not available:
        return err(f"Немає {quantity} шт. {product_id} у {', '.join(candidates)}")
    chosen = available[0]
    total = PRICES[product_id][chosen] * quantity
    order_id = f"ORD-{zlib.crc32(f'{product_id}|{chosen}|{quantity}|{address}'.encode()) % 100_000:05d}"
    return ok({"order_id": order_id, "product_id": product_id, "store": chosen, "quantity": quantity,
               "total_uah": total, "address": address, "payment_method": payment_method,
               "status": "paid" if payment_method == "card" else "awaiting_payment"})


SAFE_TOOLS = [product_search, price_compare, stock_check, shipping_cost, discount_calculator]
RISKY_TOOLS = [place_order]

for _t in [*SAFE_TOOLS, *RISKY_TOOLS]:
    _t.handle_validation_error = validation_error_to_json







