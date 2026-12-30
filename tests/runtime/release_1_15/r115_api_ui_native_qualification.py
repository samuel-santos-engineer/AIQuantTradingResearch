"""Unprivileged only. Fixed job roles, private paths and socketpairs from the workflow."""
import base64
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess as sp
import sys
import tarfile
import time
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

REV = '9ae08a4c013239f37a18ed3ab39f5ae9b100d37f'
BUILD = Path('/build')
SRC = BUILD/'src'
FIX = BUILD/'secret/export'
PYTHON = '/build/python/bin/python3'
DOTNET = '/build/sdk/dotnet'
TEST = 'tests/AIQuantTradingResearch.Infrastructure.Tests'
WORKER = 'src/AIQuantTradingResearch.Worker'
MIB = 1 << 20
# Microsoft dotnet/core release-notes/10.0/releases.json, SDK includes runtime 10.0.13.
SDK = ('https://builds.dotnet.microsoft.com/dotnet/Sdk/10.0.402/dotnet-sdk-10.0.402-linux-x64.tar.gz',
       '1904a98dda2db34ba78ba3c4fb1b224455329af91c341d83547843c1839e112b04ae699ee92fa2449a8f62249196a938723078c0c60b9f65c88539d5687729c2')
# Release asset digest from astral-sh/python-build-standalone, standard GIL, glibc.
CPY = ('https://github.com/astral-sh/python-build-standalone/releases/download/20261215/'
       'cpython-3.13.18%2B20261215-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz',
       'ff74eb4cbfedf13968cb04545b4626bbcd1c05bf976f7dbaa625cb5143ef44b7')
