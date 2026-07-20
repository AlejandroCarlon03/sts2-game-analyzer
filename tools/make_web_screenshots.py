"""Capture docs/screenshots/web-*.png from the Streamlit dashboard.

Starts the dashboard on a free port, drives it by URL, redacts the Steam ID,
captures each page and shuts the server down again. Run:

    python tools/make_web_screenshots.py

Rendering uses QtWebEngine, which already ships inside PySide6 -- the desktop
app is a PySide6 app, so this needs no browser automation stack on top. (The
PyInstaller spec excludes QtWebEngine from the shipped executable; it is a
build-time tool only, and the desktop app never touches it.)

Pages are selected through the ``?page=`` query parameter the dashboard keeps
in sync with its page picker, rather than by synthesising clicks on a widget
whose DOM Streamlit is free to restructure.
"""

from __future__ import annotations

import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "web" / "streamlit_app.py"
OUT = ROOT / "docs" / "screenshots"

PAGES = ["Overview", "Characters", "Runs", "Cards", "Trends", "Deaths"]
VIEWPORT = (1500, 1180)

# Streamlit renders progressively and Plotly animates in; these waits are
# deliberately generous because a short capture yields half-drawn charts.
SETTLE_FIRST_LOAD = 9.0
SETTLE_PER_PAGE = 5.5

# Replaces the Steam ID and absolute save path wherever they appear in the DOM.
# The images go into the README of a public repository.
REDACT_JS = r"""
(function () {
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let node, count = 0;
  while ((node = walker.nextNode())) {
    const value = node.nodeValue || "";
    if (/7656119\d{10}/.test(value) || /AppData\\Roaming/.test(value)) {
      node.nodeValue = value
        .replace(/7656119\d{10}/g, "<steam-id>")
        .replace(/C:\\Users\\[^\\]+\\AppData\\Roaming/g, "%APPDATA%");
      count++;
    }
  }
  return count;
})();
"""

# QtWebEngine autofocuses the first control on load, which can expand a
# dropdown over the controls beneath it. Blur and dismiss so the sidebar is
# captured at rest, then scroll back to the top: Streamlit restores the
# previous scroll offset across a rerun, which otherwise cuts the page title
# and the metric row out of the shot. Streamlit scrolls an inner container
# rather than the window, so both are reset.
DISMISS_JS = r"""
(function () {
  if (document.activeElement && document.activeElement.blur) {
    document.activeElement.blur();
  }
  document.body.dispatchEvent(
    new KeyboardEvent("keydown", { key: "Escape", keyCode: 27, bubbles: true })
  );
  window.scrollTo(0, 0);
  document.querySelectorAll("*").forEach(function (el) {
    if (el.scrollTop) { el.scrollTop = 0; }
  });
  return true;
})();
"""


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def wait_for_server(url: str, timeout: float = 90.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                if response.status == 200:
                    return True
        except (urllib.error.URLError, OSError):
            time.sleep(0.5)
    return False


def main() -> int:
    if not APP.is_file():
        print(f"Dashboard not found at {APP}", file=sys.stderr)
        return 1

    OUT.mkdir(parents=True, exist_ok=True)
    port = free_port()
    base = f"http://localhost:{port}"

    server = subprocess.Popen(
        [
            sys.executable, "-m", "streamlit", "run", str(APP),
            "--server.headless", "true",
            "--server.port", str(port),
            "--browser.gatherUsageStats", "false",
        ],
        cwd=str(ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        print(f"Starting dashboard on {base} ...")
        if not wait_for_server(base):
            print("Dashboard did not come up in time.", file=sys.stderr)
            return 1

        # Imported here so a failure to start the server reports plainly rather
        # than after Qt has already initialised a GPU context.
        from PySide6.QtCore import QEventLoop, QTimer, QUrl
        from PySide6.QtWidgets import QApplication

        from sts2.ui import theme  # noqa: F401  (ensures src/ is importable)

        try:
            from PySide6.QtWebEngineWidgets import QWebEngineView
        except ImportError:
            print(
                "QtWebEngine is unavailable. Install the PySide6 addons "
                "(pip install PySide6) and retry.",
                file=sys.stderr,
            )
            return 1

        # Held for the duration: letting the QApplication wrapper be collected
        # tears down the Qt application underneath the view.
        _app = QApplication.instance() or QApplication(sys.argv)
        view = QWebEngineView()
        view.resize(*VIEWPORT)
        view.show()

        def settle(seconds: float) -> None:
            loop = QEventLoop()
            QTimer.singleShot(int(seconds * 1000), loop.quit)
            loop.exec()

        def run_js(script: str) -> None:
            view.page().runJavaScript(script)
            settle(0.4)

        written = 0
        for index, name in enumerate(PAGES):
            view.load(QUrl(f"{base}/?page={name}"))
            settle(SETTLE_FIRST_LOAD if index == 0 else SETTLE_PER_PAGE)
            run_js(DISMISS_JS)
            run_js(REDACT_JS)
            settle(0.6)

            target = OUT / f"web-{name.lower()}.png"
            if view.grab().save(str(target)):
                print(f"  {target.relative_to(ROOT)}")
                written += 1
            else:
                print(f"  FAILED to write {target}", file=sys.stderr)

        view.close()
        print(f"\nWrote {written}/{len(PAGES)} screenshot(s).")
        return 0 if written == len(PAGES) else 1

    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
        print("Dashboard stopped.")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "src"))
    raise SystemExit(main())
