"""Manual hosted synthetic API and server protocol screen. No browser acceptance."""
import base64
import hashlib
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.request
import uuid
from pathlib import Path

ROOT = Path.cwd()
TEST = ROOT / 'tests/runtime/release_1_15'
LOCK = json.loads((TEST/'p1_dependency_locks.json').read_bytes())
OWNER = 'api-ui-' + uuid.uuid4().hex
LABEL = 'aiq.owner=' + OWNER
DOCKER = ['docker', '--host', 'unix:///var/run/docker.sock']
START = time.monotonic() - (time.time() - int(sys.argv[1]))
MIB = 1024**2
owned = []
pulled = {}
images = {}
phase = 'admission'
bounded = []
scratch = ROOT / '.api-ui'
fixture = scratch / 'work/export'
deadline = START + 1190
success = False

# Retain the paired launcher API assertions and bind every projected OHLC value.
probe = r"""import os,json,urllib.request,urllib.error,ssl,time,sys
sys.path.insert(0,"/app/python/presentation")
from research_snapshot_client import ResearchSnapshotClient,SnapshotUnavailable
base='https://wp07-research:52731';key=os.environ['AIQ_RESEARCH_API_KEY'];ca='/ca.pem'
client=ResearchSnapshotClient(base,key,ca_file=ca)
results={};latency={}
assert os.getuid()==12002 and not any("TWELVE" in k.upper() or "HMAC" in k.upper() for k in os.environ)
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


def archive(folder,uid,prefix=None):
    b=io.BytesIO()
    with tarfile.open(fileobj=b,mode='w') as t:
        for p in [folder,*folder.iterdir()]:
            assert not p.is_symlink()
            info=t.gettarinfo(str(p),arcname=(prefix or '.') if p==folder else ((prefix+'/') if prefix else '')+p.name)
            info.uid=info.gid=uid;info.uname=info.gname='';info.mode=0o700 if p.is_dir() else 0o600
            if p.is_file():
                with p.open('rb') as f:t.addfile(info,f)
            else:t.addfile(info)
    return b.getvalue()

modules=['realtime_financial_visualization.py','research_chart.py','research_snapshot_client.py','research_chart_component.js','research_chart_component.html','visualization_read_model.py','historical_market_bridge.py','local_synthetic_chart.py','immutable_synthetic_chart.py','public_preview_api.py']


def check(condition):
    if not condition:
        raise RuntimeError('gate')


def emit(event):
    print('API_UI ' + event, flush=True)


def remaining():
    seconds = deadline - time.monotonic()
    check(seconds > 0)
    return seconds


def run(*args, data=None, limit=30, accept=(0,), raw=False):
    if phase == 'cleanup':
        remaining()
        limit = min(limit, 1.5)
    env = {k: os.environ[k] for k in ('PATH', 'HOME', 'LC_ALL') if k in os.environ}
    for key in ('AIQ_RESEARCH_API_KEY',):
        if args[0] == 'create' and key in args:
            env[key] = os.environ[key]
    env['TMPDIR'] = str(scratch)
    with tempfile.NamedTemporaryFile(dir=scratch) as output:
        proc = subprocess.Popen(DOCKER + list(args), env=env, stdin=subprocess.PIPE if data else subprocess.DEVNULL,
                                stdout=output, stderr=subprocess.STDOUT if args[0] == "logs" else subprocess.DEVNULL, start_new_session=True)
        try:
            proc.communicate(data, timeout=min(limit, remaining()))
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
        check(proc.returncode in accept and output.tell() <= 4*MIB)
        output.seek(0)
        text = output.read().decode()
        return text if raw else text.strip()


def inspect(kind, name):
    records = json.loads(run(kind, 'inspect', name))
    check(type(records) is list and len(records) == 1 and type(records[0]) is dict)
    return records[0]


# Ordinary, same-UID exec only. A worker keeps sampling during blocking reads,
# waits and API probes. The existing half-second alarm checks its heartbeat.
watch = None
peak_kib = 0


def live_size(name, limit=2):
    raw = run('exec', name, 'du', '-sk', '--', '/private/data', limit=limit, raw=True)
    match = re.fullmatch(r'([1-9][0-9]{0,4})\t/private/data\n', raw)
    check(match and int(match[1]) <= 65536)
    return int(match[1])


class StoreWatch:
    def __init__(self, name, started):
        self.name = name
        self.last = started
        self.observation = threading.Lock()
        self.stop = threading.Event()
        self.worker = threading.Thread(target=self.loop)
        self.sample()
        self.worker.start()

    def sample(self, census=False):
        # Only our own du is serialized with top. Never filter process rows.
        # Allow a pending two-second du to finish. Reserve at most 2.4 seconds
        # for the three census commands, with freshness checked on both sides.
        started = time.monotonic()
        check(self.observation.acquire(timeout=2.1 if census else 2.6))
        try:
            self.healthy()
            if not census:
                self._measure(2)
                return
            self._measure(.8)
            top = run('top', self.name, '-eo', 'pid,user,args', limit=.8)
            self._measure(.8)
            check(time.monotonic() - started <= 5)
            check(len(top.splitlines()) == 2 and 'dotnet' in top)
        finally:
            self.observation.release()

    def _measure(self, limit):
        global peak_kib
        began = time.monotonic()
        amount = live_size(self.name, limit)
        check(time.monotonic() - self.last <= 5)
        peak_kib = max(peak_kib, amount)
        self.last = began

    def loop(self):
        try:
            while not self.stop.wait(1):
                self.sample()
        except BaseException:
            self.failed = True

    def healthy(self):
        check(not getattr(self, 'failed', False) and time.monotonic() - self.last <= 5)

    def close(self):
        self.stop.set()
        self.worker.join(3)
        check(not self.worker.is_alive())
        self.healthy()
        self.sample()


def activate(name):
    global watch
    check(watch is None)
    began = time.monotonic()
    run('start', name, limit=4)
    watch = StoreWatch(name, began)


def deactivate(name, abrupt=False):
    global watch
    check(watch.name == name)
    watch.close()
    if abrupt:
        run('kill', '--signal', 'KILL', name)
    else:
        run('stop', '-t', '5', name)
    check(finished(name))
    watch.healthy()
    watch = None


def monitor(*_):
    remaining()
    if phase != 'cleanup':
        if watch is not None:
            watch.healthy()
        control = ROOT.parent/'control'
        check(not (control/'failed').exists())
        check(0 <= time.monotonic() - float((control/'pulse').read_text()) <= 12)
        for path, cap in bounded:
            if path.exists():
                check(sum(p.lstat().st_blocks*512 for p in path.rglob('*')) <= cap)


def package(url, dest, digest, size):
    check(url.startswith('https://api.nuget.org/v3-flatcontainer/'))
    checksum = hashlib.sha512() if len(digest) == 88 else hashlib.sha256()
    with urllib.request.urlopen(url, timeout=min(45, remaining())) as response, dest.open('xb') as out:
        check(response.geturl().startswith('https://'))
        while block := response.read(128*1024):
            check(out.tell() + len(block) <= size)
            out.write(block)
            checksum.update(block)
    actual = base64.b64encode(checksum.digest()).decode() if len(digest) == 88 else checksum.hexdigest()
    check(actual == digest)


def dependencies():
    global phase
    phase = 'images'
    existing = set(run('image', 'ls', '--no-trunc', '-q').splitlines())
    for role, (repo, manifest, config) in LOCK['images'].items():
        ref = repo + '@sha256:' + manifest
        if not {'sha256:' + manifest, 'sha256:' + config} & existing:
            pulled[ref] = {'sha256:' + manifest, 'sha256:' + config}
        run('pull', '--platform=linux/amd64', ref, limit=180)
        meta = inspect('image', ref)
        check(meta['Os'] == 'linux' and meta['Architecture'] == 'amd64')
        check(any(d.endswith('@sha256:' + manifest) for d in meta['RepoDigests']))
        check(meta['Id'] in ('sha256:' + manifest, 'sha256:' + config))
        images[role] = ref
        emit(role + ' manifest=' + manifest + ' id=' + meta['Id'])
    phase = 'offline_feed'
    feed = scratch/'feed'
    feed.mkdir()
    check(len(LOCK['packages']) == 22 and len(LOCK['locks']) == 5)
    for name, digest in LOCK['packages'].items():
        package('https://api.nuget.org/v3-flatcontainer/' + name, feed/Path(name).name, digest, 80*MIB)
    work = scratch/'work'
    work.mkdir()
    for name in ['Directory.Build.props', 'Directory.Build.targets', 'Directory.Packages.props', 'global.json']:
        shutil.copyfile(ROOT/name, work/name)
    for name, lock in LOCK['locks'].items():
        source = Path(name).parent
        check(source.parts[0] in ('src', 'tests') and '..' not in source.parts)
        shutil.copytree(source, work/source)
        (work/name).write_text(json.dumps(lock) + '\n')

def public_copy(source, target):
    # Create readable copies of public inputs only, under our private job root.
    # Never alter permissions on the checkout, host stores or private fixture.
    check(not source.is_symlink())
    if source.is_dir():
        target.mkdir()
        for child in source.iterdir():
            public_copy(child, target/child.name)
    else:
        check(source.is_file())
        with source.open('rb') as inp, target.open('xb') as out:
            shutil.copyfileobj(inp, out)


def stage_public(source, target):
    previous = os.umask(0o022)
    try:
        public_copy(source, target)
    finally:
        os.umask(previous)
    return target


def build(role, context, file, *extra):
    # Public build contexts contain neither the fixture nor the temporary service key.
    context = stage_public(context, scratch/('public-' + role))
    tag = OWNER + ':' + role
    owned.append(('image', tag))
    run('build', '--builder', 'default', '--platform=linux/amd64', '--network=none', '--pull=false', '--label', LABEL,
        *extra, '-f', str(file), '-t', tag, str(context), limit=180)
    meta = inspect('image', tag)
    check(meta['Config']['User'] == dict(research='1654:1654', ui='12002:12002')[role])
    check(meta['Os'] == 'linux' and meta['Architecture'] == 'amd64')
    check(re.fullmatch('sha256:[0-9a-f]{64}', meta['Id']))
    images[role] = meta['Id']
    emit(role + ' id=' + images[role])


def prepare():
    global phase, service_key
    phase = 'locked_restore_export'
    work = scratch/'work'
    # Only the public, byte-checked local feed is visible to MSBuild.
    script = """
