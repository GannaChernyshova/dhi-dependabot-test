import json
import os
import platform
from http.server import BaseHTTPRequestHandler, HTTPServer

port = int(os.environ.get("PORT", "3000"))
base_image = os.environ.get("BASE_IMAGE", "unknown base image")
python_version = platform.python_version()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps(
            {"status": "ok", "baseImage": base_image, "python": python_version}
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    print(f"Running on {base_image} (python {python_version}), listening on {port}", flush=True)
    HTTPServer(("0.0.0.0", port), Handler).serve_forever()