# PyPI version JSON in requirements-linux.lock order. Paths relative to files.pythonhosted.org.
WHEELS = [
    ('packages/ca/b9/10a8bb13a0462e0bc4e02c0b7b8237dc24ab590f5bb4be94bec5e8f1d532/altair-6.3.0-py3-none-any.whl',
     '7defb6ca730676dfc99a299768e2769f51585fcb3dc960ea71aacc368929d65e'),
    ('packages/12/b8/4bd346e22b28902df4d651910f5242c28d84e4a5c2435ca5c3f797ed7e2e/anyio-4.15.1-py3-none-any.whl',
     '6152fdbbf9a77fdec97731721bebf7c4c44f7c29b424b0065826173efc7ed101'),
    ('packages/64/b4/17d4b0b2a2dc85a6df63d1157e028ed19f90d4cd97c36717afef2bc2f395/attrs-26.1.0-py3-none-any.whl',
     'c647aa4a12dfbad9333ca4e71fe62ddc36f4e63b2d260a37a8b83d2f043ac309'),
    ('packages/10/cb/f2ad4230dc2eb1a74edf38f1a38b9b52277f75bef262d8908e60d957e13c/blinker-1.9.0-py3-none-any.whl',
     'ba0efaa9080b619ff2f3459d1d500c57bddea4a6b424b60a91141db6fd2f08bc'),
    ('packages/0b/a7/71ac2cff56fec219ed242bb11b8efb69fcc4bec75db06fb7bfe35de520e6/certifi-2026.7.22-py3-none-any.whl',
     '62f22742b58a1a33014a2b6b706588a8d7e2a88ae7bd1a6ebe8c992928483775'),
    ('packages/4b/85/41d27f234b82e47c167a5f6c0f62501dc0c640585ff4aba79e08a390336a/charset_normalizer-3.5.2-cp313-cp313-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl',
     '7218e8f32b0956cfcd048fd42d9d5779809745ca1d86113ca56f66e7ae1549c4'),
    ('packages/58/50/6c0d534c5f134586a8e1ba4e330569e32f057e33372ae556463212fb4cd3/click-8.5.0-py3-none-any.whl',
     '255bc9599cf7748b4b1a446ccc735421bd08a2ae529a8b88597d3de5664ee360'),
    ('packages/88/39/799be3f2f0f38cc727ee3b4f1445fe6d5e4133064ec2e4115069418a5bb6/cloudpickle-3.1.2-py3-none-any.whl',
     '9acb47f6afd73f60dc1df93bb801b472f05ff42fa6c84167d25cb206be1fbf4a'),
    ('packages/04/4b/29cac41a4d98d144bf5f6d33995617b185d14b22401f75ca86f384e87ff1/h11-0.16.0-py3-none-any.whl',
     '63cf8bbe7522de3bf65932fda1d9c2772064ffb3dae62d55932da54b31cb6c86'),
    ('packages/79/f6/0caa51b077492a7306bdbd9dfb907a2246985f0aed1fe2d086255921848b/httptools-0.9.0-cp313-cp313-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl',
     '088de1738e1af624466a01c35d652dbe6fb825be887c76d68aa850621d81db88'),
    ('packages/58/a2/bb081bab032533a855d44de1d56f8e8426114ff1ba5d1f07a438a0a654f8/idna-3.20-py3-none-any.whl',
     'ab7ae7122974553370f0bdb919e1a960b2cd1bc1ef0276416d896db81c14582c'),
    ('packages/04/96/92447566d16df59b2a776c0fb82dbc4d9e07cd95062562af01e408583fc4/itsdangerous-2.2.0-py3-none-any.whl',
     'c6242fc49e35958c8b15141343aa660db5fc54d4f13a1db01a3f5891b98700ef'),
    ('packages/62/a1/3d680cbfd5f4b8f15abc1d571870c5fc3e594bb582bc3b64ea099db13e56/jinja2-3.1.6-py3-none-any.whl',
     '85ece4451f492d0c13c5dd7c13a64681a86afae63a5f347908daf103ce6d2f67'),
    ('packages/18/53/84099323c2ec4be98d935f63c033ac4151ee83836ca1050ede3b3aadf155/joblib-1.6.0-py3-none-any.whl',
     '3dbbf9f6e4b592a2357b854608e980fe6390d131d7a82f011a377ef2ebef7aba'),
    ('packages/69/90/f63fb5873511e014207a475e2bb4e8b2e570d655b00ac19a9a0ca0a385ee/jsonschema-4.26.0-py3-none-any.whl',
     'd489f15263b8d200f8387e64b4c3a75f06629559fb73deb8fdfb525f2dab50ce'),
    ('packages/41/45/1a4ed80516f02155c51f51e8cedb3c1902296743db0bbc66608a0db2814f/jsonschema_specifications-2025.9.1-py3-none-any.whl',
     '98802fee3a11ee76ecaca44429fda8a41bff98b00a0f2838151b113f210cc6fe'),
    ('packages/63/e0/cec6865dfe88cb48fedd4b20aed6af5158e41092adcbf3e028bcc6ec2108/markupsafe-3.0.4-cp313-cp313-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl',
     '434139499bb20b502ed3baa1f169e618f924a97e7a777fea1a49446d80106cf6'),
    ('packages/d1/89/5d4c86da1130d9059681e5b6cd7645df5c10279a6a079c5c37dcb2cc6f3f/narwhals-2.27.1-py3-none-any.whl',
     'd057df13f5852b8e157596e82eb5e955fad267425df5e420e0ee9863da483b31'),
    ('packages/ed/a7/2bcd3fdbb87804755c35b729bf8709d62025c5f4cfd7d5b2415997097515/numpy-2.5.1-cp313-cp313-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl',
     '9726558e8db4a5bf7929a70ae50f63abda4daf0efe810e3bfbab95976f75fc1a'),
    ('packages/63/34/ba1c580383c9eada3711951fef0795c80b829a078d72188184bcab9dd527/packaging-26.3-py3-none-any.whl',
     'd7193f7c8e4e93f444fde0262bf90af30e16fa0ad0ad44cb553c87339b23cd1c'),
    ('packages/e3/70/4363150359f95b4cb4bcbb34ca23572bb5495749a621a8f3d5a1ddfd293c/pandas-3.0.5-cp313-cp313-manylinux_2_24_x86_64.manylinux_2_28_x86_64.whl',
     '4b11c36e218331d0387cbe3a0a5f75162357a1d92d57b2b08a336ff94b19b2be'),
    ('packages/f7/62/de5bdd77d935331f4f802edc11e4d82950f642caad6cb2f949837b8560e2/pillow-12.3.0-cp313-cp313-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl',
     '0847a763afefb695bc912d7c131e7e0632d4edc1d8698f58ddabec8e46b8b6d3'),
    ('packages/e5/7d/905a3a3d51087515719058c94cfbda2ff0fc14417c20d557ae3e82d8b250/plotly-7.1.0-py3-none-any.whl',
     'dbb7fa18afce40d0a8e80d1bf162eceb3faa0ce5a77fe741ad09a74cf78f53f3'),
    ('packages/db/f3/3996583dd2906297a637af12114deddf7658af6e683fedb83be061983fb5/protobuf-7.36.2-cp310-abi3-manylinux2014_x86_64.whl',
     '89f23aa53c24553a2416fd4fd1ec06f74fa42b14b546d8883128813f775bbfd2'),
    ('packages/84/9f/8fb7c222b100d314137fa40ec050de56cd8c6d957d1cfff685ce72f15b17/pyarrow-24.0.0-cp313-cp313-manylinux_2_28_x86_64.whl',
     '6f066b179d68c413374294bc1735f68475457c933258df594443bb9d88ddc2a0'),
    ('packages/6f/34/3998411437aff304a9ed4fa37a6fe1ef3132bcd2b5eac59851b80c86123c/pydeck-0.9.3-py2.py3-none-any.whl',
     'd8a47c11c81fb12d51b1feb42427ff4f0e13cb599e48931021b2cba98b6849a6'),
    ('packages/ec/57/56b9bcc3c9c6a792fcbaf139543cee77261f3651ca9da0c93f5c1221264b/python_dateutil-2.9.0.post0-py2.py3-none-any.whl',
     'a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427'),
    ('packages/e1/04/e8135ebd1ad02c56ec633277529b2602ff99ff634be76cdba5744cf554fd/python_multipart-0.0.32-py3-none-any.whl',
     'ff6d3f776f16878c894e52e107296ffc890e913c611b1a4ec6c44e2821fe2e23'),
    ('packages/2c/58/ca301544e1fa93ed4f80d724bf5b194f6e4b945841c5bfd555878eea9fcb/referencing-0.37.0-py3-none-any.whl',
     '381329a9f99628c9069361716891d34ad94af76e461dcb0335825aecc7692231'),
    ('packages/a0/f4/c67b0b3f1b9245e8d266f0f112c500d50e5b4e83cb6f3b71b6528104182a/requests-2.34.2-py3-none-any.whl',
     '2a0d60c172f83ac6ab31e4554906c0f3b3588d37b5cb939b1c061f4907e278e0'),
    ('packages/a0/36/76fab39973ee11e7f9f357c55138197bb01c86f6502cb76487e3b4f42db0/rpds_py-2026.9.1-cp313-cp313-manylinux_2_17_x86_64.manylinux2014_x86_64.whl',
     '7868b85224291c6cb6759f9b5adb9745f486d226f62b16a614dd5a2a5ab2b35b'),
    ('packages/1f/88/8dab5de10c638c083772a6be83a3d8106ced492f74a928c8693638e5bb50/scikit_learn-1.9.0-cp313-cp313-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl',
     'da76d09304a4706db7cc1e3ebaa3b6b98a67365cc11d2996c4f1e58ba47df714'),
    ('packages/41/48/6450ed9243315322bbc19ac57b9b70d66a20bf1d38d124c96bc4bf6af9ea/scipy-1.18.1-cp313-cp313-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl',
     'fdaf5ea890a6183d0565f51a61799d67081bd5b1cf03c5f4b3fd3732108625c9'),
    ('packages/b7/ce/149a00dd41f10bc29e5921b496af8b574d8413afcd5e30dfa0ed46c2cc5e/six-1.17.0-py2.py3-none-any.whl',
     '4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274'),
    ('packages/ec/bb/2799cc2ede3ed41131f8975621e7213dfc7ef4acbbaadfa440f32500c370/starlette-1.3.1-py3-none-any.whl',
     'c7372aae11c3c3f26a42df7bd626cec2f47d03483d261d369516a615a53714c6'),
    ('packages/4f/e3/deeea39117e1ffbce29755b45bceb214692e0a0aa496a17ce742b98ef3e1/streamlit-1.61.1-py3-none-any.whl',
     '3f0ebf6764c3f938f8107414c9533942fa85a84b57affdaa7727d562210d8ece'),
    ('packages/d6/26/1ff2b0721ac66a3ec5b1402b333110b352ab0a8724052ac279a7b82d40c4/tenacity-9.2.1-py3-none-any.whl',
     '9e56f17539296baab7beabb08b92f6ee3d7be92d8be72d763360677c2ad6580e'),
    ('packages/43/3f/f88a53f60a472b46f4023f56d204dd7de33d34c5d2acbfa0d70a674e639e/threadpoolctl-3.7.0-py3-none-any.whl',
     'cd8b60b5641b45c67bbf73c64c843235fc2d8a480c87389f52f5dbee893b86be'),
    ('packages/44/6f/7120676b6d73228c96e17f1f794d8ab046fc910d781c8d151120c3f1569e/toml-0.10.2-py2.py3-none-any.whl',
     '806143ae5bfb6a3c6e736a764057db0e6a0e05e338b5630894a5f779cabb4f9b'),
    ('packages/49/d3/b8441a820a491ddfc024b0b0cf0393375b75ea13866d9c66727e54c2fc80/typing_extensions-4.16.0-py3-none-any.whl',
     '481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8'),
    ('packages/92/9d/c4e665119135114480843e7ab388fa94d8480650450e6f8e26b70d323a4c/urllib3-2.8.0-py3-none-any.whl',
     '0cf3cae568d36aa9576b28dfb35f11328f1cb974ca7647d9475ebb86c75ac6e3'),
    ('packages/38/0c/b54a4fdd7f90a3af8b02ebc9ce6712c2c208b7926a2f7bad95c33ebbe943/uvicorn-0.54.0-py3-none-any.whl',
     '505bdb0f318731d45f1f712071fc781a8981f6847a31c902c9f5e652d4f67faf'),
    ('packages/b5/e8/dbf020b4d98251a9860752a094d09a65e1b436ad181faf929983f697048f/watchdog-6.0.0-py3-none-manylinux2014_x86_64.whl',
     '20ffe5b202af80ab4266dcd3e91aae72bf2da48c0d33bdb15c66658e685e94e2'),
    ('packages/b5/c2/c676c69444d9db448b3f0a55a98dcc534affce0bce961d9d2f0b8499b10a/websockets-16.1.1-cp313-cp313-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl',
     'f5d497865f05bb222cab7016c6034542e84e5f29f49c6fd3f4939cda7197b5b8'),
]
SOURCE = 'b286a25e1dc0f3bd5b614aa914d115a9eb37c4eab23848ef79639d286ee2aaf3'
# Retain the paired launcher API assertions and bind every projected OHLC value.
probe = r"""import os,json,urllib.request,urllib.error,ssl,time,sys
sys.path.insert(0,"/build/src/python/presentation")
from research_snapshot_client import ResearchSnapshotClient,SnapshotUnavailable
base='https://wp07-research:52731';key=os.environ['AIQ_RESEARCH_API_KEY'];ca='/build/ca.pem'
client=ResearchSnapshotClient(base,key,ca_file=ca)
results={};latency={}
assert os.getuid()==12003 and not any("TWELVE" in k.upper() or "HMAC" in k.upper() for k in os.environ)
for instrument in ('BTC/USD','ETH/USD'):
 began=time.perf_counter();s=client.fetch(instrument);full=time.perf_counter()-began;assert len(s['candles'])==1000 and s['status']['classificationValidity']=='Valid'
 assert s['marketDataGapIntervals'] and s['analytics'][-1]['sma20'] is not None
 assert s['candles'][0]['open']!='100.000000000000'
 identity=dict(s['identity']);began=time.perf_counter();n=client.fetch(instrument);latency[instrument]=dict(fullSeconds=full,unchangedSeconds=time.perf_counter()-began);assert n['type']=='unchanged' and dict(n['identity'])==identity
 import hashlib
 assert s['type'] == 'full'
 rows = [[row['time'], *(float(row[k]).hex() for k in ('open','high','low','close'))] for row in s['candles']]
 digest = hashlib.sha256(json.dumps([identity,rows],sort_keys=True).encode()).hexdigest()
 results[instrument]=dict(digest=digest,identity=identity,rows=len(s['candles']),lastClose=s['candles'][-1]['close'])
for invalid in (None,'deliberately-wrong-test-key'):
 request=urllib.request.Request(base+'/v1/research/snapshot',data=b'{"schemaVersion":"1.0","instrument":"BTC/USD","requestEpoch":"1","knownIdentity":null}',headers={'Content-Type':'application/json',**({'X-API-Key':invalid} if invalid else {})})
 try:urllib.request.urlopen(request,context=ssl.create_default_context(cafile=ca),timeout=5);raise AssertionError('unauthorized accepted')
 except urllib.error.HTTPError as e:assert e.code==401
for bad in ('https://wp07-wrong-host:52731','https://wp07-research:52731'):
 try:
  broken=ResearchSnapshotClient(bad,key,ca_file=ca if 'wrong-host' in bad else None);broken.fetch('BTC/USD');raise AssertionError('untrusted TLS accepted')
 except SnapshotUnavailable:pass
print(json.dumps(dict(result='PASS',instruments=results,latency=latency,uid=os.getuid(),negative='missing/wrong key; wrong hostname; untrusted CA')))
"""