set -eu
umask 077
cp -R /source/. /workspace/job/
cd /workspace/job
test "$(dotnet --version)" = 10.0.402
tests=tests/AIQuantTradingResearch.Infrastructure.Tests
worker=src/AIQuantTradingResearch.Worker
for project in "$tests" "$worker"; do
    dotnet restore "$project" -r linux-x64 --locked-mode --source /feed -p:SelfContained=false
done
dotnet publish "$worker" -r linux-x64 --self-contained false --no-restore -c Release -o /workspace/job/research
test -f research/libe_sqlite3.so
AIQ_WP07_EXPORT=/workspace/job/export AIQ_P1_TRANSITIONS=1 dotnet test "$tests" -r linux-x64 --no-restore \
  -p:SelfContained=false -c Release --filter FullyQualifiedName=AIQuantTradingResearch.Infrastructure.Tests.ResearchSnapshotEndpointTests.ExportOwnedLinuxQualificationFixture
"""
    sdk = OWNER + '-sdk'
    # Storage boundary requires all Linux UIDs to be 1654 and a real writable
    # local filesystem. Stage a private subdirectory in a disposable volume.
    public_source = stage_public(work, scratch/'public-source')
    public_feed = stage_public(scratch/'feed', scratch/'public-feed')
    empty = scratch/'empty'
    empty.mkdir()
    vol = volume('sdk-data', empty, 1654, 'job')
    create(sdk, '--network=none', '--user', '1654:1654', '--memory=2g',
           '--memory-swap=2g', '--cpus=1', '--pids-limit=256', '--tmpfs=/tmp:rw,size=512m',
           '-v', str(public_source)+':/source:ro', '-v', str(public_feed)+':/feed:ro',
           '-v', vol+':/workspace', '-e', 'TMPDIR=/workspace/job', '-w', '/workspace/job',
           '-e', 'HOME=/tmp', '-e', 'DOTNET_CLI_TELEMETRY_OPTOUT=1', '-e', 'DOTNET_NOLOGO=1',
           '-e', 'DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE=true', '-e', 'NUGET_PACKAGES=/workspace/job/packages',
           images['sdk'], '/bin/sh', '-c', script)
    run('start', '-a', sdk, limit=360)
    check(inspect('container', sdk)['State']['ExitCode'] == 0)
    check(finished(sdk))
    for folder in ('research', 'export'):
        run('cp', sdk+':/workspace/job/'+folder, str(work/folder))
    remove('container', sdk)
    remove('volume', vol)
    for path in (public_source, public_feed, scratch/'feed'):
        shutil.rmtree(path)
    check(json.loads((fixture/'fixture.json').read_bytes()) ==
          dict(testOnly=True, rowsPerInstrument=1000, readiness400=False, readiness401=True))
    service_key = (fixture/'service.key').read_text().strip()
    check(len(base64.b64decode(service_key, validate=True)) == 32)
    os.environ['AIQ_RESEARCH_API_KEY'] = service_key
    bounded.append((fixture, 64*MIB))
    monitor()
    phase = 'app_build'
    api = scratch/'api'
    api.mkdir()
    shutil.move(work/'research', api/'research')
    sub = Path('container/release_1_15')
    (api/sub).mkdir(parents=True)
    shutil.copyfile(sub/'research-bootstrap.sh', api/sub/'research-bootstrap.sh')
    build('research', api, sub/'research-api.Dockerfile')
    chart = scratch/'chart'
    folder = Path('python/presentation')
    (chart/folder).mkdir(parents=True)
    for name in modules:
        shutil.copyfile(folder/name, chart/folder/name)
    shutil.copyfile('favicon.ico', chart/'favicon.ico')
    build('ui', chart, sub/'research-chart.Dockerfile',
          '--build-context', 'qualified_python=docker-image://' + images['venv'])


def create(name, *args):
    owned.append(('container', name))
    run('create', '--name', name, '--label', LABEL, '--read-only', '--cap-drop=ALL',
        '--security-opt=no-new-privileges', '--log-driver=local', '--log-opt=max-size=1m',
        '--log-opt=max-file=1', '--pull=never', *args)


def limits(role):
    memory, pids, tmp = {'research': (256, 128, 32), 'ui': (512, 128, 64)}[role]
    return ['--cpus=1', '--pids-limit='+str(pids), '--memory='+str(memory)+'m',
            '--memory-swap='+str(memory)+'m', '--tmpfs=/tmp:rw,nosuid,noexec,size='+str(tmp)+'m',
            '--shm-size=16m']


def resource_check(name, role):
    meta = inspect('container', name)
    host = meta['HostConfig']
    check(meta['State']['Running'] and not host['Privileged'] and host['ReadonlyRootfs'])
    check(not host['PortBindings'] and host['NetworkMode'] != 'host')
    check('ALL' in host['CapDrop'] and any(x.startswith('no-new-privileges') for x in host['SecurityOpt']))
    check(meta['Image'] == images[role] and not host['PublishAllPorts'])
    networks = meta['NetworkSettings']['Networks']
    check(set(networks) == {OWNER} and not host['CapAdd'])
    # Read actual effective controls, including swap and network routes, inside the namespace.
    values = run('exec', name, 'sh', '-ec', """
