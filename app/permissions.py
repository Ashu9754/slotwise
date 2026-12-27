from dataclasses import dataclass

from app.errors import Forbidden

# region: matrix
MATRIX: dict[str, frozenset[str]] = {
    "owner": frozenset({
        "guest.read", "guest.write", "slot.write", "booking.write",
        "visit.write", "payment.read", "payment.write", "member.write",
        "report.export",
    }),
    "receptionist": frozenset({
        "guest.read", "guest.write", "booking.write",
        "payment.read", "payment.write",
    }),
    "host": frozenset({"guest.read", "visit.write"}),
}


@dataclass(frozen=True)
class Actor:
    """Who is acting, and inside which business."""
    user_id: int
    org_id: int
    role: str

    def require(self, permission: str) -> None:
        if permission not in MATRIX.get(self.role, frozenset()):
            raise Forbidden("Your role does not allow this action.")
# endregion
