import csv
import io
from collections.abc import Iterable, Iterator


# region: csv
def safe_cell(value: object) -> str:
    """Stop spreadsheets from running a cell as a formula."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def csv_lines(header: list[str], rows: Iterable[Iterable]) -> Iterator[str]:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    for row in [header, *([safe_cell(v) for v in row] for row in rows)]:
        writer.writerow(row)
        yield buffer.getvalue()
        buffer.seek(0)
        buffer.truncate()
# endregion
