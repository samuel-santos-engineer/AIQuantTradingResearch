"""Inert specification checks only. No assemblies, subprocesses, network or host probes."""
import hashlib
import re
import unittest
from pathlib import Path

HERE = Path(__file__).parent
SOURCE = (HERE / 't03_f1' / 'Program.cs').read_text(encoding='utf-8')
MIB = 1 << 20
ORDER = [('sqlite', 1), ('csv', 1), ('sqlite', 2), ('csv', 2)]


def digest(data):
    return hashlib.sha256(data).hexdigest().upper()


def require(condition):
    if not condition:
        raise ValueError('unverified')


def challenge(hello, frame, tickets, challenges):
    """The independent controller must atomically enforce single use across restarts."""
    request = hello.decode('ascii').split(' ')
    require(len(request) == 8 and request[0] == 'T03F1/1')
    ticket = request[1]
    require(re.fullmatch('[A-F0-9]{64}', ticket) and int(ticket, 16))
    fields = frame.split(' ')
    require(len(frame) <= 1024 and len(fields) == len(set(fields)) == 10)
    require(all(re.fullmatch('[A-F0-9]{64}', x) and int(x, 16) for x in fields))
    require(fields[0] == digest(hello) and ticket not in tickets and fields[1] not in challenges)
    tickets.add(ticket)
    challenges.add(fields[1])
    return fields


def accept_pair(wire, pin, expected, now):
    require(0 < len(wire) <= 16*MIB)
    header, payload = wire.split(b'\n', 1)
    require(len(header) <= 512 and pin == digest(header))
    version, backend, revision, issued, expiry, size, checksum = header.decode('ascii').split('|')
    require(version == 'T03/1' and (backend, int(revision)) == expected)
    require(issued <= now < expiry and now[:10] == issued[:10])
    require(size == str(len(payload)) and checksum == digest(payload))


def number(s, low, high):
    require(re.fullmatch('0|[1-9][0-9]{0,9}', s) and low <= int(s) <= high)
    return int(s)


def receipt(data, ids, *, corroborated=False):
    require(len(data) <= 1024 and all(32 <= b <= 126 for b in data))
    fields = data.decode('ascii').split(' ')
    require(len(fields) == 11 and fields[:3] == ['OBSERVED/1', *ids])
    for name, (backend, revision) in zip(fields[3:7], ORDER, strict=True):
        kind, rev, pid, size, external, relay, startup, query = name.split(':')
        require((kind, rev) == (backend, str(revision)))
        number(pid, 1, 2**31-1)
        number(size, 1, 16*MIB)
        elapsed = number(relay, 0, 10000)
        number(external, 0, elapsed)
        number(startup, elapsed, 30000)
        number(query, 0, 2000)
    for field, limit in zip(fields[7:], [59999999, 256*MIB, 64*MIB, 464999], strict=True):
        number(field, 1, limit)
    # An observation cannot itself establish external evidence or rollback.
    require(corroborated)


