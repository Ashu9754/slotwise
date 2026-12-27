from itertools import product

from extras.legacy_price import calc, price_due


# region: characterise
def test_new_function_agrees_with_the_old_one_everywhere():
    amounts = [0, 1, 999, 1000, 1005, 15_000, 99_999]
    days = [-1, 0, 7, 8, 30, 31, 400]
    for amount, late, early, voucher in product(amounts, days, [1, 0], [True, None]):
        old = calc(amount, late, early, voucher)
        new = price_due(amount, late, early_bird=early == 1,
                      voucher=bool(voucher))
        assert new == old, (amount, late, early, voucher)
# endregion


# region: quirk
def test_known_quirk_text_one_is_charged_for_being_late():
    """'1' gets the discount AND the late charge. Ask before removing it."""
    assert calc(1000, 10, 1) == 900
    assert calc(1000, 10, "1") == 1100
# endregion