CLIENT = r"""
import hashlib
import json
import math
import os
import re
import time
import urllib.request
from importlib.metadata import version

from streamlit.proto.BackMsg_pb2 import BackMsg
from streamlit.proto.ForwardMsg_pb2 import ForwardMsg
from websockets.sync.client import connect

assert __debug__ and os.getuid() == 12003
assert version('streamlit') == '1.61.1' and version('websockets') == '16.1.1'
BTC, ETH = 'BTC/USD', 'ETH/USD'
origin = 'http://127.0.0.1:8501'
url = 'ws://127.0.0.1:8501/_stcore/stream'


def unique(pairs):
    result = dict(pairs)
    assert len(result) == len(pairs)
    return result


def projection(data, symbol, digest):
    assert data['instrument'] == symbol
    chart, = [t for t in data['figure']['data'] if t['type'] == 'candlestick']
    assert chart['name'] == 'Transformed OHLC'
    rows = []
    for stamp, *values in zip(*(chart[k] for k in ('x','open','high','low','close')), strict=True):
        assert type(stamp) is str and (not rows or stamp > rows[-1][0])
        assert all(type(x) in (int, float) and math.isfinite(x) for x in values)
        rows.append([stamp, *(float(x).hex() for x in values)])
    assert len(rows) == 1000
    body = json.dumps([data['identity'], rows], sort_keys=True).encode()
    assert hashlib.sha256(body).hexdigest() == digest
    return tuple(row[0] for row in rows)


class Session:
    def __init__(self, ws):
        assert ws.subprotocol == 'streamlit'
        self.ws = ws
        self.ids = None
        self.runs = set()
        self.buttons = {}

    def read(self, symbol, digest, refresh=False, offline=False):
        msg = BackMsg()
        state = msg.rerun_script
        state.widget_states.SetInParent()
        if self.ids:
            state.page_script_hash = self.ids[1]
            state.widget_states.widgets.add(id=self.radio, string_value=symbol)
        else:
            assert symbol == BTC
        if refresh:
            state.widget_states.widgets.add(id=self.buttons[symbol], trigger_value=True)
        self.ws.send(msg.SerializeToString())
        start = time.monotonic()
        total = 0
        seen = set()
        captions = []
        warnings = []
        for _ in range(512):
            frame = self.ws.recv(timeout=30 - (time.monotonic() - start))
            assert type(frame) is bytes and os.environ['AIQ_RESEARCH_API_KEY'].encode() not in frame
            total += len(frame)
            assert total <= 32 * 1024**2
            event = ForwardMsg.FromString(frame)
            kind = event.WhichOneof('type')
            assert kind and kind != 'ref_hash'
            if kind == 'new_session':
                assert not seen
                hello = event.new_session
                assert hello.initialize.environment_info.streamlit_version == '1.61.1'
                assert hello.script_run_id and hello.script_run_id not in self.runs
                self.runs.add(hello.script_run_id)
                ids = (hello.initialize.session_id, hello.page_script_hash)
                assert all(ids)
                seen.add('session')
            elif kind == 'script_finished':
                assert event.script_finished == ForwardMsg.FINISHED_SUCCESSFULLY
                break
            elif kind == 'delta':
                assert 'session' in seen
                if event.delta.WhichOneof('type') != 'new_element':
                    continue
                el = event.delta.new_element
                field = el.WhichOneof('type')
                assert field and field != 'exception'
                if field == 'radio':
                    assert 'radio' not in seen and el.radio.label == 'Instrument'
                    assert list(el.radio.options) == [BTC, ETH] and not el.radio.disabled
                    assert el.radio.id.endswith('-r115_instrument')
                    self.radio = el.radio.id
                    seen.add('radio')
                elif field == 'button' and el.button.label == 'Refresh':
                    assert 'button' not in seen and not el.button.disabled
                    assert el.button.id.endswith('-r115_refresh_' + symbol)
                    self.buttons[symbol] = el.button.id
                    seen.add('button')
                elif field == 'markdown':
                    captions.append(el.markdown.body)
                elif field == 'alert':
                    warnings.append(el.alert.body)
                elif field == 'bidi_component':
                    component = el.bidi_component
                    assert 'chart' not in seen and component.WhichOneof('data') == 'json'
                    assert component.component_name.split('.')[-1] == 'r115_research_chart'
                    data = json.loads(component.json, object_pairs_hook=unique)
                    assert re.fullmatch('[0-9a-f]{32}', data['session'])
                    times = projection(data, symbol, digest)
                    seen.add('chart')
        else:
            raise AssertionError()
        assert seen == {'session', 'radio', 'button', 'chart'}
        identity = (*ids, data['session'])
        assert self.ids in (None, identity)
        self.ids = identity
        modes = [s.split(' | ')[0] for s in captions if s.startswith(('Connected | ', 'Disconnected | '))]
        assert modes == ['Disconnected' if offline else 'Connected']
        assert warnings.count('Disconnected - showing last-known validated history, not a current observation.') == int(offline)
        return times


for attempt in range(20):
    try:
        with urllib.request.urlopen(origin + '/_stcore/health', timeout=2) as response:
            assert response.status == 200 and response.read(16).strip() == b'ok'
        break
    except OSError:
        time.sleep(.5)
else:
    raise AssertionError()


def stream():
    return connect(url, origin=origin, subprotocols=['streamlit'], proxy=None, compression=None,
                   max_size=16*1024**2, max_queue=2, open_timeout=5, close_timeout=3)


with stream() as left, stream() as right:
    a, b = Session(left), Session(right)
    for step in ('initial', 'stop', 'start', 'revised', 'expired'):
        action, btc, eth = input().split()
        assert step == action
        if step == 'initial':
            a.read(BTC, btc)
            b.read(BTC, btc)
            assert a.ids[0] != b.ids[0] and a.ids[2] != b.ids[2]
            a.read(ETH, eth)
        if step == 'revised':
            # The other session must still have its own old cached BTC projection.
            b.read(BTC, old_btc)
        times = (b.read(BTC, btc, True, step == 'stop'), a.read(ETH, eth, True, step == 'stop'))
        if step == 'expired':
            assert all(new[0] > old[-1] for new, old in zip(times, previous, strict=True))
        elif step != 'initial':
            assert times == previous
        previous, old_btc = times, btc
        print(step, flush=True)
"""



