import base64
import json

from sqlalchemy import Select
from sqlalchemy.orm import Session

from app.errors import Invalid


# region: keyset
def encode_cursor(last_id: int) -> str:
    return base64.urlsafe_b64encode(json.dumps({"id": last_id}).encode()).decode()


def decode_cursor(cursor: str) -> int:
    try:
        return int(json.loads(base64.urlsafe_b64decode(cursor))["id"])
    except (ValueError, KeyError, TypeError) as error:
        raise Invalid("This page link is not valid.") from error


def page(session: Session, query: Select, id_column, *, cursor: str | None,
         limit: int) -> tuple[list, str | None]:
    """Fetch one extra row to learn whether another page exists."""
    limit = max(1, min(limit, 100))
    if cursor:
        query = query.where(id_column > decode_cursor(cursor))
    rows = list(session.scalars(query.order_by(id_column).limit(limit + 1)))
    has_more = len(rows) > limit
    rows = rows[:limit]
    return rows, encode_cursor(rows[-1].id) if has_more else None
# endregion