class Protocol(unittest.TestCase):
    def test_unchanged_source_and_disjoint_image(self):
        for name, expected in [('Program.cs', '857bd020bd55a3a69a16d10cb0388e890cf1acfa'),
                               ('T03FullPair.csproj', 'c48206be1071c07087e5c5a072cb6c519c81eaca')]:
            raw = (HERE / 't03_full_pair' / name).read_bytes()
            self.assertEqual(hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest(), expected)
        recipe = (HERE / 't03_f1' / 'Dockerfile').read_text(encoding='utf-8')
        self.assertIn('USER 1654:1654', recipe)
        self.assertIn('aspnet@sha256:', recipe)
        self.assertNotRegex(recipe, r'(?m)^(RUN|ADD|EXPOSE|ENV .*KEY)|Tests|Worker|\*')
        self.assertIn('info.Environment.Clear()', SOURCE)
        self.assertIn('k.Listen(IPAddress.Loopback, 0', SOURCE)
        self.assertIn('AllowAutoRedirect = false, UseProxy = false', SOURCE)
        self.assertIn('errors == SslPolicyErrors.None', SOURCE)
        self.assertIn('!controller.Address.Equals(origin.Address)', SOURCE)
        self.assertIn('Check(requests == 64', SOURCE)
        self.assertEqual(2 + 6 + 4 + 2*(2*11+2) + 2*2, 64)

    def test_challenge_binding(self):
        first, second = digest(b'ticket A'), digest(b'ticket B')
        tickets, challenges = set(), set()

        def exchange(ticket, process, nonce):
            hello = f'T03F1/1 {ticket} {digest(process)} 123 456 ' + ' '.join([digest(b'image')] * 3)
            request = hello.encode('ascii')
            values = [digest(request), digest(nonce)] + [digest(bytes([i])) for i in range(8)]
            return request, ' '.join(values)

        hello, frame = exchange(first, b'process A', b'challenge A')
        self.assertEqual(challenge(hello, frame, tickets, challenges), frame.split())
        with self.assertRaises(ValueError):
            challenge(hello, frame, tickets, challenges)
        # New process nonce, matching echo and fresh controller challenge cannot redeem A again.
        with self.assertRaises(ValueError):
            challenge(*exchange(first, b'process B', b'challenge B'), tickets, challenges)
        with self.assertRaises(ValueError):
            challenge(*exchange(second, b'process B', b'challenge A'), tickets, challenges)
        self.assertEqual(tickets, {first})
        self.assertEqual(challenges, {digest(b'challenge A')})
        other, reply = exchange(second, b'process B', b'challenge B')
        fields = reply.split()
        for invalid in [frame, reply[:-1], reply.replace(fields[4], fields[3]), reply+' extra']:
            with self.assertRaises(ValueError):
                challenge(other, invalid, set(), set())
        self.assertEqual(challenge(other, reply, tickets, challenges), fields)
        self.assertEqual(tickets, {first, second})
        self.assertEqual(challenges, {digest(b'challenge A'), digest(b'challenge B')})

    def test_independent_pins_and_expiration(self):
        payload = b'inert'
        issued = '2026-01-01T23:58:00.000000Z'
        expiry = '2026-01-02T00:06:00.000000Z'
        header = f'T03/1|sqlite|1|{issued}|{expiry}|5|{digest(payload)}'.encode()
        wire = header+b'\n'+payload
        pin = digest(header)
        accept_pair(wire, pin, ORDER[0], issued)
        for value, expected, now in [(wire+b'x', ORDER[0], issued), (wire, ORDER[1], issued),
                                     (wire, ORDER[2], issued), (wire, ORDER[0], expiry),
                                     (wire, ORDER[0], '2026-01-02T00:00:00.000000Z'),
                                     (wire.replace(b'sqlite', b'csv'), ORDER[1], issued)]:
            with self.assertRaises(ValueError):
                accept_pair(value, pin, expected, now)

    def test_receipt_requires_independent_terminal_evidence(self):
        ids = [digest(b'hello'), digest(b'challenge')]
        rows = [f'{b}:{r}:123:16777216:9999:10000:30000:2000' for b, r in ORDER]
        data = ' '.join(['OBSERVED/1', *ids, *rows, '59999999', '268435456', '67108864', '464999']).encode()
        receipt(data, ids, corroborated=True)
        with self.assertRaises(ValueError):
            receipt(data, ids)
        for old, new in [('sqlite:2', 'sqlite:1'), ('csv:1', 'sqlite:1'), ('OBSERVED', 'PASS'),
                         (ids[1], ids[0]), ('123:', '0:'), ('9999:', '10001:'), ('30000:', '30001:'),
                         ('10000:', '10001:'), (':2000', ':2001'), ('464999', '465000'),
                         ('59999999', '60000000'), ('268435456', '268435457'), ('67108864', '67108865'),
                         ('16777216', '16777217'), ('464999', '464999\nraw')]:
            with self.subTest(field=old), self.assertRaises(ValueError):
                receipt(data.replace(old.encode(), new.encode(), 1), ids, corroborated=True)


if __name__ == '__main__':
    unittest.main()