tls_negatives = """import socket,ssl
def reject_certificate(host, trust, expected):
    context = ssl.create_default_context(cafile=trust)
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
    with socket.create_connection(('wp07-research',52731), 4) as connection:
        try:
            with context.wrap_socket(connection, server_hostname=host):
                raise AssertionError('unexpected certificate acceptance')
        except ssl.SSLCertVerificationError as failure:
            assert failure.verify_code == expected
reject_certificate('wp07-wrong-host', '/build/ca.pem', 62)
reject_certificate('wp07-research', None, 18)
print('CERTIFICATES_REJECTED')
"""



def phase(label):
    print(label, flush=True)


class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        assert newurl.startswith('https://release-assets.githubusercontent.com/')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url, dest, expected, cap=80):
    digest = hashlib.sha512() if len(expected) in (88, 128) else hashlib.sha256()
    with urllib.request.build_opener(Redirect()).open(url, timeout=45) as response, dest.open('xb') as out:
        while data := response.read(131072):
            assert out.tell() + len(data) <= cap*MIB
            digest.update(data)
            out.write(data)
    actual = base64.b64encode(digest.digest()).decode() if len(expected) == 88 else digest.hexdigest()
    assert actual == expected or (not expected and dest == BUILD/'source.tar.gz')


def acquire():
    phase('source')
    archive = BUILD/'source.tar.gz'
    fetch('https://codeload.github.com/samuel-santos-engineer/AIQuantTradingResearch/tar.gz/'+REV, archive, '')
    SRC.mkdir()
    with tarfile.open(archive) as stream:
        for member in stream:
            if member.isdir():
                continue
            prefix, name = member.name.split('/', 1)
            assert prefix == 'AIQuantTradingResearch-'+REV and member.isfile()
            assert '..' not in name.split('/') and not name.startswith('/')
            path = SRC/name
            path.parent.mkdir(exist_ok=True, parents=True)
            with path.open('xb') as dest:
                shutil.copyfileobj(stream.extractfile(member), dest)
    archive.unlink()
    digest = hashlib.sha256()
    for name in sorted(str(p.relative_to(SRC)).encode() for p in SRC.rglob('*') if p.is_file()):
        digest.update(name+b'\0'+hashlib.sha256((SRC/name.decode()).read_bytes()).digest())
    assert digest.hexdigest() == SOURCE
    phase('sdk')
    fetch(SDK[0], BUILD/'sdk.gz', SDK[1], 350)
    phase('cpython')
    fetch(CPY[0], BUILD/'py.gz', CPY[1])
    phase('nuget')
    lock = json.loads((SRC/'tests/runtime/release_1_15/p1_dependency_locks.json').read_bytes())
    assert len(lock['packages']) == 22 and len(lock['locks']) == 5
    (BUILD/'feed').mkdir()
    for name, sha in lock['packages'].items():
        fetch('https://api.nuget.org/v3-flatcontainer/'+name, BUILD/'feed'/Path(name).name, sha)
    for name, data in lock['locks'].items():
        (SRC/name).write_text(json.dumps(data)+'\n')
    phase('wheels')
    (BUILD/'wheels').mkdir()
    lines = (SRC/'requirements-linux.lock').read_text().splitlines()
    with (BUILD/'pinned.txt').open('x') as pins:
        for requirement, (name, sha) in zip(lines, WHEELS, strict=True):
            fetch('https://files.pythonhosted.org/'+name, BUILD/'wheels'/Path(name).name, sha)
            print(requirement, '--hash=sha256:'+sha, file=pins)