id -u
cd /sys/fs/cgroup
cat memory.max memory.swap.max pids.max cpu.max
test -r /proc/net/route
awk 'NR>1 && $2=="00000000" {exit 1} END {if (NR<2) exit 1}' /proc/net/route
if test -r /proc/net/if_inet6; then awk '$4=="00" {exit 1}' /proc/net/if_inet6; fi
""").split()
    memory, pids, uid = {'research': (256,128,1654), 'ui': (512,128,12002)}[role]
    check(len(values) == 6 and list(map(int, values[:4])) == [uid, memory*MIB, 0, pids])
    check(0 < int(values[4]) == int(values[5]))
    emit(role + ' memory_mib=%d pids=%d cpu=1 swap=0 uid=%d internal_only=yes' % (memory, pids, uid))


def remove(kind, name):
    meta = inspect(kind, name)
    check((kind, name) in owned)
    labels = meta['Config']['Labels'] if kind in ('container', 'image') else meta['Labels']
    check(labels['aiq.owner'] == OWNER)
    if kind == 'image':
        check(meta['RepoTags'] == [name] and re.fullmatch('sha256:[0-9a-f]{64}', meta['Id']))
    else:
        check(meta['Name'] == ('/' if kind == 'container' else '') + name)
    target = name
    if kind in ('container', 'network'):
        target = meta['Id']
        check(re.fullmatch('[0-9a-f]{64}', target))
    run(kind, 'rm', *(['-f'] if kind == 'container' else []), target)
    # Keep the intent through the final independent absence checks, even for
    # a successful response. Research restarts can reuse the same name.


def finished(name):
    state = inspect('container', name)['State']
    check(not state['OOMKilled'] and not state['Error'])
    return not state['Running']


# Executed only by the UI image's own Python, in its cgroup. No app import or
# simulated frontend. Streamlit 1.61.1 tag commit cc5f10b7c5b2eb6174cb9fd36769b0b788de84a6.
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

assert __debug__ and os.getuid() == 12002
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


def server_matrix():
    global phase
    import selectors
    env = {k: os.environ[k] for k in ('PATH', 'HOME', 'LC_ALL')}
    env['TMPDIR'] = str(scratch)
    proc = subprocess.Popen(DOCKER + ['exec', '-i', ui, '/opt/venv/bin/python', '-IB', '-c', CLIENT],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            bufsize=0, env=env, start_new_session=True)
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(proc.stdout, selectors.EVENT_READ)
            for step in ('initial', 'stop', 'start', 'revised', 'expired'):
                phase = 'session_' + step
                if step != 'initial':
                    lifecycle(step)
                packet = ' '.join([step, current['BTC/USD']['digest'], current['ETH/USD']['digest']])
                data = (packet + '\n').encode()
                check(proc.stdin.write(data) == len(data))
                expected = (step + '\n').encode()
                end = time.monotonic() + (150 if step == 'initial' else 95)
                for byte in expected:
                    check(selector.select(min(remaining(), end - time.monotonic())))
                    check(proc.stdout.read(1) == bytes([byte]))
                emit(phase + ' verified=BTC_ETH_1000_OHLC')
        proc.stdin.close()
        check(proc.wait(timeout=min(10, remaining())) == 0 and proc.stdout.read(1) == b'')
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        proc.stdin.close()
        proc.stdout.close()
    emit('server_sessions=2 browser_acceptance=NOT_TESTED')


research = OWNER + '-research'
ui = OWNER + '-ui'


# Require independent TLS-layer evidence against the same reachable endpoint.
# The self-signed fixture must fail chain validation without the fixture CA.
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
reject_certificate('wp07-wrong-host', '/ca.pem', 62)
reject_certificate('wp07-research', None, 18)
print('CERTIFICATES_REJECTED')
"""


