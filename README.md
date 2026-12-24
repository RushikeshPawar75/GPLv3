# BenchCraft

Desktop app for setting up Frappe and ERPNext on Ubuntu 22.04, 24.04 or 26.04.

## Install

You need Ubuntu 22.04, 24.04 or 26.04 on a 64-bit Intel or AMD computer, internet, and your computer password.

The installer (`.deb`) is **not** part of the code, so `apt` cannot install it until you have the file.
Use **one** of the two ways below.

### Way 1: you were given the `.deb` file

Copy it to your `Downloads` folder, then run:

```bash
cd ~/Downloads
ls benchcraft_*_amd64.deb      # the file must be listed here
sudo apt update
sudo apt install ./benchcraft_*_amd64.deb
```

### Way 2: build it from this repository

Copy the whole block into a terminal. It takes a few minutes. Your own Node.js is left as it is.

```bash
sudo apt update
sudo apt install -y git curl python3 python3-venv
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"

git clone https://github.com/RushikeshPawar75/GPLv3.git ~/benchcraft-source
cd ~/benchcraft-source
uvx nodeenv --prebuilt --node=22.12.0 ~/benchcraft-source/.node
PATH="$HOME/benchcraft-source/.node/bin:$PATH" packaging/build-deb.sh

sudo apt install -y ./dist/benchcraft_*_amd64.deb
```

The last lines may say the download is unsandboxed "as user '_apt'". That is harmless.

### Open it and set it up

1. Press the **Super** (Windows) key, type **BenchCraft** and click it.
2. Open **System setup** and press **Set up this computer**. It installs MariaDB, Redis, Node, Yarn, uv and Bench.
   - Tick **Prepare the database** only on a **new** computer: it sets the MariaDB root password.
   - On a computer with Frappe projects, note that setup may add a newer Node.js.
3. Open **New setup**, pick a version and create your bench and site.
4. Press **Start site** and sign in as `Administrator`.

### If something goes wrong

| Message | What to do |
|---|---|
| `Unsupported file ./benchcraft_...deb` | The file is not in the folder you are in. Run `ls *.deb`, or use Way 2. |
| `NO_PUBKEY` for Yarn or another source | A different software source on your computer is out of date. It does not stop this install. |
| `uvx: command not found` | Run `export PATH="$HOME/.local/bin:$PATH"` and try that line again. |
| `destination path ... already exists` | You cloned before. Run `cd ~/benchcraft-source && git pull` and carry on from `uvx`. |

To remove the app: `sudo apt remove benchcraft`. Your benches and sites stay.

## Update an installed app

Pushing to GitHub does not update installed copies. Close BenchCraft, then either install the new `.deb`
you were given (Way 1), or build it again:

```bash
cd ~/benchcraft-source && git pull
export PATH="$HOME/.local/bin:$PWD/.node/bin:$PATH"
packaging/build-deb.sh
sudo apt install -y ./dist/benchcraft_*_amd64.deb
```

`dpkg-query -W benchcraft` shows the installed version. Benches, sites, databases, backups and settings stay.

**For the person making a release:** raise `VERSION` in `packaging/build-deb.sh` first.

## What else it does

- **Dashboard, Infrastructure:** live load, history, bench health and a map of benches, sites and databases.
- **Performance:** shows what uses memory; you choose what to close or stop, and confirm it.
- **Backups:** one queue in your crontab instead of many jobs, with a keep rule, a second copy and a restore test.
  Nothing changes until you save a schedule, and the earlier crontab is saved first.
- **Benches, Sites:** start and stop benches, remove a bench or drop one site, with a progress bar.
- **New site:** add a site to an existing bench, empty or restored from a backup, with its files.
- **Backup files:** finds the backups on this computer; you choose which to restore or delete.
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
- Restore passed on versions 15 and 16 in a clean container; other versions are not tested. A restored copy has scheduled jobs and email off unless you turn that off.
- Deleting backup files is permanent.
- Cleanup deletes files permanently; read what you select.
- The backup queue also deletes old backup files beyond the numbers you choose to keep.
- Force close in Performance loses unsaved work.
- Dropping a database saves a backup in `~/benchcraft-backups` first. Removing a bench or dropping a site does too, unless you choose no backup. App code is not backed up.

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