def run(*args, **env):
    return sp.check_output(args, env=dict(os.environ, **env), timeout=300).decode().strip()


def trx(path, method, markers):
    doc = ET.parse(path)
    rows = doc.findall('.//{*}UnitTestResult')
    assert len(rows) == 1 and rows[0].get('outcome') == 'Passed'
    assert rows[0].get('testName') == 'AIQuantTradingResearch.Infrastructure.Tests.ResearchSnapshotEndpointTests.'+method
    stdout = rows[0].findtext('./{*}Output/{*}StdOut') or ''
    assert all(item in stdout for item in markers)


def prepare():
    phase('versions')
    os.chdir(SRC)
    (BUILD/'sdk').mkdir()
    for name, folder in [('sdk.gz', BUILD/'sdk'), ('py.gz', BUILD)]:
        with tarfile.open(BUILD/name) as archive:
            archive.extractall(folder, filter='data')
        (BUILD/name).unlink()
    os.environ.update(PATH='/build/python/bin:/build/sdk:/usr/bin', DOTNET_ROOT='/build/sdk',
                      DOTNET_CLI_TELEMETRY_OPTOUT='1', DOTNET_NOLOGO='1', DOTNET_PROCESSOR_COUNT='1',
                      DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE='true', NUGET_PACKAGES='/build/packages',
                      NUGET_CERT_REVOCATION_MODE='offline', MSBUILDDISABLENODEREUSE='1', UseSharedCompilation='false')
    if not (BUILD/'python/bin/python').exists():
        (BUILD/'python/bin/python').symlink_to('python3')
    assert run('python', '-V') == 'Python 3.13.18' and run(PYTHON, '-V') == 'Python 3.13.18'
    assert run(DOTNET, '--version') == '10.0.402'
    for fw in ('Microsoft.AspNetCore.App', 'Microsoft.NETCore.App'):
        assert fw+' 10.0.13 [/build/sdk/shared/'+fw+']' in run(DOTNET, '--list-runtimes').splitlines()
    phase('pip')
    pip = [PYTHON, '-IB', '-m', 'pip', '--disable-pip-version-check', '--no-cache-dir']
    run(*pip, 'install', '--no-index', '--no-compile', '--require-hashes', '--find-links=/build/wheels',
        '-r', '/build/pinned.txt')
    run(*pip, 'check')
    shutil.rmtree(BUILD/'wheels')
    phase('restore')
    for project in (TEST, WORKER):
        run(DOTNET, 'restore', project, '-r', 'linux-x64', '--locked-mode', '--source', '/build/feed',
            '-p:SelfContained=false', '-p:NuGetAudit=false')
    phase('publish')
    run(DOTNET, 'publish', WORKER, '--disable-build-servers', '-r', 'linux-x64', '--self-contained', 'false',
        '--no-restore', '-c', 'Release', '-o', '/build/research')
    assert (BUILD/'research/libe_sqlite3.so').is_file()
    FIX.parent.mkdir(mode=0o700)
    os.umask(0o077)
    os.environ['TMPDIR'] = str(FIX.parent)
    os.environ['AIQ_RESEARCH_EXPECTED_MOUNT_PATH'] = '/build'
    for label, method, markers, env in [
        ('endpoint', 'RealCommittedCalculatedBtcAndEthFlowThroughTlsAndIndependentPythonClient',
         [i+'/USD full401/unchanged/independent-D5 PASS' for i in ('BTC', 'ETH')], {}),
        ('export', 'ExportOwnedLinuxQualificationFixture', ['Closed offline Linux fixture: both instruments 1000 rows'],
         dict(AIQ_WP07_EXPORT=str(FIX), AIQ_P1_TRANSITIONS='1'))]:
        phase(label)
        assert not FIX.exists()
        run(DOTNET, 'test', TEST, '--disable-build-servers', '-r', 'linux-x64', '--no-restore', '-p:SelfContained=false',
            '-c', 'Release', '--filter', 'FullyQualifiedName=AIQuantTradingResearch.Infrastructure.Tests.ResearchSnapshotEndpointTests.'+method,
            '--results-directory', '/build/secret', '--logger', 'trx;LogFileName='+label+'.trx', **env)
        trx(FIX.parent/(label+'.trx'), method, markers)
    assert json.loads((FIX/'fixture.json').read_bytes()) == dict(testOnly=True, rowsPerInstrument=1000,
                                                               readiness400=False, readiness401=True)
    assert len(base64.b64decode((FIX/'service.key').read_text().strip(), validate=True)) == 32
    assert (FIX/'tls/server.pfx').stat().st_size > 0
    for state in ('private', 'revised', 'expired'):
        for file in ('research.sqlite', 'watermark.json'):
            assert (FIX/state/file).stat().st_size > 0
        shutil.copytree(FIX/state, Path('/state')/state)
    shutil.copyfile(FIX/'tls/ca.pem', BUILD/'ca.pem')
    (BUILD/'ca.pem').chmod(0o644)