def api_check():
    # Only retry listener readiness. Contract failures after TLS readiness are terminal.
    wait = """import ssl,socket
with socket.create_connection(('wp07-research',52731),2) as sock:
 ssl.create_default_context(cafile='/ca.pem').wrap_socket(sock,server_hostname='wp07-research').close()
"""
    for attempt in range(30):
        if run('exec', ui, '/opt/venv/bin/python', '-B', '-c', wait + "print('up')", accept=(0,1)) == 'up':
            break
        time.sleep(.5)
    else:
        raise RuntimeError('listener')
    check(run('exec', ui, '/opt/venv/bin/python', '-IB', '-c', tls_negatives) == 'CERTIFICATES_REJECTED')
    report = json.loads(run('exec', ui, '/opt/venv/bin/python', '-B', '-c', probe))
    check(report['result'] == 'PASS' and report['uid'] == 12002)
    check(set(report['instruments']) == {'BTC/USD', 'ETH/USD'})
    for symbol, evidence in report['instruments'].items():
        check(re.fullmatch('[0-9a-f]{64}', evidence['digest']))
        check(evidence['rows'] == 1000 and evidence['identity'])
        times = report['latency'][symbol]
        check(all(0 < times[k] <= 4 for k in ('fullSeconds', 'unchangedSeconds')))
        emit(symbol + ' full_ms=%d unchanged_ms=%d' %
             (1000*times['fullSeconds'], 1000*times['unchangedSeconds']))
    return report['instruments']


