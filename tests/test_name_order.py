"""Names with numbers are listed as people count."""
from app.ui.bridge.profiles import by_number


def test_the_order():
    names = ["Shop 10", "shop 2", "Shop 1", "10", "9 lives", "Shop", "Shop 2b", "", "\u041f\u043e\u0447\u0442\u0430 3", "\u043f\u043e\u0447\u0442\u0430 12", "Shop 02", "\u00b2"]
    assert sorted(names, key=by_number)[:9] == ["", "9 lives", "10", "Shop", "Shop 1", "shop 2", "Shop 02", "Shop 2b", "Shop 10"]
    assert sorted(names, key=by_number)[-2:] == ["\u041f\u043e\u0447\u0442\u0430 3", "\u043f\u043e\u0447\u0442\u0430 12"] and by_number(None) == [""]
