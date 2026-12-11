import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from trimcab.studio.actions import ACTIONS, run
from trimcab.values import Absent, Fault, json_text

BODY_LIMIT = 220_000


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise Fault(f"duplicate field {key}")
        result[key] = value
    return result


def invalid_token(token):
    raise Fault(f"invalid JSON literal {token}")


def request_data(data):
    if len(data) > BODY_LIMIT:
        raise Fault("request exceeds size limit")
    try:
        return json.loads(data, object_pairs_hook=unique_object, parse_constant=invalid_token)
    except (ValueError, UnicodeError, RecursionError) as exc:
        if isinstance(exc, Fault):
            raise
        raise Fault("invalid JSON request") from exc


def handler_for(journal):
    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, payload):
            data = (json_text(payload) + "\n").encode("ascii")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=ascii")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/healthz":
                self.reply(HTTPStatus.OK, {"status": "ready", "service": "trimcab"})
            elif self.path == "/actions":
                self.reply(HTTPStatus.OK, sorted(ACTIONS))
            else:
                self.reply(HTTPStatus.NOT_FOUND, {"error": "route not found"})

        def do_POST(self):
            route = self.path.removeprefix("/action/")
            if not self.path.startswith("/action/") or route not in ACTIONS:
                self.reply(HTTPStatus.NOT_FOUND, {"error": "route not found"})
                return
            raw_count = self.headers.get("Content-Length", "")
            if not raw_count.isascii() or not raw_count.isdigit() or len(raw_count) > 8:
                self.reply(HTTPStatus.BAD_REQUEST, {"error": "invalid content length"})
                return
            count = int(raw_count)
            if count > BODY_LIMIT:
                self.reply(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "request exceeds size limit"})
                return
            try:
                result = run(journal, route, request_data(self.rfile.read(count)))
            except Absent as exc:
                self.reply(HTTPStatus.NOT_FOUND, {"error": str(exc)})
            except Fault as exc:
                self.reply(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            else:
                self.reply(HTTPStatus.OK, result)

    return Handler


class DeskHTTP(ThreadingHTTPServer):
    daemon_threads = True

    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(12)
        return connection, address


def server(journal, host, port):
    with journal.snapshot():
        pass
    return DeskHTTP((host, port), handler_for(journal))
