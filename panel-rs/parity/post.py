"""Ask Handler and the buffered Rust reader the same POST, without a socket."""
from io import BytesIO
from types import SimpleNamespace
import unittest

from reads import panel, probe

HOST = '127.0.0.1:99'
ORIGIN = 'http://' + HOST
TOKEN = 'secret'


def request(body=b'{}', path='/look', **change):
    fields = {'Host': HOST, 'Origin': ORIGIN, panel.SECRET: TOKEN,
              'Content-Type': 'application/json', 'Content-Length': str(len(body))}
    fields.update(change)
    headers = ''.join(f'{key}: {value}\r\n' for key, values in fields.items()
                      for value in (values if isinstance(values, list) else [values]) if value is not None)
    return f'POST {path} HTTP/1.1\r\n{headers}\r\n'.encode('latin1') + body


def python(raw):
    handler = object.__new__(panel.Handler)
    handler.connection = object()
    echo = SimpleNamespace(answer=lambda asked: (200, asked))
    handler.server = SimpleNamespace(address=HOST, secret=TOKEN, arriving={}, looks=echo, actions=echo)
    handler.rfile = BytesIO(raw)
    handler.raw_requestline = handler.rfile.readline()
    sent = []
    handler._send = sent.append
    handler._said = lambda code, said: sent.append(said)
    assert handler.parse_request()
    handler.do_POST()
    return sent.pop()


class PostTests(unittest.TestCase):
    def compare(self, raw):
        self.assertEqual(probe('post', raw=raw.decode('latin1')), python(raw), raw[:300])

    def test_authentication_and_path(self):
        for name, good in [('Origin', ORIGIN), ('Host', HOST), (panel.SECRET, TOKEN)]:
            for bad in [None, '', 'null', good + '/', good.upper(), 'ñ', [good, 'evil']]:
                if name == panel.SECRET and isinstance(bad, list) or bad == good:
                    continue
                self.compare(request(**{name: bad, 'Content-Type': None}))
        for path in ['/look/', '/LOOK', '/look?q=x', 'http://example.org/look', '/act']:
            self.compare(request(path=path, Origin=None))
        # Ambiguous credentials are always rejected, including a valid first token.
        self.assertEqual(probe('post', raw=request(**{panel.SECRET: [TOKEN, 'bad']}).decode()), 403)

    def test_type_and_length_before_reading(self):
        for kind in [None, '', 'application/jsonp', 'text/plain', 'application/json ', 'Application/JSON; charset=utf-8',
                     'application/json \t;CHARSET="UTF-8"', 'application/json; charset=latin1', ['application/json'] * 2]:
            self.compare(request(**{'Content-Type': kind}))
        for size in [None, '', '-1', '+2', '2 ', '2,2', '000000002', '0000000002', ['2', '2'], '65537', '9' * 5000]:
            self.compare(request(**{'Content-Length': size}))
        for how in ['', 'identity', 'chunked']:
            self.compare(request(**{'Transfer-Encoding': how}))

    def test_buffered_body(self):
        for body in [b'', b'{', b'[]', b'null', b'{}{}', b'{"a":"\xff"}', b'\xef\xbb\xbf{}', '{}'.encode('utf-16'),
                     b'[' * 60000, b'{"a":' * 1050, b' ' * 65534 + b'{}', '{"a":1,"a":"ñ"}'.encode()]:
            self.compare(request(body))
        self.compare(request(**{'Content-Length': 3}))
        self.compare(request(b'{}extra', **{'Content-Length': 2}))


if __name__ == '__main__':
    unittest.main()