OPENING = ''.join('Research snapshot startup. stage='+stage+'\n'
                  for stage in ('CONFIGURATION', 'TRANSPORT', 'TLS', 'STORAGE'))
REJECTION = OPENING+'Research snapshot service unavailable. stage=STORAGE\n'
SERVING = OPENING+('Research snapshot startup. stage=LISTENER\n'
                   'Research snapshot startup. stage=SERVING\nResearch snapshot listener started.\n')


def listener(proc, port):
    addr = '0100007F:%04X' % port
    rows = [line.split() for line in Path('/proc/net/tcp').read_text().splitlines()
            if line.split()[1:4] == [addr, '00000000:0000', '0A']]
    assert len(rows) == 1
    for fd in Path('/proc/%d/fd' % proc.pid).iterdir():
        try:
            if os.readlink(fd) == 'socket:['+rows[0][9]+']':
                break
        except FileNotFoundError:
            continue  # Unrelated descriptor closed during enumeration.
    else:
        raise AssertionError
    assert proc.poll() is None


def owner(proc, folder):
    listener(proc, 52731)
    st = (folder/'writer.lock').stat()
    target = '%02x:%02x:%d' % (os.major(st.st_dev), os.minor(st.st_dev), st.st_ino)
    rows = [line.split()[1:] for line in Path('/proc/locks').read_text().splitlines()
            if target in line.split()]
    assert rows == [['FLOCK', 'ADVISORY', 'WRITE', str(proc.pid), target, '0', 'EOF']]
    for name in ('', 'research.sqlite', 'watermark.json'):
        info = (folder/name).stat()
        assert info.st_uid == info.st_gid == 1654 and info.st_mode & 0o777 == (0o600 if name else 0o700)
    return target


