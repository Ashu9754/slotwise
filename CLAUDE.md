# Slotwise

Booking software. FastAPI, SQLAlchemy 2, PostgreSQL in production,
SQLite in tests.

## Commands
- One test file: `python -m pytest tests/test_payments.py -q`
- All tests: `python -m pytest -q`
- Lint: `python -m ruff check .`

## Rules the code cannot show you
- Money is an integer number of paise. Never use float for money.
- Every query on tenant data filters by `org_id` from the `Actor`. An `org_id`
  from a request body or URL is a bug.
- Services raise errors from `app/errors.py`. Routes do not build error responses.
- A change to money, places or roles writes an audit row in the same transaction.

## Gotchas
- SQLite ignores `FOR UPDATE`. The last-place race test runs only with
  `TEST_POSTGRES_URL` set. Run it after touching `bookings.py` or `payments.py`.
- Never edit an applied migration. Write a new one.
- If `deploy/.env` exists, this is a server. Do not edit code here. Update with
  `deploy/update.sh`, and never show the contents of `deploy/.env`.
