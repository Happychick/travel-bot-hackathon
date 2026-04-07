"""One-shot Auth0 Authorization Code flow → prints refresh_token.

Run this once. It opens your browser, you log in (Google), the script
catches the callback, exchanges the code for tokens, and prints the
refresh token. Paste that into AUTH0_ADMIN_REFRESH_TOKEN in .env.

Usage:
    set -a && source .env && set +a
    .venv/bin/python scripts/get_auth0_refresh_token.py
"""

from __future__ import annotations

import http.server
import os
import secrets
import sys
import threading
import urllib.parse
import webbrowser

import httpx

DOMAIN = os.environ["AUTH0_DOMAIN"]
CLIENT_ID = os.environ["AUTH0_CLIENT_ID"]
CLIENT_SECRET = os.environ["AUTH0_CLIENT_SECRET"]
REDIRECT_URI = "http://localhost:8000/auth/callback"
PORT = 8000

# Token Vault scopes — these match what's in main.py auth0_config
SCOPE = (
    "openid profile email offline_access "
    "create:me:connected_accounts read:me:connected_accounts"
)
AUDIENCE = f"https://{DOMAIN}/me/"

state = secrets.token_urlsafe(16)
received: dict[str, str] = {}


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass  # silence noisy default logging

    def do_GET(self):  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path != "/auth/callback":
            self.send_response(404)
            self.end_headers()
            return

        params = urllib.parse.parse_qs(parsed.query)
        if "error" in params:
            received["error"] = params.get("error_description", params["error"])[0]
            body = f"Auth0 error: {received['error']}"
        elif "code" not in params:
            received["error"] = "no code in callback"
            body = "Missing ?code in callback"
        elif params.get("state", [""])[0] != state:
            received["error"] = "state mismatch"
            body = "State mismatch — possible CSRF, abort"
        else:
            received["code"] = params["code"][0]
            body = (
                "<html><body style='font-family:system-ui;padding:2rem'>"
                "<h2>Got it. You can close this tab and return to the terminal.</h2>"
                "</body></html>"
            )

        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(body.encode())


def main() -> int:
    server = http.server.HTTPServer(("127.0.0.1", PORT), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    auth_url = (
        f"https://{DOMAIN}/authorize?"
        + urllib.parse.urlencode({
            "response_type": "code",
            "client_id": CLIENT_ID,
            "redirect_uri": REDIRECT_URI,
            "scope": SCOPE,
            "audience": AUDIENCE,
            "state": state,
            "prompt": "consent",  # force refresh_token issue
        })
    )

    # Write URL to a file so the user can `open` it from a shell
    # (avoids any copy-paste mangling).
    url_file = "/tmp/auth0_url.txt"
    with open(url_file, "w") as f:
        f.write(auth_url + "\n")

    print("URL written to:", url_file)
    print("\nOpen it with:")
    print(f"    open {url_file}     # opens in default browser")
    print("or:")
    print(f"    open -a Safari $(cat {url_file})")
    print("\nAttempting auto-open now...")
    try:
        webbrowser.open(auth_url)
        print("(browser launched)")
    except Exception as e:
        print(f"(couldn't auto-open: {e})")

    print("\nWaiting up to 10 minutes for the Auth0 callback...")

    # Wait for callback (max 10 minutes)
    import time
    deadline = time.time() + 600
    while not received and time.time() < deadline:
        time.sleep(0.2)

    server.shutdown()

    if "error" in received:
        print(f"\nERROR: {received['error']}")
        return 1
    if "code" not in received:
        print("\nERROR: timed out waiting for callback")
        return 1

    print("\nGot authorization code, exchanging for tokens...")
    resp = httpx.post(
        f"https://{DOMAIN}/oauth/token",
        data={
            "grant_type": "authorization_code",
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "code": received["code"],
            "redirect_uri": REDIRECT_URI,
        },
    )

    if resp.status_code != 200:
        print(f"\nERROR exchanging code: {resp.status_code}")
        print(resp.text)
        return 1

    tokens = resp.json()
    refresh_token = tokens.get("refresh_token")

    if not refresh_token:
        print("\nERROR: no refresh_token in response. Response was:")
        print(tokens)
        print("\nMake sure offline_access scope is enabled in your Auth0 application.")
        return 1

    print("\n" + "=" * 60)
    print("SUCCESS — refresh token below. Paste into .env as:")
    print("AUTH0_ADMIN_REFRESH_TOKEN=" + refresh_token)
    print("=" * 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