def wait_up(proc, port):
    for _ in range(60):
        assert proc.poll() is None
        try:
            with socket.create_connection(('127.0.0.1', port), 1):
                return
        except OSError:
            time.sleep(.25)
    raise TimeoutError


def packet(fd):
    return socket.socket(fileno=fd)


def receive(channel):
    data = channel.recv(128)
    assert 0 < len(data) < 128
    return data.decode()


def api():
    control = packet(3)
    os.environ['AIQ_RESEARCH_STORAGE_SCOPE'] = 'local-qualification'
    key = (FIX/'service.key').read_text().strip()
    control.sendall(key.encode())
    os.environ.update(AIQ_RESEARCH_API_KEY=key, AIQ_RESEARCH_TLS_PFX=str(FIX/'tls/server.pfx'),
                      AIQ_RESEARCH_EXPECTED_MOUNT_PATH='/state', DOTNET_PROCESSOR_COUNT='1',
                      DOTNET_ROOT='/build/sdk', DOTNET_CLI_TELEMETRY_OPTOUT='1')

    def launch():
        return sp.Popen([DOTNET, '/build/research/AIQuantTradingResearch.Worker.dll', '--research-snapshot-api'],
                        stdout=sp.PIPE, stderr=sp.STDOUT)

    proc = original = None
    while True:
        action = receive(control)
        if action in ('private', 'revised', 'expired'):
            assert proc is None
            folder = Path('/state')/action
            os.environ['AIQ_RESEARCH_PRIVATE_DIRECTORY'] = str(folder)
            proc = launch()
            wait_up(proc, 52731)
            identity = owner(proc, folder)
            if action == 'private':
                if original is None:
                    original = identity
                assert original == identity
        else:
            assert proc and owner(proc, folder) == identity
            if action == 'reject':
                assert identity == original
                other = launch()
                assert other.wait(15) == 1 and other.stdout.read() == REJECTION.encode()
                assert owner(proc, folder) == original
            elif action in ('kill', 'stop', 'finish'):
                (proc.kill if action == 'kill' else proc.terminate)()
                assert proc.wait(15) == (-9 if action == 'kill' else 0)
                assert proc.stdout.read() == SERVING.encode()
                proc = None
            else:
                assert action == 'check'
        control.sendall(b'ok')
        if action == 'finish':
            return


