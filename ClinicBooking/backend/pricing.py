"""Coupon validation and price calculation (visit fee + services - coupon - points)."""
import math
from datetime import date

from config import POINT_VALUE_EGP


def used_count(db, coupon_id: int) -> int:
    """How many bookings currently hold this coupon (cancelled/rejected ones free it up)."""
    return db.execute("""SELECT COUNT(*) FROM appointments
                         WHERE coupon_id=? AND status NOT IN ('cancelled','rejected')""",
                      (coupon_id,)).fetchone()[0]


def check_coupon(db, code: str):
    """Return (coupon_row, None) when the code can be used now, else (None, error message)."""
    code = (code or "").strip()
    if not code:
        return None, "Enter a coupon code."
    c = db.execute("SELECT * FROM coupons WHERE code = ? COLLATE NOCASE", (code,)).fetchone()
    if not c:
        return None, "That coupon code doesn't exist."
    if not c["is_active"]:
        return None, "This coupon isn't active anymore."
    if c["expires_on"] and date.today().isoformat() > c["expires_on"]:
        return None, f"This coupon expired on {c['expires_on']}."
    if c["max_uses"] is not None and used_count(db, c["id"]) >= c["max_uses"]:
        return None, "This coupon has reached its usage limit."
    return c, None


def coupon_status(db, c) -> str:
    """Label used by the admin coupons page."""
    if not c["is_active"]:
        return "Disabled"
    if c["expires_on"] and date.today().isoformat() > c["expires_on"]:
        return "Expired"
    if c["max_uses"] is not None and used_count(db, c["id"]) >= c["max_uses"]:
        return "Used up"
    return "Active"


def quote(visit_fee: float, services_total: float, coupon_percent: int = 0, points_available: int = 0) -> dict:
    """Authoritative price breakdown. Points are only spent on what's left after the coupon."""
    subtotal = round(visit_fee + services_total, 2)
    coupon_discount = round(subtotal * coupon_percent / 100, 2) if coupon_percent else 0.0
    after_coupon = round(subtotal - coupon_discount, 2)
    points_used = 0
    if points_available > 0 and after_coupon > 0:
        points_used = min(int(points_available), math.floor(after_coupon / POINT_VALUE_EGP))
    points_discount = round(points_used * POINT_VALUE_EGP, 2)
    return {
        "subtotal": subtotal,
        "coupon_discount": coupon_discount,
        "points_used": points_used,
        "points_discount": points_discount,
        "total": round(after_coupon - points_discount, 2),
    }
