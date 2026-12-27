# Slotwise

The example project of *AI-Powered Product Engineering* by Ashish Jayswal: booking
software for any business with a limited number of places.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
python -m pytest -q
python -m app.demo               # sample data; prints how to sign in
uvicorn app.main:create_app --factory --reload
```

Open http://localhost:8000. The browser test needs Node 22+ and Chrome:
`node e2e/check-in.mjs`.

This is teaching code. Before you serve customers, replace the small sign-in
module with a mature library, and add database migrations (see the chapters on architecture and deployment).

## Use

You may use this code in your own programs and lessons. Republishing substantial
parts of the book or the project requires permission from the author.
