# BenchCraft

Desktop app for setting up Frappe and ERPNext on Ubuntu 22.04, 24.04 or 26.04.

## Install on a new computer

    sudo apt update
    sudo apt install ./benchcraft_0.2.3_amd64.deb

Open **BenchCraft** from the applications menu, run **System setup**, then **New setup**.

The `.deb` is not stored in this repository. Build it with `packaging/build-deb.sh`, or get it from a colleague.

1. **System setup** installs MariaDB, Redis, Node, Yarn, uv and Bench. Ubuntu asks for your computer password.
   Tick **Prepare the database** only on a new computer: it sets the MariaDB root password.
2. **New setup** creates a bench, a site and, if you choose, demo data.
3. Press **Start site** and sign in as `Administrator`.

## Update an installed app

Pushing to GitHub does not update installed copies. Each computer needs the new `.deb`.

1. **Whoever makes the release:** raise `VERSION` in `packaging/build-deb.sh`, run `packaging/build-deb.sh`
   and send the new file from `dist/`.
2. **Whoever uses the app:** close BenchCraft, then run this in the folder that holds the file:

       sudo apt install ./benchcraft_0.2.3_amd64.deb

3. Open BenchCraft again. `dpkg-query -W benchcraft` shows the installed version.

Benches, sites, databases, backups and settings stay as they are.

## What else it does

- **Dashboard, Infrastructure:** live load, history, bench health and a map of benches, sites and databases.
- **Performance:** shows what uses memory; you choose what to close or stop, and confirm it.
- **Backups:** one queue in your crontab instead of many jobs, with a keep rule, a second copy and a restore test.
  Nothing changes until you save a schedule, and the earlier crontab is saved first.
- **Storage, Cleanup, History:** disk use, unused databases, cache cleanup and past installation logs.

## Develop

Needs Git, Node, npm, `python3-venv`, `python3-gi` and `gir1.2-webkit2-4.1`.

    ./run.sh             # desktop window
    ./run.sh --browser   # prints a local address to open in a browser
    packaging/build-deb.sh

Tests: `PYTHONPATH=backend .venv/bin/python -m pytest tests` (needs `pytest` and `httpx` in `.venv`).

## Limits

- Frappe and ERPNext 13, 14, 15, 16 and develop passed installation, sign-in, backup and restore test in a clean Ubuntu 24.04 container. v12 needs an older Ubuntu and is disabled. v13 is end of life. Other apps than ERPNext are not tested.
- Versions 13 to develop also passed on Ubuntu 22.04 and 26.04. Not yet tested on a new physical laptop.
- Cleanup deletes files permanently; read what you select.
- The backup queue also deletes old backup files beyond the numbers you choose to keep.
- Force close in Performance loses unsaved work.
- Dropping a database saves a backup in `~/benchcraft-backups` first. Removing a bench does too, unless you untick it. App code is not backed up.

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
