"""Serve the UI locally, with clean page addresses.

    python3 tools/serve_ui.py [--port 5173]

/         landing page (ui/index.html)
/chat     the chatbot (ui/chat.html); /chat/, /chat.html and /app.html redirect here
/study    Study 2 session runner (ui/study.html)
/annotate Study 1 annotation tool (ui/annotate.html)

Everything else is served from ui/ as static files. Local only: binds to 127.0.0.1.
"""

import argparse
import http.server
from functools import partial
from pathlib import Path

UI = Path(__file__).resolve().parent.parent / "ui"

ROUTES = {"/chat": "/chat.html", "/study": "/study.html", "/annotate": "/annotate.html"}
REDIRECTS = {
    "/chat/": "/chat",
    "/chat.html": "/chat",
    "/app.html": "/chat",
    "/study/": "/study",
    "/annotate/": "/annotate",
}


class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self) -> None:
        self._route()
        super().do_GET()

    def do_HEAD(self) -> None:
        self._route()
        super().do_HEAD()

    def _route(self) -> None:
        path, sep, query = self.path.partition("?")
        if path in REDIRECTS:
            self.path = REDIRECTS[path] + sep + query
            self.send_response(301)
            self.send_header("Location", self.path)
            self.end_headers()
            self.path = "/__redirected__"
            return
        if path in ROUTES:
            self.path = ROUTES[path] + sep + query

    def send_head(self):  # type: ignore[override]
        if self.path == "/__redirected__":
            return None
        return super().send_head()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=5173)
    args = parser.parse_args()
    handler = partial(Handler, directory=str(UI))
    with http.server.ThreadingHTTPServer(("127.0.0.1", args.port), handler) as server:
        print(f"UI on http://localhost:{args.port}  (chatbot: http://localhost:{args.port}/chat)")
        server.serve_forever()


if __name__ == "__main__":
    main()
