import argparse
import os
import socket
import threading
import webbrowser


def main():
    ap = argparse.ArgumentParser(prog="tablelift", description="Pull tables out of PDFs, on your own computer.")
    ap.add_argument("pdf", nargs="?", help="PDF to open at start")
    ap.add_argument("--port", type=int, default=0, help="port to use (default: any free one)")
    ap.add_argument("--no-browser", action="store_true", help="don't open the browser")
    a = ap.parse_args()
    from waitress import serve

    from . import server
    if a.pdf:
        try:
            with open(a.pdf, "rb") as f:
                server.add(f.read(), os.path.basename(a.pdf))
        except server.NeedsPassword:
            print("That PDF has a password. Open it from the app instead.")
        except (OSError, ValueError) as e:
            ap.error(str(e))
    s = socket.socket()
    s.bind(("127.0.0.1", a.port))
    url = f"http://127.0.0.1:{s.getsockname()[1]}/"
    print(f"Tablelift is running at {url}\nPress Ctrl+C to stop.", flush=True)
    if not a.no_browser:
        threading.Timer(0.5, webbrowser.open, [url]).start()
    s.listen(64)
    serve(server.app, sockets=[s], threads=6)


if __name__ == "__main__":
    main()