def volume(label, folder, uid, prefix):
    name = OWNER + '-' + label
    owned.append(('volume', name))
    run('volume', 'create', '--driver', 'local', '--label', LABEL, name)
    helper = name + '-copy'
    create(helper, '--network=none', '-v', name+':/transfer', images['sdk'])
    run('cp', '-a', '-', helper+':/transfer', data=archive(folder, uid, prefix))
    remove('container', helper)
    return name


def server(which, name=research):
    primary = name == research
    network = ['--network', OWNER, '--network-alias=wp07-research', '--network-alias=wp07-wrong-host']
    create(name, *limits('research'), *(network if primary else ['--network=none']),
           '-v', OWNER+'-'+which+':/private', '-v', OWNER+'-tls:/tls:ro',
           '-e', 'AIQ_RESEARCH_API_KEY', '-e', 'DOTNET_PROCESSOR_COUNT=1',
           '-e', 'AIQ_RESEARCH_PRIVATE_DIRECTORY=/private/data', '-e', 'AIQ_RESEARCH_TLS_PFX=/tls/server.pfx',
           images['research'])
    if not primary:
        run('start', name)
    else:
        activate(name)
        resource_check(name, 'research')
        check(run('exec', name, 'stat', '-c', '%u:%g %a', '/private/data', '/private/data/research.sqlite',
                  '/private/data/watermark.json').splitlines() == ['1654:1654 700', '1654:1654 600', '1654:1654 600'])
        check({v['Destination']: v['RW'] for v in inspect('container', name)['Mounts']} ==
              {'/private': True, '/tls': False})


def check_logs(name):
    logs = run('logs', name)
    check(service_key not in logs and len(logs.encode()) < MIB)


