# Slotwise

The example project of *AI Product Engineering* by Ashish Jayswal: booking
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

## On your own server

`deploy/` contains what a server with Docker needs: Caddy with HTTPS, the
application and PostgreSQL. The book explains each step in the chapter
*Your own server, run from Claude Desktop*.

```bash
bash prepare-server.sh                   # once, as root, on a fresh Ubuntu
./deploy/make-env.sh app.example.com     # writes deploy/.env
./deploy/update.sh                       # first start, and every new version
./deploy/backup.sh                       # save the database
```

The scripts do not depend on Python. For a product in another technology, copy
`deploy/`, bring your own Dockerfile with a health check, and adapt the port in
the Caddyfile, the database image and the dump command.

This is teaching code. Before you serve customers, replace the small sign-in
module with a mature library, and add database migrations (see the
chapters on architecture and deployment).

## Use

You may use this code in your own programs and lessons. Republishing substantial
parts of the book or the project requires permission from the author.
