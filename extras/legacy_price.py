"""An old function as you might find it, and its replacement."""


# region: legacy
def calc(a, d, t, x=None):
    # DONT TOUCH - ravi 2019
    r = a
    if t == 1 or t == "1":
        r = r - r * 0.1
    if d > 30:
        r = r + 500
    elif d > 7 and t != 1:
        r = r + 200
    if x:
        r = r - 1000
        if r < 0:
            r = 0
    return round(r)
# endregion


# region: modern
def price_due(amount: int, days_late: int, *, early_bird: bool,
              voucher: bool) -> int:
    """Rupees due after discounts and late charges."""
    due = amount * 0.9 if early_bird else amount
    if days_late > 30:
        due += 500
    elif days_late > 7 and not early_bird:
        due += 200
    if voucher:
        due = max(due - 1000, 0)
    return round(due)
# endregion