def lifecycle(action):
    global current
    if action == 'stop':
        deactivate(research)
        return
    if action == 'start':
        activate(research)
        resource_check(research, 'research')
        check(api_check() == initial)
        return
    check(action in ('revised', 'expired', 'private'))
    deactivate(research)
    check_logs(research)
    remove('container', research)
    server(action)
    next_state = api_check()
    if action != 'private':
        for symbol in initial:
            prior = current[symbol]['identity']
            updated = next_state[symbol]['identity']
            check(updated['generation'] == prior['generation'])
            check(int(updated['version']) > int(prior['version']))
            check(next_state[symbol]['lastClose'] != current[symbol]['lastClose'])
    else:
        check(next_state == initial)
    current = next_state


# Fixed stderr from research-bootstrap.sh and ResearchSnapshotEndpoint.RunAsync.
# Docker's local log retains both starts of the same contender.
OPENING = ('Research bootstrap startup. stage=BOOTSTRAP_ENTRY\n' +
           ''.join('Research snapshot startup. stage=' + stage + '\n'
                   for stage in ('CONFIGURATION', 'TRANSPORT', 'TLS', 'STORAGE')))
REJECTION = OPENING + 'Research snapshot service unavailable. stage=STORAGE\n'
SERVING = (OPENING + 'Research snapshot startup. stage=LISTENER\n'
           'Research snapshot startup. stage=SERVING\nResearch snapshot listener started.\n')


def verify_server(name, status):
    meta = inspect('container', name)
    cfg, host, state = meta['Config'], meta['HostConfig'], meta['State']
    check(meta['Name'] == '/' + name and cfg['Labels']['aiq.owner'] == OWNER)
    check(re.fullmatch('[0-9a-f]{64}', meta['Id']) and meta['Image'] == images['research'])
    check(cfg['User'] == '1654:1654' and meta['Path'] == '/bin/sh' and meta['Args'] == ['/app/research-bootstrap.sh'])
    check(host['NetworkMode'] == (OWNER if name == research else 'none'))
    check(host['ReadonlyRootfs'] and not host['Privileged'] and not host['CapAdd'] and 'ALL' in host['CapDrop'])
    check('no-new-privileges' in host['SecurityOpt'] and not host['PortBindings'])
    check(host['Memory'] == host['MemorySwap'] == 256*MIB and host['NanoCpus'] == 10**9 and host['PidsLimit'] == 128)
    mounts = meta['Mounts']
    check(len(mounts) == 2 and all(v['Type'] == 'volume' and v['Driver'] == 'local' for v in mounts))
    check({v['Destination']: (v['Name'], v['RW']) for v in mounts} ==
          {'/private': (OWNER+'-private', True), '/tls': (OWNER+'-tls', False)})
    env = sorted(x for x in cfg['Env'] if x.startswith(('AIQ_', 'DOTNET_PROCESSOR_COUNT=')))
    check(env == sorted(['AIQ_RESEARCH_PRIVATE_DIRECTORY=/private/data', 'AIQ_RESEARCH_TLS_PFX=/tls/server.pfx',
                         'AIQ_RESEARCH_BIND_ADDRESS=0.0.0.0', 'AIQ_RESEARCH_API_KEY='+service_key,
                         'DOTNET_PROCESSOR_COUNT=1']))
    check(state['Status'] == status and state['Running'] == (status == 'running'))
    check(not state['Error'] and not state['OOMKilled'] and meta['RestartCount'] == 0)
    if status == 'running':
        check(state['Pid'] > 0 and state['StartedAt'])
    return meta['Id'], state['StartedAt'], state['Pid'], state['ExitCode']


def ownership(name):
    # In the private PID namespace verify the actual PID 1 whole-file exclusive
    # flock on the mounted writer.lock inode, and the production TCP listener.
    dev = run('exec', name, 'stat', '-c', '%Hd:%Ld:%i', '/private/data/writer.lock')
    check(re.fullmatch('[0-9]+:[0-9]+:[1-9][0-9]*', dev))
    major, minor, inode = map(int, dev.split(':'))
    locks = run('exec', name, 'cat', '/proc/locks')
    target = '%02x:%02x:%d' % (major, minor, inode)
    rows = [row.split() for row in locks.splitlines() if target in row.split()]
    check(len(rows) == 1 and rows[0][1:] ==
          ['FLOCK', 'ADVISORY', 'WRITE', '1', target, '0', 'EOF'])
    sockets = run('exec', name, 'cat', '/proc/net/tcp')
    check(sum(line.split()[1:4] == ['00000000:CDFB', '00000000:0000', '0A']
              for line in sockets.splitlines()) == 1)
    return dev


