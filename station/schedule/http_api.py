import argparse
import json
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from station.contract import StationError
from station.schedule.service import StationService


MAX_BODY = 4 * 1024 * 1024


def _json_object(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError('duplicate JSON property')
        result[name] = value
    return result


def _invalid_constant(value):
    raise ValueError(f'unsupported JSON value {value}')


class StationRequestHandler(BaseHTTPRequestHandler):
    def _parse(self):
        prefix = '/v1/'
        if not self.path.startswith(prefix) or '/' in self.path[len(prefix):]:
            raise StationError('unknown_operation', 'use the /v1/ operation path', 404)
        raw_size = self.headers.get('Content-Length', '')
        try:
            size = int(raw_size)
        except ValueError:
            raise StationError('invalid_json', 'a JSON request length is required') from None
        if size <= 0 or self.headers.get('Transfer-Encoding'):
            raise StationError('invalid_json', 'expected a nonempty fixed-length JSON body')
        if size > MAX_BODY:
            raise StationError('body_too_large', 'request exceeds 4 MiB', 413)
        body = self.rfile.read(size)
        try:
            if len(body) != size:
                raise ValueError('incomplete body')
            data = json.loads(body.decode('utf-8'), object_pairs_hook=_json_object,
                              parse_constant=_invalid_constant)
        except (ValueError, RecursionError):
            raise StationError('invalid_json', 'expected a UTF-8 JSON body') from None
        return self.path[len(prefix):], data

    def run_operation(self, operation, payload):
        return self.server.station.execute(operation, payload)

    def _send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode('utf-8')
        try:
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True

    def do_GET(self):
        if self.path == '/health':
            self._send_json(200, {'ready': True})
            return
        error = StationError('unknown_operation', 'use the /v1/ operation path', 404)
        self._send_json(error.status, error.to_dict())

    def do_POST(self):
        try:
            operation, payload = self._parse()
            result = self.run_operation(operation, payload)
        except StationError as error:
            self._send_json(error.status, error.to_dict())
        except sqlite3.Error as error:
            self.log_error('database operation failed: %s', error)
            failure = StationError('storage_error', 'database operation failed', 500)
            self._send_json(failure.status, failure.to_dict())
        else:
            if result is not None:
                self._send_json(200, result)


def serve(database, host='127.0.0.1', port=8765, *, handler_class=StationRequestHandler):
    service = StationService(database)
    service.initialize()
    server = ThreadingHTTPServer((host, port), handler_class)
    server.station = service
    return server


def main():
    parser = argparse.ArgumentParser(description='青桥社区电台播出服务')
    parser.add_argument('--db', required=True, help='SQLite database path')
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', default=8765, type=int)
    options = parser.parse_args()
    with serve(options.db, options.host, options.port) as server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


if __name__ == '__main__':
    main()
