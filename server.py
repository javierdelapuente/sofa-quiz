"""Sofa Play LAN prototype. HTTP polling views; the server decides the game outcome."""
import argparse
import base64
import io
import json
import re
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import qrcode

QUESTIONS = {
    'es': ('¿Cuál es el planeta rojo?', ['Venus', 'Marte', 'Júpiter', 'Saturno']),
    'en': ('Which planet is known as the Red Planet?', ['Venus', 'Mars', 'Jupiter', 'Saturn']),
}
ROOMS = {}
LOCK = threading.Lock()
COLORS = {'es': ['Rojo', 'Azul', 'Amarillo', 'Verde'], 'en': ['Red', 'Blue', 'Yellow', 'Green']}


def dispatch(path, data, origin, now):
    if path == '/create':
        for code, old in list(ROOMS.items()):
            if now - old['seen'] > 7200:
                del ROOMS[code]
        if len(ROOMS) >= 24:
            raise ValueError('room_limit')
        lang, mode = data['lang'], data['mode']
        if lang not in QUESTIONS or mode not in ('quiz', 'reaction', 'color'):
            raise ValueError('invalid_game')
        while True:
            code = ''.join(secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZ23456789') for _ in range(5))
            if code not in ROOMS:
                break
        url = f'{origin}/?room={code}'
        buf = io.BytesIO()
        qrcode.make(url).save(buf, format='PNG')
        host = secrets.token_urlsafe(24)
        ROOMS[code] = dict(lang=lang, mode=mode, players={}, phase='lobby',
                           winner=None, host=host, opens=0, seen=now, round=0,
                           result=None, barred=set(), target=None)
        return dict(room=code, host=host, url=url, qr=base64.b64encode(buf.getvalue()).decode())
    room = ROOMS[data['room']]
    room['seen'] = now
    players = room['players']
    if room['phase'] == 'wait' and now >= room['opens']:
        room['phase'] = 'open'
    token = data.get('token')
    if path == '/join':
        name = data['name'].strip()
        if not name or len(name) > 24 or len(players) >= 12:
            raise ValueError('invalid_name_or_room_full')
        token = secrets.token_urlsafe(24)
        players[token] = dict(name=name, score=0)
        return dict(token=token)
    if path == '/start':
        if not isinstance(token, str) or not secrets.compare_digest(room['host'], token):
            raise ValueError('not_host')
        if len(players) < 2 or room['phase'] not in ('lobby', 'done'):
            raise ValueError('not_ready')
        room.update(winner=None, result=None, barred=set(), round=room['round'] + 1)
        if room['mode'] == 'reaction':
            room.update(phase='wait', opens=now + 1.8 + secrets.randbelow(2400) / 1000)
        elif room['mode'] == 'color':
            room.update(phase='open', target=secrets.randbelow(4))
        else:
            room['phase'] = 'open'
    elif path in ('/buzz', '/answer'):
        if token not in players or data.get('round') != room['round']:
            raise ValueError('invalid_action')
        if path == '/buzz' and room['phase'] == 'wait':
            room['barred'].add(token)
            if len(room['barred']) == len(players):
                room.update(phase='done', result='early')
        if path == '/buzz' and room['phase'] == 'open' and room['mode'] != 'color' and token not in room['barred']:
            room['winner'] = token
            if room['mode'] == 'reaction':
                players[token]['score'] += 1
                room.update(phase='done', result='win')
            else:
                room['phase'] = 'answer'
        if path == '/answer' and room['phase'] == 'answer' and token == room['winner']:
            if type(data.get('choice')) is not int or data['choice'] not in range(4):
                raise ValueError('invalid_choice')
            correct = data['choice'] == 1
            players[token]['score'] += int(correct)
            room.update(phase='done', result='win' if correct else 'wrong')
        if path == '/answer' and room['phase'] == 'open' and room['mode'] == 'color' and token not in room['barred']:
            if type(data.get('choice')) is not int or data['choice'] not in range(4):
                raise ValueError('invalid_choice')
            if data['choice'] == room['target']:
                players[token]['score'] += 1
                room.update(phase='done', winner=token, result='win')
            else:
                room['barred'].add(token)
                if len(room['barred']) == len(players):
                    room.update(phase='done', result='wrong')
    elif path != '/state':
        raise ValueError('unknown_route')
    question, answers = QUESTIONS[room['lang']]
    is_host = isinstance(token, str) and secrets.compare_digest(room['host'], token)
    if room['mode'] == 'color':
        question = '¡Elige el color de la tele!' if room['lang'] == 'es' else 'Match the color on the TV!'
        answers = COLORS[room['lang']]
    winner = room['winner']
    return dict(lang=room['lang'], mode=room['mode'], phase=room['phase'],
                players=[p.copy() for p in players.values()], winner=players[winner]['name'] if winner else None,
                color=room['target'] if is_host and room['mode'] == 'color' else None,
                mine=winner is not None and winner == token, barred=token in room['barred'],
                question=question, answers=answers, result=room['result'], round=room['round'])


def handler(origin):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def reply(self, body, status=200, kind='application/json; charset=utf-8'):
            self.send_response(status)
            self.send_header('Content-Type', kind)
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Permissions-Policy', 'screen-wake-lock=(self)')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path.split('?')[0] != '/':
                return self.reply(b'Not found', 404, 'text/plain')
            self.reply(Path(__file__).with_name('controller.html').read_bytes(), kind='text/html; charset=utf-8')

        def do_POST(self):
            self.connection.settimeout(4)
            try:
                length = int(self.headers.get('Content-Length', 0))
                if not 0 < length <= 2048 or self.headers.get_content_type() != 'application/json':
                    raise ValueError('invalid_request')
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict) or any(type(v) not in (str, int) for v in body.values()):
                    raise ValueError('invalid_request')
                with LOCK:
                    response = dispatch(self.path, body, origin, time.monotonic())
                self.reply(json.dumps(response, ensure_ascii=False).encode())
            except (ValueError, KeyError, TypeError, TimeoutError, AttributeError) as exc:
                msg = exc.args[0] if isinstance(exc, ValueError) and exc.args else ''
                err = msg if isinstance(msg, str) and re.fullmatch('[a-z_]+', msg) else 'invalid_request'
                self.reply(json.dumps({'error': err}).encode(), 400)
    return Handler


if __name__ == '__main__':
    args = argparse.ArgumentParser()
    args.add_argument('--bind', default='127.0.0.1')
    args.add_argument('--port', type=int, default=8765)
    args.add_argument('--origin', default='http://127.0.0.1:8765')
    opts = args.parse_args()
    print(f'Sofa Play: {opts.origin}', flush=True)
    ThreadingHTTPServer((opts.bind, opts.port), handler(opts.origin)).serve_forever()