def writer_control():
    contender = OWNER + '-contender'
    for suffix in ('private', 'tls'):
        name = OWNER + '-' + suffix
        volume_meta = inspect('volume', name)
        check(('volume', name) in owned and volume_meta['Name'] == name)
        check(volume_meta['Driver'] == 'local' and volume_meta['Labels']['aiq.owner'] == OWNER)
    primary = verify_server(research, 'running')
    lock = ownership(research)
    server('private', contender)
    check(run('wait', contender, limit=15) == '1' and finished(contender))
    rejected = verify_server(contender, 'exited')
    check(rejected[3] == 1 and rejected[0] != primary[0])
    check(run('logs', contender, raw=True) == REJECTION)
    check(verify_server(research, 'running') == primary and ownership(research) == lock)
    check(api_check() == initial)
    check(verify_server(research, 'running') == primary and ownership(research) == lock)

    # No network attachment for the contender. Require the same inode and
    # listener locally, then check both authenticated snapshots on restoration.
    deactivate(research)
    stopped = verify_server(research, 'exited')
    check(stopped[:2] == primary[:2] and stopped[3] == 0)
    activate(contender)
    positive = verify_server(contender, 'running')
    check(positive[0] == rejected[0] and positive[1] != rejected[1])
    end = time.monotonic() + 15
    while True:
        logs = run('logs', contender, raw=True, limit=3)
        check(time.monotonic() <= end and logs.startswith(REJECTION) and (REJECTION + SERVING).startswith(logs))
        if logs == REJECTION + SERVING:
            break
        time.sleep(.25)
    check(ownership(contender) == lock and verify_server(research, 'exited') == stopped)
    check(verify_server(contender, 'running') == positive)
    deactivate(contender)
    done = verify_server(contender, 'exited')
    check(done[:2] == positive[:2] and done[3] == 0)
    check(run('logs', contender, raw=True) == REJECTION + SERVING)
    activate(research)
    resource_check(research, 'research')
    check(api_check() == initial and ownership(research) == lock)
    restored = verify_server(research, 'running')
    check(restored[0] == primary[0] and restored[1] != primary[1])
    check(verify_server(contender, 'exited') == done)
    return contender


def screen():
    global phase, initial, current
    phase = 'isolation'
    owned.append(('network', OWNER))
    run('network', 'create', '--internal', '--opt', 'com.docker.network.bridge.gateway_mode_ipv4=isolated',
        '--label', LABEL, OWNER)
    net = inspect('network', OWNER)
    check(net['Internal'] and not net['EnableIPv6'] and net['Driver'] == 'bridge')
    check(net['Options']['com.docker.network.bridge.gateway_mode_ipv4'] == 'isolated')
    for role in ('research', 'ui'):
        name = OWNER + '-check-' + role
        create(name, *limits(role), '--network', OWNER, '--entrypoint=/bin/sh', images[role], '-c', 'sleep 60')
        run('start', name)
        resource_check(name, role)
        remove('container', name)
        check(not run('ps', '-aq', '--filter', 'name=^/'+name+'$'))
    check(not run('ps', '-aq', '--filter', 'label='+LABEL))
    emit('preflight_cleanup=verified')
    phase = 'app_start'
    volume('tls', fixture/'tls', 1654, None)
    for which in ('private', 'revised', 'expired'):
        volume(which, fixture/which, 1654, 'data')
    server('private')
    ca = stage_public(fixture/'tls/ca.pem', scratch/'ca.pem')
    create(ui, *limits('ui'), '--network', OWNER, '--network-alias=wp07-ui', '-v', str(ca)+':/ca.pem:ro',
           '-e', 'AIQ_RESEARCH_API_KEY', '-e', 'AIQ_RESEARCH_BASE_URL=https://wp07-research:52731',
           '-e', 'AIQ_RESEARCH_CA_FILE=/ca.pem', images['ui'])
    run('start', ui)
    resource_check(ui, 'ui')
    run('exec', ui, 'sh', '-ec', 'test ! -e /private && test ! -e /tls/server.pfx')
    phase = 'https'
    initial = current = api_check()
    check(watch.name == research)
    watch.sample(census=True)
    top = run('top', ui, '-eo', 'pid,user,args')
    check(len(top.splitlines()) == 2 and 'streamlit' in top)
    emit('authenticated_pair=PASS denial_tls=PASS private_modes=PASS')
    server_matrix()
    phase = 'rollback_restart'
    lifecycle('private')
    deactivate(research, abrupt=True)
    activate(research)
    check(api_check() == initial)
    phase = 'writer_control'
    contender = writer_control()
    stats = run('stats', '--no-stream', '--format', '{{json .}}', research, ui)
    samples = [json.loads(line) for line in stats.splitlines()]
    check(len(samples) == 2 and {x['Name'] for x in samples} == {research, ui})
    for sample in samples:
        check(0 < int(sample['PIDs']) <= 128)
        check(re.fullmatch(r'[0-9.]+%', sample['CPUPerc']))
        check(re.fullmatch(r'[0-9.]+[KMG]?i?B / [0-9.]+[KMG]?i?B', sample['MemUsage']))
        emit(('research' if sample['Name'] == research else 'ui') + ' cpu=' + sample['CPUPerc'] +
             ' memory=' + sample['MemUsage'] + ' pids=%d' % int(sample['PIDs']))
    for name in (research, ui, contender):
        check_logs(name)
    for name, role in ((research, 'research'), (ui, 'ui')):
        resource_check(name, role)
        check(not finished(name))
    deactivate(research)
    emit('live_store_peak_kib=%d' % peak_kib)
    emit('rollback=PASS abrupt_restart=PASS writer_exclusion=PASS log_check=PASS')


