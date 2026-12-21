import concurrent.futures
import json
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

from server import ROOMS, handler


class GameTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), handler('https://example.test'))
        cls.url = f'http://127.0.0.1:{cls.server.server_port}'
        cls.thread = threading.Thread(target=cls.server.serve_forever)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def api(self, path, **body):
        req = urllib.request.Request(self.url + path, json.dumps(body).encode(),
                                     {'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=3) as response:
            return json.load(response)

    def create(self, language, mode):
        room = self.api('/create', lang=language, mode=mode)
        self.assertIn('?room=', room['url'])
        key = room['room']
        a, b = [self.api('/join', room=key, name=name)['token'] for name in ('Ana', 'Tom')]
        state = self.api('/start', room=key, token=room['host'])
        return key, a, b, state

    def test_quiz_both_languages(self):
        for lang, phrase, answer in [('es', 'planeta rojo', 'Marte'), ('en', 'Red Planet', 'Mars')]:
            with self.subTest(lang=lang):
                room, a, b, state = self.create(lang, 'quiz')
                self.assertIn(phrase, state['question'])
                self.assertEqual(state['answers'][1], answer)
                n = state['round']
                with concurrent.futures.ThreadPoolExecutor(2) as pool:
                    results = list(pool.map(lambda token: self.api('/buzz', room=room, token=token, round=n), (a, b)))
                self.assertEqual(sum(r['mine'] for r in results), 1)
                winner = a if results[0]['mine'] else b
                for _ in range(2):
                    state = self.api('/answer', room=room, token=winner, round=n, choice=1)
                self.assertEqual(state['phase'], 'done')
                self.assertEqual(sum(p['score'] for p in state['players']), 1)
                self.assertEqual(self.api('/state', room=room, token=winner)['winner'], state['winner'])

    def test_reaction_false_start_and_one_point(self):
        room, a, b, state = self.create('es', 'reaction')
        n = state['round']
        self.assertEqual(state['phase'], 'wait')
        self.assertTrue(self.api('/buzz', room=room, token=a, round=n)['barred'])
        ROOMS[room]['opens'] = 0
        self.assertEqual(self.api('/buzz', room=room, token=a, round=n)['phase'], 'open')
        for _ in range(2):
            state = self.api('/buzz', room=room, token=b, round=n)
        self.assertEqual(state['winner'], 'Tom')
        self.assertEqual([p['score'] for p in state['players']], [0, 1])

    def test_host_token_required(self):
        room = self.api('/create', lang='en', mode='reaction')['room']
        with self.assertRaises(urllib.error.HTTPError) as err:
            self.api('/start', room=room, token='bad')
        self.assertEqual(err.exception.code, 400)
        err.exception.close()

    def test_color_host_only_cue_and_one_score(self):
        for language, blue in [('es', 'Azul'), ('en', 'Blue')]:
            with self.subTest(language=language):
                room, a, b, host = self.create(language, 'color')
                n, target = host['round'], host['color']
                self.assertEqual(host['answers'][1], blue)
                self.assertIn(target, range(4))
                self.assertIsNone(self.api('/state', room=room, token=a)['color'])
                bad = self.api('/answer', room=room, token=a, round=n, choice=(target+1)%4)
                self.assertTrue(bad['barred'])
                self.assertEqual(self.api('/answer', room=room, token=a, round=n, choice=target)['phase'], 'open')
                for _ in range(2):
                    s = self.api('/answer', room=room, token=b, round=n, choice=target)
                self.assertEqual(s['winner'], 'Tom')
                self.assertEqual([p['score'] for p in s['players']], [0, 1])


if __name__ == '__main__':
    unittest.main()