def public(key):
    assert len(base64.b64decode(key, validate=True)) == 32
    for file in (FIX/'tls/server.pfx', Path('/state/private/research.sqlite')):
        try:
            file.open('rb')
        except PermissionError:
            continue
        raise AssertionError
    os.environ.update(AIQ_RESEARCH_API_KEY=key, AIQ_RESEARCH_BASE_URL='https://wp07-research:52731',
                      AIQ_RESEARCH_CA_FILE='/build/ca.pem', AIQ_RESEARCH_CHART='1')


def ui():
    control = packet(3)
    key = receive(control)
    public(key)
    os.chdir(SRC)
    with open('/ui/stream.log', 'xb') as log:
        proc = sp.Popen([PYTHON, '-B', '-m', 'streamlit', 'run',
                         'python/presentation/realtime_financial_visualization.py',
                         '--server.address=127.0.0.1', '--server.port=8501', '--server.headless=true',
                         '--server.fileWatcherType=none', '--browser.gatherUsageStats=false',
                         '--logger.hideWelcomeMessage=true', '--client.showErrorDetails=none', '--secrets.files=[]'],
                        stdout=log, stderr=sp.STDOUT)
        wait_up(proc, 8501)
        listener(proc, 8501)
        control.sendall(b'ok')
        assert receive(control) == 'finish'
        listener(proc, 8501)
        proc.terminate()
        assert proc.wait(15) == 0
    logs = Path('/ui/stream.log').read_bytes()
    assert len(logs) < MIB and key.encode() not in logs
    control.sendall(b'ok')


def ask(channel, action):
    channel.sendall(action.encode())
    assert receive(channel) == 'ok'


def snapshots(channel):
    ask(channel, 'check')
    assert run(PYTHON, '-IB', '-c', tls_negatives) == 'CERTIFICATES_REJECTED'
    report = json.loads(run(PYTHON, '-IB', '-c', probe))
    assert report['result'] == 'PASS' and report['uid'] == 12003
    assert set(report['instruments']) == {'BTC/USD', 'ETH/USD'}
    for symbol, evidence in report['instruments'].items():
        assert re.fullmatch('[0-9a-f]{64}', evidence['digest'])
        assert evidence['rows'] == 1000 and evidence['identity']
        assert all(0 < report['latency'][symbol][k] <= 4 for k in ('fullSeconds', 'unchangedSeconds'))
    return report['instruments']


def transition(prior, updated):
    for symbol in ('BTC/USD', 'ETH/USD'):
        a, b = prior[symbol], updated[symbol]
        assert b['identity']['generation'] == a['identity']['generation']
        assert int(b['identity']['version']) > int(a['identity']['version'])
        assert b['lastClose'] != a['lastClose']


def verify():
    server, chart = packet(3), packet(4)
    phase('credentials')
    key = receive(server)
    public(key)
    phase('primary')
    ask(server, 'private')
    phase('chart')
    ask(chart, key)
    phase('https')
    initial = current = snapshots(server)
    with sp.Popen([PYTHON, '-IB', '-c', CLIENT], stdin=sp.PIPE, stdout=sp.PIPE) as client:
        for step in ('initial', 'stop', 'start', 'revised', 'expired'):
            phase(step)
            if step == 'stop':
                ask(server, 'stop')
            elif step == 'start':
                ask(server, 'private')
                assert snapshots(server) == initial
            elif step in ('revised', 'expired'):
                ask(server, 'stop')
                ask(server, step)
                updated = snapshots(server)
                transition(current, updated)
                current = updated
            line = ' '.join([step, current['BTC/USD']['digest'], current['ETH/USD']['digest']])
            client.stdin.write((line+'\n').encode())
            client.stdin.flush()
            assert client.stdout.readline(32) == (step+'\n').encode()
        client.stdin.close()
        assert client.wait(10) == 0 and not client.stdout.read(1)
    for label, stop in [('rollback', 'stop'), ('restart', 'kill'), ('positive', 'stop'), ('restore_primary', 'stop')]:
        phase(label)
        ask(server, stop)
        ask(server, 'private')
        assert snapshots(server) == initial
        if label == 'restart':
            phase('writer')
            ask(server, 'reject')
            assert snapshots(server) == initial
    phase('shutdown')
    ask(chart, 'finish')
    ask(server, 'finish')


if __name__ == '__main__':
    role = sys.argv[1]
    assert __debug__ and os.getuid() == (12003 if role == 'verify' else 12002 if role == 'ui' else 1654)
    if role not in ('acquire', 'prepare'):
        assert sys.version_info[:3] == (3, 13, 18)
    dict(acquire=acquire, prepare=prepare, api=api, ui=ui, verify=verify)[role]()
