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

REV = '90b6dcdc8ea9061b13dcbc8ecf5be01a12d032b7'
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
SOURCE = 'bf61c3f3fcbb40838f82e5976c7918e5934925989f57d50f7fd5f017fea27ed9'
# Retain the paired launcher API assertions and bind every projected OHLC value.
probe = r"""import os,json,urllib.request,urllib.error,ssl,time,sys
sys.path.insert(0,"/build/src/python/presentation")
from research_snapshot_client import ResearchSnapshotClient,SnapshotUnavailable
base='https://wp07-research:52731';key=os.environ['AIQ_RESEARCH_API_KEY'];ca='/build/ca.pem'
client=ResearchSnapshotClient(base,key,ca_file=ca)
results={};latency={}
assert os.getuid()==12004 and not any("TWELVE" in k.upper() or "HMAC" in k.upper() for k in os.environ)
for instrument in ('BTC/USD','ETH/USD'):
 began=time.perf_counter();s=client.fetch(instrument);full=time.perf_counter()-began;assert len(s['candles'])==1000 and s['status']['classificationValidity']=='Valid'
 assert s['marketDataGapIntervals'] and s['analytics'][-1]['sma20'] is not None
 assert s['candles'][0]['open']!='100.000000000000'
 identity=dict(s['identity']);began=time.perf_counter();n=client.fetch(instrument);latency[instrument]=dict(fullSeconds=full,unchangedSeconds=time.perf_counter()-began);assert n['type']=='unchanged' and dict(n['identity'])==identity
 import hashlib
 assert s['type'] == 'full'
 rows = [[row['time'], *(float(row[k]).hex() for k in ('open','high','low','close'))] for row in s['candles']]
 digest = hashlib.sha256(json.dumps([identity,rows],sort_keys=True).encode()).hexdigest()
 chart=hashlib.sha256(json.dumps([identity,[(r[0],r[-1]) for r in rows]],sort_keys=True).encode()).hexdigest()
 results[instrument]=dict(chart=chart,digest=digest,identity=identity,rows=len(s['candles']),lastClose=s['candles'][-1]['close'])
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
    phase('browser_inputs')
    browser_inputs(lock)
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
    phase('unpack')
    unpack_browser()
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
    assert report['result'] == 'PASS' and report['uid'] == 12004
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


# Reuse only hash-locked public bytes. Nothing from Debian enters the pair's loader path.
BUNDLE = BUILD/'bundle'
DOWNLOAD = BUILD/'browser-input'
MODE = 'actual-native-linux-synthetic-browser'
ACTIONS = ('stop', 'start', 'revised', 'expired')
CASES = ('BTC_actual_component', 'bounded_retention_and_gap', 'supplied_RSI',
         'ETH_actual_component', 'research_outage_last_good', 'restart_reconnect',
         'presets_sessions', 'revision_comparison_viewport', 'retention_expiry',
         'real_timer', 'no_CDN_or_browser_upstream')


def browser_inputs(lock):
    DOWNLOAD.mkdir()
    assert len(lock['debian']) == 186 and lock['chromeVersion'] == '159.0.8154.112-1'
    for name, (_, path, digest, size) in lock['debian'].items():
        dest = DOWNLOAD/(name+'.deb')
        fetch('https://deb.debian.org/debian/'+path, dest, digest, 1+int(size)//MIB)
        assert dest.stat().st_size == int(size)
    fetch('https://dl.google.com/linux/chrome/deb/pool/main/g/google-chrome-stable/'
          'google-chrome-stable_159.0.8154.112-1_amd64.deb', DOWNLOAD/'chrome.deb', lock['chrome'], 160)
    fetch(lock['wheelUrl'], DOWNLOAD/'client.whl', lock['wheel'], 1)


def payload(source):
    # ar data member only. Never unpack control files or execute maintainer scripts.
    assert source.read(8) == b'!<arch>\n'
    while header := source.read(60):
        assert len(header) == 60 and header[-2:] == b'`\n'
        size = int(header[48:58])
        if header[:16].strip().rstrip(b'/') in (b'data.tar.xz', b'data.tar.gz', b'data.tar.bz2'):
            return tarfile.open(fileobj=source, mode='r|*')
        source.seek(size + size%2, 1)
    raise ValueError


def unpack_browser():
    import zipfile
    BUNDLE.mkdir()
    links = {}
    for file in sorted(DOWNLOAD.glob('*.deb')):
        with file.open('rb') as source, payload(source) as archive:
            for item in archive:
                name = Path(item.name)
                assert not name.is_absolute() and '..' not in name.parts
                if not name.parts or item.isdir():
                    continue
                if not name.as_posix().startswith(('usr/lib/', 'usr/share/', 'opt/google/chrome/')):
                    continue
                out = BUNDLE/name
                out.parent.mkdir(parents=True, exist_ok=True)
                if item.issym():
                    links[out] = item.linkname
                elif item.isfile() or item.islnk():
                    with out.open('xb') as dst:
                        if item.islnk():
                            target = Path(item.linkname)
                            assert not target.is_absolute() and '..' not in target.parts
                            with (BUNDLE/target).open('rb') as linked:
                                shutil.copyfileobj(linked, dst)
                        else:
                            shutil.copyfileobj(archive.extractfile(item), dst)
                    out.chmod(0o755 if item.mode & 0o111 else 0o644)
        file.unlink()
    # Install links last, with no subsequent package writes through them.
    for out, target in links.items():
        out.symlink_to(target)
    lib = BUNDLE/'usr/lib/x86_64-linux-gnu'
    for name in ('ld-linux-x86-64.so.2', 'libc.so.6', 'libnss3.so', 'libfontconfig.so.1',
                 'libglib-2.0.so.0', 'libstdc++.so.6', 'libgbm.so.1'):
        assert (lib/name).resolve(strict=True).is_relative_to(BUNDLE)
    assert list((BUNDLE/'usr/share/fonts').rglob('LiberationSans-Regular.ttf'))
    assert os.access(BUNDLE/'opt/google/chrome/chrome', os.X_OK)
    with zipfile.ZipFile(DOWNLOAD/'client.whl') as wheel:
        wheel.extractall(BUNDLE/'client')
    shutil.copyfile(BUILD/'adapter.py', BUNDLE/'client/adapter.py')
    shutil.rmtree(DOWNLOAD)


def baseline():
    # Unprivileged additive filter before launching Chrome. Renderer must add its own.
    import ctypes as c
    class Rule(c.Structure):
        _fields_ = [('code',c.c_ushort),('jt',c.c_ubyte),('jf',c.c_ubyte),('k',c.c_uint)]
    class Program(c.Structure):
        _fields_ = [('len',c.c_ushort),('filter',c.POINTER(Rule))]
    rules = [Rule(32,0,0,4), Rule(21,1,0,0xc000003e), Rule(6,0,0,0x80000000), Rule(32,0,0,0)]
    # Deny ptrace, cross-process memory operations, module loading and bpf.
    for syscall in (101,310,311,175,313,321):
        rules += [Rule(21,0,1,syscall), Rule(6,0,0,0x50001)]
    rules.append(Rule(6,0,0,0x7fff0000))
    program = Program(len(rules), (Rule*len(rules))(*rules))
    assert c.CDLL(None).prctl(22,2,c.byref(program),0,0) == 0


def expect(channel, text):
    assert channel.recv(256) == text.encode()


def exchange(channel, action, index):
    assert ACTIONS[index] == action
    token = str(index+1)+':'+action
    channel.sendall(token.encode())
    expect(channel, token+':ok')


def verify():
    server, chart, browser = packet(3), packet(4), packet(5)
    browser.settimeout(180)
    phase('credentials')
    key = receive(server)
    public(key)
    phase('sandbox')
    expect(browser, 'ready')
    phase('primary')
    ask(server, 'private')
    phase('chart')
    ask(chart, key)
    phase('https')
    initial = current = snapshots(server)
    digests = [initial[s]['chart'] for s in ('BTC/USD','ETH/USD')]
    browser.sendall(hashlib.sha256(key.encode()).hexdigest().encode())
    for i, action in enumerate(ACTIONS, 1):
        token = str(i)+':'+action
        expect(browser, token)
        phase(action)
        if action != 'start':
            ask(server, 'stop')
            assert not any(line.split()[1].endswith(':CDFB') and line.split()[3]=='0A'
                           for line in Path('/proc/net/tcp').read_text().splitlines()[1:])
        if action != 'stop':
            ask(server, 'private' if action == 'start' else action)
            data = snapshots(server)
            if action == 'start':
                assert data == initial
            else:
                transition(current, data)
                digests.append(data['ETH/USD']['chart'])
            current = data
        browser.sendall((token+':ok').encode())
    phase('render')
    expect(browser, MODE)
    for value in digests:
        assert re.fullmatch('[0-9a-f]{64}',value)
        expect(browser, value)
    timer = receive(browser)
    assert re.fullmatch('[0-9]{5}', timer) and 55000 <= int(timer) <= 75000
    expect(browser, 'complete')
    assert browser.recv(256) == b''
    phase('timer:'+timer)
    phase('shutdown')
    ask(chart, 'finish')
    ask(server, 'finish')


import subprocess
import tempfile


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_for(action, seconds=45):
    until = time.monotonic() + seconds
    last = None
    while time.monotonic() < until:
        try:
            value = action()
            if value:
                return value
        except (OSError, ValueError, KeyError) as error:
            last = error
        time.sleep(.2)
    raise ObservationTimeout()


class ObservationTimeout(AssertionError):
    pass


class Browser:
    def __init__(self, url):
        self.ws = connect(url, proxy=None, origin="http://localhost", max_size=32_000_000)
        self.sequence = 0
        self.network_valid = True
        self.ui_request = self.stream_socket = False

    @staticmethod
    def unique(fields):
        obj = dict(fields)
        assert len(obj) == len(fields)
        return obj

    def observe(self, message):
        event = message.get('method')
        if event not in ('Network.requestWillBeSent', 'Network.webSocketCreated'):
            return
        assert 'id' not in message and 'sessionId' not in message
        params = message['params']
        assert type(params) is dict
        ident = params['requestId']
        assert type(ident) is str and ident and ident.isprintable() and not ident.isspace()
        if event == 'Network.webSocketCreated':
            assert 'request' not in params and params['url'] == 'ws://wp07-ui:8501/_stcore/stream'
            self.stream_socket = True
            return
        assert 'url' not in params and type(params['request']) is dict
        assert re.fullmatch('[A-Z]+', params['request']['method'])
        url = params['request']['url']
        assert type(url) is str and url and url.isprintable() and not url.isspace()
        # Internal sandbox/inline resources are not positive UI evidence.
        if url.startswith(('chrome://', 'chrome-untrusted://', 'data:', 'blob:http://wp07-ui:8501/')) or url == 'about:blank':
            return
        assert url.startswith('http://wp07-ui:8501/') and not any(c.isspace() for c in url)
        if url == 'http://wp07-ui:8501/' and params['request']['method'] == 'GET':
            self.ui_request = True

    def finish_network(self):
        # Process queued events through a fresh response on this target's own CDP connection.
        assert self.js('location.origin') == 'http://wp07-ui:8501'
        assert self.network_valid and self.ui_request and self.stream_socket

    def call(self, method, **params):
        self.sequence += 1
        ticket = self.sequence
        self.ws.send(json.dumps(dict(id=ticket, method=method, params=params)))
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            raw = self.ws.recv(timeout=max(.1, deadline - time.monotonic()))
            try:
                message = json.loads(raw, object_pairs_hook=self.unique)
                assert type(message) is dict
                if 'method' in message:
                    assert type(message['method']) is str and message['method'] and 'id' not in message
                    self.observe(message)
                    continue
                assert type(message.get('id')) is int
            except (ValueError, TypeError, KeyError, AssertionError):
                self.network_valid = False
                raise AssertionError('Invalid CDP evidence') from None
            if message.get("id") == ticket:
                if "error" in message:
                    raise AssertionError("CDP command failed")
                return message.get("result", {})
        raise TimeoutError("CDP command deadline: " + method)

    def js(self, expression):
        result = self.call("Runtime.evaluate", expression=expression, returnByValue=True)
        if "exceptionDetails" in result:
            raise AssertionError(result["exceptionDetails"])
        return result["result"].get("value")

    def key(self, name):
        self.call("Input.dispatchKeyEvent", type="keyDown", key=name)
        self.call("Input.dispatchKeyEvent", type="keyUp", key=name)

    def select(self, label, value):
        self.call('Page.bringToFront')
        rect = self.js("""(()=>{const w=[...document.querySelectorAll('[data-testid="stSelectbox"]')].find(e=>e.textContent.includes(%s));const e=w?.querySelector('button');if(!e)return null;e.scrollIntoView({behavior:'instant',block:'center'});const b=e.getBoundingClientRect();return {x:b.x+b.width/2,y:b.y+b.height/2}})()""" % json.dumps(label))
        time.sleep(.35)
        rect = self.js("""(()=>{const w=[...document.querySelectorAll('[data-testid="stSelectbox"]')].find(e=>e.textContent.includes(%s));const e=w?.querySelector('button[aria-label=\"Open\"]');if(!e)return null;const b=e.getBoundingClientRect();return {x:b.x+b.width/2,y:b.y+b.height/2}})()""" % json.dumps(label))
        assert rect, "Selectbox button unavailable: " + label
        self.call('Input.dispatchMouseEvent', type='mouseMoved', **rect)
        self.call('Input.dispatchMouseEvent', type='mousePressed', **rect, button='left', clickCount=1)
        self.call('Input.dispatchMouseEvent', type='mouseReleased', **rect, button='left', clickCount=1)
        time.sleep(.6)
        option = wait_for(lambda: self.js("""(()=>{const e=[...document.querySelectorAll('[role="option"]')].find(e=>e.textContent.trim()===%s);if(!e)return null;const b=e.getBoundingClientRect();return {x:b.x+b.width/2,y:b.y+b.height/2}})()""" % json.dumps(str(value))), seconds=5)
        assert option, "Option unavailable after bounded browser interaction: " + str(value)
        self.call('Input.dispatchMouseEvent', type='mousePressed', **option, button='left', clickCount=1)
        self.call('Input.dispatchMouseEvent', type='mouseReleased', **option, button='left', clickCount=1)
        time.sleep(.7)

    def graph(self):
        return self.js("""(()=>{const walk=r=>{let g=r.querySelector('[data-viewport-chart]');
          if(g&&g.data)return g;for(const e of r.querySelectorAll('*'))if(e.shadowRoot){g=walk(e.shadowRoot);if(g)return g}};
          const g=walk(document);if(!g)return null;return {instrument:g.dataset.instrument,
          traces:g.data.map(t=>({name:t.name,type:t.type,rows:t.x?.length})),
          x:g.layout.xaxis.range,y:g.layout.yaxis.range,loading:g.dataset.loading,
          identity:JSON.parse(g.dataset.identity),renders:g.dataset.renders,renderMs:g.dataset.renderMs,
          candleTimes:g.data[0].x,closes:g.data[0].close,
          overlays:g.data.filter(t=>t.type==='scatter').map(t=>({name:t.name,y:t.y,connectgaps:t.connectgaps})),
          shapes:g.layout.shapes||[],listeners:g._ev?._events?.plotly_relayout?.length||null,
          modebar:!!g.querySelector('.modebar'),width:g.getBoundingClientRect().width}})()""")

    def graph_js(self, expression):
        return self.js("""(()=>{const walk=r=>{let g=r.querySelector('[data-viewport-chart]');if(g&&g.data)return g;for(const e of r.querySelectorAll('*'))if(e.shadowRoot){g=walk(e.shadowRoot);if(g)return g}};const g=walk(document);return """ + expression + "})()")

    def drag(self):
        rect = self.graph_js("(()=>{g.scrollIntoView({behavior:'instant',block:'center'});const b=g.querySelector('.nsewdrag').getBoundingClientRect();return {x:b.x,y:b.y,w:b.width,h:b.height}})()")
        x, y = rect['x'] + rect['w']*.4, rect['y'] + rect['h']*.4
        self.call('Input.dispatchMouseEvent', type='mouseMoved', x=x, y=y)
        self.call('Input.dispatchMouseEvent', type='mousePressed', x=x, y=y, button='left', clickCount=1)
        self.call('Input.dispatchMouseEvent', type='mouseMoved', x=x+rect['w']*.15, y=y+rect['h']*.15, button='left', buttons=1)
        self.call('Input.dispatchMouseEvent', type='mouseReleased', x=x+rect['w']*.15, y=y+rect['h']*.15, button='left', clickCount=1)
        self.graph_js("(()=>{window.wp07OldIntent=g.dataset.pendingIntent;window.wp07Slot=Object.keys(sessionStorage).find(k=>k.startsWith('research-chart-intent-')&&k.endsWith('ETH/USD'));return true})()")

    def click(self, label):
        self.call('Page.bringToFront')
        rect = self.js("""(()=>{const es=[...document.querySelectorAll('button,label')];const e=es.find(e=>e.innerText.trim()===%s)||es.find(e=>e.innerText.trim().startsWith(%s));if(!e)return null;e.scrollIntoView({behavior:'instant',block:'center'});const b=e.getBoundingClientRect();return {x:b.x+b.width/2,y:b.y+b.height/2}})()""" % (json.dumps(label),json.dumps(label)))
        assert rect, "Control not found: " + label
        self.call('Input.dispatchMouseEvent', type='mouseMoved', **rect)
        self.call('Input.dispatchMouseEvent', type='mousePressed', **rect, button='left', clickCount=1)
        self.call('Input.dispatchMouseEvent', type='mouseReleased', **rect, button='left', clickCount=1)


def chart_digest(graph):
    assert len(graph['candleTimes']) == len(graph['closes']) == 1000
    rows = [(stamp, float(value).hex()) for stamp, value in zip(graph['candleTimes'], graph['closes'])]
    return hashlib.sha256(json.dumps([graph['identity'], rows], sort_keys=True).encode()).hexdigest()


def paired_matrix(browser, discovery, url, lifecycle, result, final_observations):
    from datetime import datetime, timedelta
    from decimal import Decimal

    def preset(page, count):
        def matches():
            graph = page.graph()
            if not graph or len(graph['candleTimes']) != 1000:
                return False
            left, right = (datetime.fromisoformat(v.rstrip('Z')) for v in graph['x'])
            stamps = graph['candleTimes']
            return (left == datetime.fromisoformat(stamps[-count].rstrip('Z')) and
                    right == datetime.fromisoformat(stamps[-1].rstrip('Z')) + timedelta(minutes=1))
        wait_for(matches, seconds=8)

    def compare(graph):
        rows = browser.js("""Array.from(document.querySelectorAll(
            '.st-key-r115_candle_comparison table tr'),r=>Array.from(r.cells,c=>c.innerText.trim()))""")
        table = {row[0]: row[1:] for row in rows if row}
        assert table['UTC'] == [graph['candleTimes'][0], graph['candleTimes'][-1]]
        a, b = map(Decimal, table['Close'])
        assert [float(a), float(b)] == [graph['closes'][0], graph['closes'][-1]]
        assert Decimal(table['Close difference (B minus A)'][0]) == b - a
        assert Decimal(table['Close change % ((B minus A) / A close * 100)'][0]) == (
            (b-a)*100/a).quantize(Decimal('0.000001'))
        return b

    def text():
        return browser.js('document.body.innerText')

    control = discovery.target()
    context = control.call('Target.createBrowserContext')['browserContextId']
    target = control.call('Target.createTarget', url='about:blank', browserContextId=context)['targetId']
    second = discovery.target(target)
    try:
        second.call('Network.enable')
        second.call('Page.navigate', url=url)
        fresh = wait_for(second.graph)
        assert fresh['instrument'] == 'BTC/USD' and len(fresh['candleTimes']) == 1000
        preset(second, 300)
        second.select('Retained candles', 100)
        preset(second, 100)
        browser.call('Page.bringToFront')
        assert browser.graph()['instrument'] == 'ETH/USD'
        for count in (100, 1000, 300):
            browser.select('Retained candles', count)
            preset(browser, count)
            preset(second, 100)
            assert second.graph()['instrument'] == 'BTC/USD'
        result['cases']['presets_sessions'] = 'PASS'
        before = browser.graph()
        assert before['shapes'] and len(before['candleTimes']) == 1000
        assert chart_digest(before) == result['charts']['eth']
        assert chart_digest(fresh) == result['charts']['btc']
        close = compare(before)
        browser.drag()
        wait_for(lambda: browser.graph()['x'] != before['x'])
        time.sleep(1)
        zoom = browser.graph()['x']
        lifecycle('revised')
        browser.click('Refresh')
        wait_for(lambda: browser.graph()['identity'] != before['identity'])
        revised = browser.graph()
        assert revised['candleTimes'] == before['candleTimes'] and revised['x'] == zoom
        assert compare(revised) != close
        result['charts']['revised'] = chart_digest(revised)
        assert second.graph()['identity'] == fresh['identity']
        result['cases']['revision_comparison_viewport'] = 'PASS'
        lifecycle('expired')
        browser.click('Refresh')
        wait_for(lambda: 'Historical viewport expired from retained history' in text())
        expired = wait_for(lambda: (g if (g:=browser.graph()) and g['identity'] != revised['identity'] else None))
        assert expired['candleTimes'][0] > revised['candleTimes'][-1] and expired['x'] == zoom
        compare(expired)
        result['charts']['expired'] = chart_digest(expired)
        browser.click('Return to Live')
        preset(browser, 300)
        assert 'Historical viewport expired' not in text()
        result['cases']['retention_expiry'] = 'PASS'
        toggle = """document.querySelector('input[aria-label="Refresh every 60 seconds while this page is open"]')"""
        browser.js(toggle + '.click()')
        wait_for(lambda: browser.js(toggle + '.checked'))
        time.sleep(1)
        sync = next(line for line in text().splitlines() if line.startswith('Transformation date:'))
        assert 'Last successful sync:' in sync
        began = time.monotonic()
        wait_for(lambda: any(line.startswith('Transformation date:') and 'Last successful sync:' in line
                             and line.split('Last successful sync:')[-1] != sync.split('Last successful sync:')[-1]
                             for line in text().splitlines()), seconds=75)
        elapsed = time.monotonic() - began
        assert 55 <= elapsed <= 75
        result['timer_ms'] = int(elapsed*1000)
        browser.js(toggle + '.click()')
        assert browser.graph()['identity'] == expired['identity']
        result['cases']['real_timer'] = 'PASS'
        final_observations()
        browser.finish_network()
        second.finish_network()
    finally:
        second.ws.close()
        control.call('Target.disposeBrowserContext', browserContextId=context)
        control.ws.close()


# Browser-only FD 4 is a separate one-way diagnostic path. Never send exception
# text, endpoints, process arguments, profile contents or arbitrary CDP values.
detail = 'adapter'
reported = False


def checkpoint(name):
    global detail
    detail = name
    message = name.encode('ascii')
    assert os.write(4, message) == len(message)


def failure(error, process=None):
    global reported
    if reported:
        return
    reported = True
    status = process.poll() if process is not None else None
    code = 'unknown'
    if isinstance(error, PermissionError):
        code = 'denied'
    elif isinstance(error, FileNotFoundError):
        code = 'missing'
    elif isinstance(error, (TimeoutError, sp.TimeoutExpired, ObservationTimeout)):
        code = 'timeout'
    elif isinstance(error, (ConnectionError, EOFError)):
        code = 'closed'
    elif isinstance(error, OSError):
        code = 'os_error'
    elif isinstance(error, (ValueError, KeyError, TypeError, StopIteration)):
        code = 'malformed'
    elif isinstance(error, ImportError):
        code = 'import_error'
    elif isinstance(error, AssertionError):
        code = 'mismatch'
    message = ('fail:%s:%s:%s' % (detail, code, 'na' if status is None else status)).encode('ascii')
    assert os.write(4, message) == len(message)


class Discovery:
    def __init__(self, process, port):
        self.process = process
        self.addr = '127.0.0.1:%d' % port
        self.local = '0100007F:%04X' % port
        self.inode = None

    def owner(self):
        # Check the listener inode against the launched browser's open sockets.
        assert self.process.poll() is None
        root = Path('/proc')/str(self.process.pid)
        rows = (root/'net/tcp').read_text().splitlines()[1:]
        listeners = [r[9] for r in map(str.split, rows) if r[1]==self.local and r[3]=='0A']
        if not listeners and not self.inode:
            raise ConnectionRefusedError
        inode, = listeners
        assert int(inode)>0 and self.inode in (None,inode)
        for fd in (root/'fd').iterdir():
            try:
                if os.readlink(fd)=='socket:['+inode+']':
                    break
            except FileNotFoundError:
                continue
        else:
            raise AssertionError
        self.inode = inode

    def target(self, page=None):
        # Direct HTTP, no redirects. Pinned sync WebSocket client uses proxy=None.
        import http.client, contextlib
        self.owner()
        with contextlib.closing(http.client.HTTPConnection(self.addr,timeout=2)) as httpc:
            httpc.request('GET','/json/version' if page is None else '/json')
            with httpc.getresponse() as reply:
                assert reply.status == 200
                data = reply.read(65537)
                assert len(data)<65537 and reply.length in (0,None)
                obj = json.loads(data,object_pairs_hook=Browser.unique)
        if page is None:
            path = 'browser/[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}'
        else:
            assert type(obj) is list and type(page) is str
            obj, = [t for t in obj if t['type']=='page' and (not page or t['id']==page)]
            assert not page or page==obj['id']
            path = 'page/'+obj['id']
            assert re.fullmatch('page/[A-F0-9]{32}',path)
        url = obj['webSocketDebuggerUrl']
        assert re.fullmatch(re.escape('ws://'+self.addr+'/devtools/')+path,url)
        self.owner()
        result = Browser(url)
        self.owner()
        return result

    def census(self, control):
        self.owner()
        roles = {}
        rows = control.call('SystemInfo.getProcessInfo')['processInfo']
        assert type(rows) is list and 1 <= len(rows) <= 256
        for row in rows:
            pid,role = row['id'],row['type']
            assert type(pid) is int and pid>0 and pid not in roles
            assert type(role) is str and role.strip()==role and role
            assert role.lower() not in ('browser','renderer') or role==role.lower()
            roles[pid] = role
        assert [p for p in roles if roles[p]=='browser']==[self.process.pid]
        ids = {p for p in roles if roles[p]=='renderer'}
        assert ids
        return ids


def renderer_args(raw, stat, scan):
    global detail
    rf = 'rf1' if scan == 1 else 'rf2'
    detail = rf+'u_stat'
    a,b,c,d = map(int,stat[45:49])
    detail = rf+'u_bounds'
    assert 0<a<b==c<d and raw.endswith(b'\0')
    args = raw[:-1].split(b'\0')
    if len(args)==1:
        # Chromium snprintf capacity and Linux proctitle page limit.
        form = rf+'j_'
        detail = form+'cap'
        assert len(raw)<min(d-a-1,4096)
        args = args[0].split(b' ')
    else:
        form = rf+'a_'
        detail = form+'len'
        assert len(raw)==b-a
    detail = form+'prefix'
    assert args[:2]==[CHROME,b'--type=renderer']
    detail = form+'token'
    assert all(x and re.fullmatch(rb'[!-~]+',x) for x in args)
    for arg in args[2:]:
        detail = form+'switch'
        assert arg.startswith(b'--')
        detail = form+'forbid'
        assert not arg.startswith((b'--type', b'--no-sandbox', b'--disable-seccomp-filter-sandbox',
                                   b'--disable-namespace-sandbox', b'--allow-sandbox-debugging'))


CHROME = b'/opt/google/chrome/chrome'


def prove(discovery,control,stack):
    import select
    global detail
    launcher = discovery.process.pid
    proc = Path('/proc')
    poll = select.poll()
    pins = {}

    def inspect(pid, scan):
        global detail
        detail = 'renderer_identity'
        if pid not in pins:
            fd = os.pidfd_open(pid)
            stack.callback(os.close,fd)
            poll.register(fd,select.POLLIN)
            directory = os.open(proc/str(pid),os.O_DIRECTORY)
            stack.callback(os.close,directory)
            pins[pid] = proc/'self/fd'/str(directory)
        path = pins[pid]
        assert path.samefile(proc/str(pid)) and (path/'exe').samefile(Path(CHROME.decode()))
        raw_stat = (path/'stat').read_bytes()
        assert raw_stat.startswith(('%d (' % pid).encode())
        stat = raw_stat.rsplit(b') ',1)[1].split()
        assert stat[0] not in (b'Z',b'X') and int(stat[19])>0
        raw = (path/'cmdline').read_bytes()
        if pid in ids:
            detail = 'renderer_flags'
            renderer_args(raw,stat,scan)
        detail = 'proc_status'
        fields = {}
        for line in (path/'status').read_text().splitlines():
            name, sep, value = line.partition(':')
            assert sep and name not in fields
            fields[name] = value.split()
        assert fields['Pid']==fields['NSpid'][:1]==[str(pid)]
        assert fields['PPid']==[stat[1].decode()]
        detail = 'renderer_uid'
        assert fields['Uid']==['12003']*4
        detail = 'renderer_filter'
        assert fields['NoNewPrivs']==['1'] and fields['Seccomp']==['2']
        count, = fields['Seccomp_filters']
        assert count.isdecimal() and int(count)>0
        ns = fields['NSpid']
        detail = 'renderer_nspid'
        assert all(x.isdecimal() and int(x)>0 for x in ns)
        detail = 'renderer_namespace'
        spaces = tuple((path/'ns'/n).stat().st_ino for n in ('pid','net'))
        return int(stat[1]),int(count),ns,spaces,stat[19],stat[45:49],raw

    def snapshot(scan):
        global detail
        detail = 'renderer_cmd'
        found = {}
        for path in proc.iterdir():
            if path.name.isdecimal():
                cmd = (path/'cmdline').read_bytes()
                if b'--type=renderer' in re.split(rb'[\0 ]',cmd):
                    found[int(path.name)] = cmd
        detail = 'renderer_count'
        assert found.keys()==ids
        seen = {launcher:inspect(launcher,scan)}
        _,base,ns,spaces,*_ = seen[launcher]
        assert ns==[str(launcher)]
        for pid in ids:
            seen[pid] = inspect(pid,scan)
            assert seen[pid][-1]==found[pid]
            parent,count,ns,child,*_ = seen[pid]
            detail = 'renderer_filter'
            assert count>base
            detail = 'renderer_nspid'
            assert len(ns)>1
            detail = 'renderer_namespace'
            assert all(a>0 and b>0 and a!=b for a,b in zip(spaces,child))
            detail = 'renderer_ancestry'
            for _ in range(16):
                if parent==launcher:
                    break
                assert parent>1
                assert parent not in ids
                current = inspect(parent,scan)
                assert seen.get(parent,current)==current
                seen[parent] = current
                parent = seen[parent][0]
            assert parent==launcher
        return seen

    detail = 'renderer_count'
    # Keep every process pinned across both reads and the second CDP census.
    ids = discovery.census(control)
    before = snapshot(1)
    detail = 'renderer_count'
    assert discovery.census(control)==ids
    after = snapshot(2)
    detail = 'renderer_identity'
    discovery.owner()
    assert before==after and not poll.poll(0)


def sandbox_status(browser, process, discovery):
    import re
    global detail
    checkpoint('status_page')
    browser.call('Page.navigate', url='chrome://sandbox/')
    status = wait_for(lambda: browser.js('document.body.innerText') if
                      browser.js("document.body.innerText.includes('Seccomp-BPF')") else None, seconds=10)
    checkpoint('status_rows')
    for feature, field in zip(('PID namespaces', 'Network namespaces', 'Seccomp-BPF sandbox'),
                              ('pid', 'net', 'bpf'), strict=True):
        # Chrome also reports a distinct TSYNC row. Never accept two answers for one capability.
        rows = [line.strip() for line in status.splitlines()
                if feature.casefold() in line.casefold() and not
                re.fullmatch(r'Seccomp-BPF sandbox supports TSYNC\s+(Yes|No)', line.strip())]
        denied = len(rows) == 1 and re.fullmatch(re.escape(feature) + r'\s+No', rows[0])
        detail = field + ('_no' if denied else '_parse')
        assert len(rows) == 1 and re.fullmatch(re.escape(feature) + r'\s+Yes', rows[0])
    checkpoint('renderer_page')
    browser.call('Page.navigate', url='data:text/html,<title>renderer-ready</title>')
    wait_for(lambda: browser.js('document.title') == 'renderer-ready', seconds=5)
    assert process.poll() is None and os.getuid() == 12003
    checkpoint('renderer_scan')
    import contextlib
    with contextlib.ExitStack() as stack:
        control = discovery.target()
        stack.callback(control.ws.close)
        prove(discovery,control,stack)


def render():
    global connect, detail
    checkpoint('isolation')
    assert __debug__ and os.getuid() == 12003 and 'AIQ_RESEARCH_API_KEY' not in os.environ
    assert all(not os.path.exists(p) for p in ('/state','/build/secret','/api','/verify','/ui'))
    checkpoint('client')
    sys.path.insert(0,'/client')
    from websockets.sync.client import connect
    from websockets import __version__
    assert __version__ == '15.0.1'
    channel = packet(3)
    channel.settimeout(120)
    checkpoint('filter')
    baseline()
    checkpoint('profile')
    url = 'http://wp07-ui:8501'
    output = Path(tempfile.mkdtemp(prefix='render-'))
    result = dict(PUBLIC_RUNTIME_VERIFIED=False,mode=MODE,cases={})
    process = browser = None
    sequence = 0

    def lifecycle(action):
        nonlocal sequence
        exchange(channel, action, sequence)
        sequence += 1

    try:
        chrome_port = port()
        chrome = Path('/opt/google/chrome/chrome')
        checkpoint('chrome_exec')
        process = subprocess.Popen([str(chrome), '--headless=new', '--disable-gpu', '--no-first-run',
            '--disable-background-networking', '--disable-component-update', '--disable-sync',
            '--remote-allow-origins=http://localhost', '--user-data-dir='+str(output/'profile'),
            '--remote-debugging-address=127.0.0.1', '--remote-debugging-port='+str(chrome_port), 'about:blank'],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True,
            env=dict(os.environ))
        checkpoint('cdp_wait')
        discovery = Discovery(process,chrome_port)
        wait_for(lambda: discovery.owner() or True)
        checkpoint('cdp_connect')
        browser = discovery.target('')
        browser.call('Page.enable'); browser.call('Network.enable')
        checkpoint('cdp_version')
        result['browser'] = browser.call('Browser.getVersion')['product']

        checkpoint('version')
        assert result['browser'].endswith('/159.0.8154.112')
        sandbox_status(browser, process, discovery)
        checkpoint('ready_send')
        channel.sendall(b'ready')
        checkpoint('ready_receive')
        key_hash = receive(channel)
        assert re.fullmatch('[0-9a-f]{64}',key_hash)
        checkpoint('navigation')
        browser.call('Page.navigate', url=url)
        graph = wait_for(browser.graph)
        assert graph['instrument']=='BTC/USD' and len(graph['candleTimes'])==1000
        assert any('SMA20' in (t['name'] or '') for t in graph['traces'])
        assert graph['loading']=='verified' and graph['modebar']
        result['cases']['BTC_actual_component'] = 'PASS'
        browser.select('Retained candles', 1000)
        assert len(browser.graph()['candleTimes'])==1000 and browser.graph()['shapes']
        result['cases']['bounded_retention_and_gap'] = 'PASS'
        browser.click('Technical Analysis'); time.sleep(.5); browser.select('Research panel', 'RSI14'); browser.key('Escape')
        wait_for(lambda: any('RSI14' in (t['name'] or '') for t in browser.graph()['traces']))
        result['cases']['supplied_RSI'] = 'PASS'
        browser.click('ETH/USD')
        eth = wait_for(lambda: (g if (g:=browser.graph()) and g['instrument']=='ETH/USD' else None))
        assert len(eth['candleTimes'])==1000
        result['cases']['ETH_actual_component'] = 'PASS'
        lifecycle('stop')
        browser.click('Refresh')
        wait_for(lambda: 'Disconnected - showing last-known' in browser.js('document.body.innerText'))
        assert browser.graph()['closes']==eth['closes']
        result['cases']['research_outage_last_good'] = 'PASS'
        lifecycle('start'); time.sleep(2); browser.click('Refresh')
        wait_for(lambda: 'Connected |' in browser.js('document.body.innerText'))
        assert browser.graph()['closes']==eth['closes']
        result['cases']['restart_reconnect'] = 'PASS'

        result['charts'] = dict(btc=chart_digest(graph), eth=chart_digest(eth))

        def final_observations():
            text = browser.js('document.body.innerText')
            assert 'Transformed educational values' in text
            visible = text + json.dumps(browser.graph())
            assert not any(hashlib.sha256(token.encode()).hexdigest() == key_hash
                           for token in re.findall(r'(?=([A-Za-z0-9+/]{43}=))', visible))
            assert browser.graph_js('g.dataset.plotlyVersion')
            browser.graph_js("(()=>{g.scrollIntoView({behavior:'instant',block:'center'});return true})()")
            png = base64.b64decode(browser.call('Page.captureScreenshot', format='png')['data'],validate=True)
            assert png.startswith(b'\x89PNG\r\n\x1a\n')

        paired_matrix(browser, discovery, url, lifecycle, result, final_observations)
        assert browser.network_valid
        result['cases']['no_CDN_or_browser_upstream'] = 'PASS'
        assert sequence == len(ACTIONS) and result['cases'] == dict.fromkeys(CASES,'PASS')
        assert process.poll() is None
        checkpoint('chrome_close')
    except BaseException as error:
        failure(error, process)
        raise
    finally:
        if browser:
            try:
                browser.call('Browser.close')
            except Exception:
                pass
            browser.ws.close()
        if process:
            try:
                assert process.wait(10) == 0
            except BaseException as error:
                failure(error, process)
                raise
    assert browser.network_valid
    checkpoint('results')
    channel.sendall(MODE.encode())
    for name in ('btc','eth','revised','expired'):
        channel.sendall(result['charts'][name].encode())
    channel.sendall(str(result['timer_ms']).encode())
    channel.sendall(b'complete')
    channel.shutdown(socket.SHUT_WR)
    assert channel.recv(256) == b''


if __name__ == '__main__':
    role = sys.argv[1]
    if role == 'browser':
        checkpoint('adapter')
    try:
        assert __debug__ and os.getuid() == dict(acquire=1654,prepare=1654,api=1654,ui=12002,verify=12004,browser=12003)[role]
        if role not in ('acquire','prepare'):
            assert sys.version_info[:3] == (3,13,18)
        dict(acquire=acquire,prepare=prepare,api=api,ui=ui,verify=verify,browser=render)[role]()
        if role == 'browser':
            checkpoint('done')
    except BaseException as error:
        if role == 'browser':
            failure(error)
        raise
