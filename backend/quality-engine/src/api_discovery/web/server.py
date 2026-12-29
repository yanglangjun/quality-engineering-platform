"""Dependency-free local HTTP server for the project workspace."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import re
from urllib.parse import urlparse
from api_discovery.projects import ProjectError, ProjectNotFoundError, ProjectRegistry

STATIC = Path(__file__).with_name("static")
ID_PATTERN = re.compile(r"^[0-9a-f-]{36}$")

def create_handler(registry):
    class Handler(BaseHTTPRequestHandler):
        server_version = "QEWorkspace/1.0"

        def send_json(self, status, payload):
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def error(self, status, code, message):
            self.send_json(status, {"error": {"code": code, "message": message}})

        def read_body(self):
            try:
                size = int(self.headers.get("Content-Length", "0"))
            except ValueError as exc:
                raise ProjectError("Invalid Content-Length") from exc
            if not 1 <= size <= 65536:
                raise ProjectError("Request body must be between 1 and 65536 bytes")
            try:
                value = json.loads(self.rfile.read(size))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ProjectError("Request body must be valid JSON") from exc
            if not isinstance(value, dict):
                raise ProjectError("Request body must be a JSON object")
            return value

        def do_GET(self):
            path = urlparse(self.path).path
            try:
                if path == "/api/health":
                    self.send_json(200, {"status": "ok"})
                    return
                if path == "/api/projects":
                    items = registry.list()
                    for item in items:
                        item["connection"] = registry.connection(item["id"])
                    self.send_json(200, {"projects": items})
                    return
                match = re.fullmatch(r"/api/projects/([^/]+)(?:/(connection|revisions))?", path)
                if match:
                    project_id, action = match.groups()
                    if not ID_PATTERN.fullmatch(project_id):
                        self.error(404, "not_found", "Project was not found")
                    elif action == "connection":
                        self.send_json(200, registry.connection(project_id))
                    elif action == "revisions":
                        self.send_json(200, {"revisions": registry.revisions(project_id)})
                    else:
                        item = registry.get(project_id)
                        item["connection"] = registry.connection(project_id)
                        self.send_json(200, {"project": item})
                    return
                if path in ("/", "/index.html"):
                    self.send_static()
                    return
                self.error(404, "not_found", "Resource was not found")
            except ProjectNotFoundError as exc:
                self.error(404, "not_found", str(exc))
            except ProjectError as exc:
                self.error(400, "invalid_request", str(exc))
            except Exception:
                self.error(500, "internal_error", "The server could not complete the request")

        def do_POST(self):
            if urlparse(self.path).path != "/api/projects":
                self.error(404, "not_found", "Resource was not found")
                return
            try:
                data = self.read_body()
                item = registry.register(
                    name=str(data.get("name", "")), path=str(data.get("path", "")),
                    language=str(data["language"]).strip() if data.get("language") else None,
                    framework=str(data["framework"]).strip() if data.get("framework") else None,
                    notes=str(data.get("notes", "")))
                item["connection"] = registry.connection(item["id"])
                self.send_json(201, {"project": item})
            except ProjectError as exc:
                self.error(400, "invalid_project", str(exc))
            except Exception:
                self.error(500, "internal_error", "The server could not complete the request")

        def send_static(self):
            target = (STATIC / "index.html").resolve()
            if target.parent != STATIC.resolve() or not target.is_file():
                self.error(404, "not_found", "Resource was not found")
                return
            body = target.read_bytes()
            content_type = mimetypes.guess_type(target.name)[0] or "text/html"
            self.send_response(200)
            self.send_header("Content-Type", content_type + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; connect-src 'self'")
            self.end_headers()
            self.wfile.write(body)
    return Handler

def main():
    roots = tuple(Path(p).expanduser() for p in os.environ.get("QE_ALLOWED_PROJECT_ROOTS", "").split(os.pathsep) if p.strip())
    if not roots:
        raise SystemExit("Set QE_ALLOWED_PROJECT_ROOTS to trusted absolute project directories.")
    registry = ProjectRegistry(os.environ.get("QE_PROJECT_DATABASE", ".workspace/platform/projects.sqlite3"), roots)
    host = os.environ.get("QE_HOST", "127.0.0.1")
    port = int(os.environ.get("QE_PORT", "8765"))
    server = ThreadingHTTPServer((host, port), create_handler(registry))
    print("Quality Engineering Workspace: http://{}:{}".format(host, port))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()

if __name__ == "__main__":
    main()