def inventory(kind):
    # Unfiltered: a missing label or a collision must not count as absence.
    field = {'container': '{{.Names}}', 'image': '{{.Repository}}:{{.Tag}}',
             'volume': '{{.Name}}', 'network': '{{.Name}}'}[kind]
    rows = run(kind, 'ls', *(['-a'] if kind in ('container','image') else []),
               '--format', field).splitlines()
    check(all(re.fullmatch(r'[A-Za-z0-9_.:/<>@-]+', row) for row in rows))
    return set(rows)


def cleanup():
    os.environ.pop('AIQ_RESEARCH_API_KEY', None)
    kinds = ('container', 'volume', 'network', 'image')
    # Creation intents survive timeouts. Repeat discovery to cover late daemon
    # completion and lost remove responses. Never infer ownership from a prefix.
    expected = {kind: {n for k, n in owned if k == kind} for kind in kinds}
    quiet = 0
    for attempt in range(4):
        remaining()
        clear = True
        for kind in kinds:
            try:
                candidates = expected[kind] & inventory(kind)
            except Exception:
                clear = False
                candidates = expected[kind]
            for name in sorted(candidates):
                try:
                    remove(kind, name)
                except Exception:
                    clear = False
        for ref in reversed(pulled):
            try:
                if ref in digest_refs():
                    meta = inspect('image', ref)
                    check(ref in meta['RepoDigests'] and meta['Id'] in pulled[ref])
                    run('image', 'rm', ref)
            except Exception:
                clear = False
        for kind in kinds:
            try:
                check(expected[kind].isdisjoint(inventory(kind)))
                check(not run(kind, 'ls', *(['-a'] if kind in ('container','image') else []),
                              '-q', '--filter', 'label='+LABEL))
            except Exception:
                clear = False
        try:
            check(set(pulled).isdisjoint(digest_refs()))
        except Exception:
            clear = False
        quiet = quiet + 1 if clear else 0
        if quiet >= 2:
            return
        if attempt < 3:
            time.sleep(min(1, remaining()))
    raise RuntimeError('cleanup incomplete')


def digest_refs():
    rows = run('image', 'ls', '--digests', '--no-trunc',
               '--format', '{{.Repository}}@{{.Digest}}').splitlines()
    check(all(re.fullmatch(r'[^@\s]+@(?:<none>|sha256:[0-9a-f]{64})', row) for row in rows))
    return set(rows)


try:
    check(__debug__ and os.getuid() != 0 and sys.platform == 'linux')
    scratch.mkdir(mode=0o700)
    monitor()
    signal.signal(signal.SIGALRM, monitor)
    signal.setitimer(signal.ITIMER_REAL, .5, .5)
    dependencies()
    prepare()
    monitor()
    emit('prep_seconds=%d' % (time.monotonic()-START))
    runtime = time.monotonic()
    deadline = min(runtime + 480, START + 1670)
    screen()
    monitor()
    emit('runtime_seconds=%d' % (time.monotonic()-runtime))
    success = True
except BaseException:
    emit('FAIL phase=' + phase)
finally:
    signal.setitimer(signal.ITIMER_REAL, 0)
    if watch is not None:
        success = False
        watch.stop.set()
        watch.worker.join(3)
    phase = 'cleanup'
    deadline = min(time.monotonic()+115, START+1785)
    clean = False
    try:
        try:
            cleanup()
        finally:
            shutil.rmtree(scratch)
            check(not scratch.exists())
        remaining()
        clean = True
    except BaseException:
        emit('FAIL phase=cleanup')
if not success or not clean:
    sys.exit(1)
emit('launcher_complete')
