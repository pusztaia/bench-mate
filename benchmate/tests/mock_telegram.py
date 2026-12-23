"""A local stand-in for the Telegram Bot API (tests): getUpdates hands out `updates` from the requested offset,
sendMessage gives message ids from 101, every call is recorded; `fail` makes the next calls of a method fail.
`calls` holds every call (failed ones too); `delivered` only the sendMessage / editMessageText the user would
have seen, in the order they were answered (`texts()`)."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOKEN = 'TEST:TOKEN'
CHAT = 42


class MockTelegram:
    def __init__(self):
        self.updates, self.calls, self.delivered, self.fail = [], [], [], {}
        self.next_id = 100
        self.lock = threading.Lock()
        mock = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                payload = json.loads(self.rfile.read(int(self.headers.get('Content-Length') or 0)) or b'{}')
                token, method = self.path.split('/')[1][3:], self.path.rsplit('/', 1)[-1]
                status, body = mock.answer(token, method, payload, self.headers.get('User-Agent'))
                out = json.dumps(body).encode()
                self.send_response(status)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(out)))
                self.end_headers()
                self.wfile.write(out)

            def log_message(self, *args):
                pass

        self.http = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.url = f'http://127.0.0.1:{self.http.server_address[1]}'
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def answer(self, token, method, payload, agent):
        with self.lock:
            self.calls.append((method, payload, agent))
            if self.fail.get(method):
                code, desc = self.fail[method].pop(0)
                return code, {'ok': False, 'error_code': code, 'description': desc}
            if token != TOKEN:
                return 401, {'ok': False, 'error_code': 401, 'description': 'Unauthorized'}
            if method == 'getUpdates':
                self.updates = [u for u in self.updates if u['update_id'] >= (payload.get('offset') or 0)]
                batch = self.updates[:100]
            elif method == 'sendMessage':
                self.next_id += 1
                self.delivered.append((method, payload))
                return 200, {'ok': True, 'result': {'message_id': self.next_id}}
            elif method == 'getMe':
                return 200, {'ok': True, 'result': {'id': 1, 'username': 'test_bot'}}
            else:
                if method == 'editMessageText':
                    self.delivered.append((method, payload))
                return 200, {'ok': True, 'result': True}
        if not batch:
            time.sleep(0.05)  # a long poll that ends at once would spin the bot's loop
        return 200, {'ok': True, 'result': batch}

    def sent(self, method='sendMessage'):
        with self.lock:
            return [p for m, p, _ in self.calls if m == method]

    def texts(self):
        """What the user saw, in order: the texts of the successful sendMessage / editMessageText calls."""
        with self.lock:
            return [p['text'] for m, p in self.delivered]

    def close(self):
        self.http.shutdown()


def message(update_id, text, chat_id=CHAT):
    return {'update_id': update_id, 'message': {'message_id': update_id, 'chat': {'id': chat_id}, 'text': text}}


def press(update_id, data, message_id=101, chat_id=CHAT):
    return {'update_id': update_id, 'callback_query': {'id': f'cb{update_id}', 'data': data,
                                                       'message': {'message_id': message_id, 'chat': {'id': chat_id}}}}
