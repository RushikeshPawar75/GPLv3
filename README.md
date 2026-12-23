# BenchCraft

Desktop app for setting up Frappe and ERPNext on Ubuntu 22.04 or 24.04.

## Install on a new computer

    sudo apt update
    sudo apt install ./benchcraft_0.1.0_all.deb

Open **BenchCraft** from the applications menu, run **System setup**, then **New setup**.

The `.deb` is not stored in this repository. Build it with `packaging/build-deb.sh`, or get it from a colleague.

1. **System setup** installs MariaDB, Redis, Node, Yarn, uv and Bench. Ubuntu asks for your computer password.
   Tick **Prepare the database** only on a new computer: it sets the MariaDB root password.
2. **New setup** creates a bench, a site and, if you choose, demo data.
3. Press **Start site** and sign in as `Administrator`.

## Develop

Needs Git, Node, npm, `python3-venv`, `python3-gi` and `gir1.2-webkit2-4.1`.

    ./run.sh             # desktop window
    ./run.sh --browser   # prints a local address to open in a browser
    packaging/build-deb.sh

Tests: `PYTHONPATH=backend .venv/bin/python -m pytest tests` (needs `pytest` and `httpx` in `.venv`).

## Limits

- Installation has been tested with Frappe and ERPNext v15. v16 can be selected but is untested. Older versions cannot be installed yet.
- Tested in clean Ubuntu 22.04 and 24.04 containers, not yet on a new physical laptop.
- Cleanup deletes files permanently; read what you select.

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
