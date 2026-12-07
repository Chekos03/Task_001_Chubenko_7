
STORES = ("Rozetka", "Comfy", "Foxtrot")

#каталог
PRODUCTS = {
    "HP-101": {"name": "Xiaomi Redmi Buds 6 Active", "category": "in_ear", "anc": False, "battery_h": 30, "rating": 4.3},
    "HP-102": {"name": "Xiaomi Redmi Buds 6", "category": "in_ear", "anc": True, "battery_h": 42, "rating": 4.6},
    "HP-103": {"name": "Samsung Galaxy Buds FE", "category": "in_ear", "anc": True, "battery_h": 21, "rating": 4.7},
    "HP-104": {"name": "JBL Tune 520BT", "category": "on_ear", "anc": False, "battery_h": 57, "rating": 4.5},
    "HP-105": {"name": "Sony WH-CH520", "category": "on_ear", "anc": False, "battery_h": 50, "rating": 4.6},
    "HP-106": {"name": "Anker Soundcore Life Q30", "category": "over_ear", "anc": True, "battery_h": 40, "rating": 4.6},
    "HP-107": {"name": "JBL Tune 770NC", "category": "over_ear", "anc": True, "battery_h": 44, "rating": 4.5},
    "HP-108": {"name": "Apple AirPods 4", "category": "in_ear", "anc": False, "battery_h": 30, "rating": 4.7},
    "HP-109": {"name": "Sony WH-1000XM5", "category": "over_ear", "anc": True, "battery_h": 30, "rating": 4.8},
    "HP-110": {"name": "Marshall Major IV", "category": "on_ear", "anc": False, "battery_h": 80, "rating": 4.6},
}

#ціни
PRICES = {
    "HP-101": {"Rozetka": 799, "Comfy": 849, "Foxtrot": 829},
    "HP-102": {"Rozetka": 1599, "Comfy": 1549, "Foxtrot": 1649},
    "HP-103": {"Rozetka": 2899, "Comfy": 2949, "Foxtrot": 2799},
    "HP-104": {"Rozetka": 1999, "Comfy": 1899, "Foxtrot": 1999},
    "HP-105": {"Rozetka": 2199, "Comfy": 2249, "Foxtrot": 2099},
    "HP-106": {"Rozetka": 2799, "Comfy": 2899, "Foxtrot": 2999},
    "HP-107": {"Rozetka": 3999, "Comfy": 3899, "Foxtrot": 4099},
    "HP-108": {"Rozetka": 5999, "Comfy": 5899, "Foxtrot": 6099},
    "HP-109": {"Rozetka": 12999, "Comfy": 13499, "Foxtrot": 12899},
    "HP-110": {"Rozetka": 5499, "Comfy": 5599, "Foxtrot": 5399},
}

#залишки
STOCK = {
    "HP-101": {"Rozetka": 25, "Comfy": 10, "Foxtrot": 7},
    "HP-102": {"Rozetka": 12, "Comfy": 0, "Foxtrot": 4},
    "HP-103": {"Rozetka": 0, "Comfy": 0, "Foxtrot": 0},
    "HP-104": {"Rozetka": 8, "Comfy": 3, "Foxtrot": 0},
    "HP-105": {"Rozetka": 6, "Comfy": 9, "Foxtrot": 2},
    "HP-106": {"Rozetka": 4, "Comfy": 1, "Foxtrot": 0},
    "HP-107": {"Rozetka": 5, "Comfy": 2, "Foxtrot": 6},
    "HP-108": {"Rozetka": 15, "Comfy": 11, "Foxtrot": 9},
    "HP-109": {"Rozetka": 2, "Comfy": 1, "Foxtrot": 3},
    "HP-110": {"Rozetka": 3, "Comfy": 0, "Foxtrot": 2},
}

#доставка нп
CITY_TARIFF = {"Київ": 70, "Львів": 90, "Одеса": 95, "Харків": 90, "Дніпро": 85}
BIG_BOX_SURCHARGE = {"in_ear": 0, "on_ear": 15, "over_ear": 30}

#промокоди
PROMO_CODES = {
    "STUDENT10": {"kind": "percent", "value": 10, "min_price": 1000, "max_discount": 300},
    "SAVE200": {"kind": "fixed", "value": 200, "min_price": 2000, "max_discount": 200},
    "LVIV5": {"kind": "percent", "value": 5, "min_price": 0, "max_discount": 500},
}