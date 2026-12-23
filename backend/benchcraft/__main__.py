import argparse
import socket
import threading
import time

import uvicorn

from . import monitor, runner
from .api import DIST, create_app


def main():
    parser = argparse.ArgumentParser(prog="benchcraft")
    parser.add_argument("--browser", action="store_true", help="serve only and print the address")
    args = parser.parse_args()
    if not DIST.is_dir():
        raise SystemExit("Screens are not built. Run ./run.sh instead.")

    app = create_app()
    monitor.start()
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen()  # so the address works as soon as it is printed
    url = f"http://127.0.0.1:{sock.getsockname()[1]}/#token={app.state.token}"
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))

    if args.browser:
        print(url, flush=True)
        try:
            server.run(sockets=[sock])
        finally:
            runner.stop_all()
        return

    import webview
    from gi.repository import GLib

    # The desktop matches the window to its menu entry, and so its icon, by this name.
    GLib.set_prgname("benchcraft")

    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    while not server.started:
        if not thread.is_alive():
            raise SystemExit("The local server did not start.")
        time.sleep(0.05)
    webview.create_window("BenchCraft", url, width=1180, height=780, min_size=(900, 620), confirm_close=True,
                          localization={"global.quitConfirmation": "Close BenchCraft? A running installation and benches started here will stop."})
    webview.start(gui="gtk")
    for job in (app.state.job, app.state.restore):
        if job:
            job.cancel()
    runner.stop_all()
    server.should_exit = True


if __name__ == "__main__":
    main()
