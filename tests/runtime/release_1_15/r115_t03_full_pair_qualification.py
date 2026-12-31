"""T03 synthetic pair only. Both roles run unprivileged inside the fixed job jail."""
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
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

REV = '8b48e979f0b0353aa11ac6c1b30eacf9418b3e12'
BUILD = Path('/build')
SRC = BUILD/'src'
DOTNET = '/build/sdk/dotnet'
TEST = 'tests/AIQuantTradingResearch.Infrastructure.Tests'
MIB = 1 << 20
# Microsoft dotnet/core release-notes/10.0/releases.json, SDK includes runtime 10.0.13.
SDK = ('https://builds.dotnet.microsoft.com/dotnet/Sdk/10.0.402/dotnet-sdk-10.0.402-linux-x64.tar.gz',
       '1904a98dda2db34ba78ba3c4fb1b224455329af91c341d83547843c1839e112b04ae699ee92fa2449a8f62249196a938723078c0c60b9f65c88539d5687729c2')

SOURCE = '782f128f1f3678c5184692eea11ade1369f02db3fd6a09190b7fba98fa7545ff'
FIXTURE = '9cb0c5b1707e65da5d7f08328a7ccaa4d396094a'
CLASS = 'AIQuantTradingResearch.Infrastructure.Tests.TransformedPairDeliveryTests'
METHOD = 'FullPairDelivery'
NAME = CLASS+'.'+METHOD
PROJECT = TEST+'/AIQuantTradingResearch.Infrastructure.Tests.csproj'


def phase(label):
    print(label, flush=True)


class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError


def fetch(url, dest, expected, cap=80):
    digest = hashlib.sha512() if len(expected) in (88, 128) else hashlib.sha256()
    with urllib.request.build_opener(urllib.request.ProxyHandler(dict()), Redirect()).open(url, timeout=45) as response, dest.open('xb') as out:
        while data := response.read(131072):
            assert out.tell() + len(data) <= cap*MIB
            digest.update(data)
            out.write(data)
    actual = base64.b64encode(digest.digest()).decode() if len(expected) == 88 else digest.hexdigest()
    assert actual == expected or (not expected and dest == BUILD/'source.tar.gz')


SERVER = 'tests/runtime/release_1_15/t03_full_pair'
APP = SERVER+'/T03FullPair.csproj'
OUT = Path('/release')


def oid(kind, data):
    return hashlib.sha1(kind+b' '+str(len(data)).encode()+bytes(1)+data).digest()


def tree(path):
    entries = {}
    for p in path.iterdir():
        assert not p.is_symlink()
        if p.is_dir():
            entries[p.name.encode()+b'/'] = b'40000', tree(p)
        else:
            mode = b'100755' if p.relative_to(SRC).as_posix() == 'eng/qualification/release-2.0/qualify-local.sh' else b'100644'
            entries[p.name.encode()] = mode, oid(b'blob', p.read_bytes())
    return oid(b'tree', b''.join(mode+b' '+name.rstrip(b'/')+bytes(1)+digest
                                for name, (mode, digest) in sorted(entries.items())))


def sixth(lock):
    src = lock['locks']['src/AIQuantTradingResearch.Infrastructure/packages.lock.json']
    names = {'Microsoft.Data.Sqlite', 'Microsoft.Data.Sqlite.Core', 'SQLitePCLRaw.core',
             'SQLitePCLRaw.bundle_e_sqlite3', 'SQLitePCLRaw.provider.e_sqlite3', 'SQLitePCLRaw.lib.e_sqlite3'}
    deps = {key: {k: v for k, v in group.items() if k in names} for key, group in src['dependencies'].items()}
    assert deps['net10.0'].keys() == names and deps['net10.0/linux-x64'].keys() == {'SQLitePCLRaw.lib.e_sqlite3'}
    for group in deps.values():
        for key, pkg in group.items():
            assert any(url.startswith(key.lower()+'/'+pkg['resolved']+'/') for url in lock['packages'])
            for child, version in pkg.get('dependencies', {}).items():
                assert deps['net10.0'][child]['resolved'] == version
    data = dict(version=src['version'], dependencies=deps)
    assert hashlib.sha256(json.dumps(data, sort_keys=True, separators=(',', ':')).encode()).hexdigest() == (
        'cf9a983ce2a7037344ff07115360cbcbe2ef6bb19cea9067b472e7914651f0e4')
    return data


def acquire():
    phase('source')
    archive = BUILD/'source.tar.gz'
    fetch('https://codeload.github.com/samuel-santos-engineer/AIQuantTradingResearch/tar.gz/'+REV, archive, '')
    SRC.mkdir()
    count = size = 0
    with tarfile.open(archive) as stream:
        for member in stream:
            if member.isdir():
                continue
            prefix, name = member.name.split('/', 1)
            assert prefix == 'AIQuantTradingResearch-'+REV and member.isfile()
            assert '..' not in name.split('/') and not name.startswith('/')
            count += 1
            size += member.size
            assert count <= 2514 and size <= 512*MIB and Path(name).as_posix() == name
            path = SRC/name
            path.parent.mkdir(exist_ok=True, parents=True)
            with path.open('xb') as dest:
                shutil.copyfileobj(stream.extractfile(member), dest)
    archive.unlink()
    digest = hashlib.sha256()
    for name in sorted(str(p.relative_to(SRC)).encode() for p in SRC.rglob('*') if p.is_file()):
        digest.update(name+b'\0'+hashlib.sha256((SRC/name.decode()).read_bytes()).digest())
    assert count == 2514 and digest.hexdigest() == SOURCE
    fixture = (SRC/TEST/'TransformedPairDeliveryTests.cs').read_bytes()
    assert hashlib.sha256(fixture).hexdigest() == '392a6cf80acea48ab9e8aae445e599925c0ea963925d6505a03697506e02b54e'
    assert hashlib.sha1(b'blob '+str(len(fixture)).encode()+b'\0'+fixture).hexdigest() == FIXTURE
    assert tree(SRC).hex() == '92e7c8346f9d6ff2a45f23adcf0478900cd1c667'
    assert oid(b'blob', (SRC/APP).read_bytes()).hex() == 'c48206be1071c07087e5c5a072cb6c519c81eaca'
    assert oid(b'blob', (SRC/SERVER/'Program.cs').read_bytes()).hex() == '857bd020bd55a3a69a16d10cb0388e890cf1acfa'
    phase('sdk')
    fetch(SDK[0], BUILD/'sdk.gz', SDK[1], 350)
    phase('nuget')
    lock = json.loads((SRC/'tests/runtime/release_1_15/p1_dependency_locks.json').read_bytes())
    assert len(lock['packages']) == 22 and len(lock['locks']) == 5
    (BUILD/'feed').mkdir()
    for name, sha in lock['packages'].items():
        fetch('https://api.nuget.org/v3-flatcontainer/'+name, BUILD/'feed'/Path(name).name, sha)
    lock['locks'][SERVER+'/packages.lock.json'] = sixth(lock)
    for name, data in lock['locks'].items():
        (SRC/name).write_text(json.dumps(data)+'\n')


def measurements(output):
    # Only bounded integers are forwarded, never raw TRX text or request material.
    assert output and len(output) <= 65536
    lines = [line.strip() for line in output.splitlines() if line.strip().startswith(('sqlite ', 'csv ', 'T03 '))]
    totals = {}
    times = []
    cpu = 0
    launches = []
    def take(pattern):
        return tuple(map(int, re.fullmatch(pattern, lines.pop(0)).groups()))
    plan = ('sqlite:1:ok sqlite:1:tamper csv:1:ok csv:1:schema sqlite:2:projection '
            'sqlite:2:ok csv:2:ok csv:2:expired sqlite:2:outage csv:2:outage')
    for spec in plan.split():
        backend, rev, expect = spec.split(':')
        if expect == 'ok':
            amount, staged, ms, activation, startup = take(
                backend+' revision='+rev+r' bytes=([0-9]+) staged=([0-9]+) transfer_ms=([0-9]+) activation_ms=([0-9]+) startup_ms=([0-9]+)')
            assert 0 < staged < amount <= staged+513 and ms <= activation <= 30000
            for symbol in ('BTC/USD','ETH/USD'):
                for mode in (['cold']+['warm']*10+['unchanged'] if rev == '1' else ['revised']):
                    elapsed, length = take(backend+' instrument='+symbol+' mode='+mode+r' ms=([0-9]+) bytes=([0-9]+)')
                    assert elapsed <= 2000 and 0 < length <= 4*MIB
                    times.append(elapsed)
        used, peak, reserved = take(backend+r' cpu_us=([0-9]+) memory_peak=([0-9]+) staging_peak=([0-9]+) swap=0 cleanup=verified')
        cpu += used
        assert used > 0 and cpu <= 60000000 and 0 < peak <= 256*MIB and reserved == 64*MIB
        if expect != 'ok':
            amount, ms, startup = take(backend+' rejection='+expect+r' bytes=([0-9]+) transfer_ms=([0-9]+) startup_ms=([0-9]+)')
            staged = 0
        assert (amount == 0) == (expect == 'outage') and ms <= 10000 and startup <= 30000
        totals[backend,rev] = totals.get((backend,rev),0)+amount
        assert totals[backend,rev] <= 16*MIB
        launches.append((amount, startup, ms, staged, used, peak))
    total, longest = take(r'T03 synthetic requests=64 total_cpu_us=([0-9]+) max_query_ms=([0-9]+) parity=verified PUBLIC_RUNTIME_VERIFIED=False')
    assert not lines and len(times) == 52 and max(times) <= longest <= 2000 and cpu == total
    return launches, longest


def validate_trx(data):
    # Only a fresh, single VSTest run for the committed Fact can emit trx_pass.
    assert 0 < len(data) <= MIB and b'\0' not in data and '<!' not in data.decode('utf-8-sig')
    root = ET.fromstring(data)
    ns = '{http://microsoft.com/schemas/VisualStudio/TeamTest/2010}'
    assert root.tag == ns+'TestRun' and all(node.tag.startswith(ns) for node in root.iter())

    def one(parent, tag):
        item, = parent.findall(ns+tag)
        assert list(root.iter(ns+tag)) == [item]
        return item

    def guid(value):
        assert re.fullmatch('[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', value)
        assert int(value.replace('-', ''), 16)
        return value

    guid(root.attrib['id'])
    results = one(root, 'Results')
    definitions = one(root, 'TestDefinitions')
    entries = one(root, 'TestEntries')
    assert len(results) == len(definitions) == len(entries) == 1
    row = one(results, 'UnitTestResult')
    definition = one(definitions, 'UnitTest')
    entry = one(entries, 'TestEntry')
    assert row.get('outcome') == 'Passed' and row.get('testName') == NAME
    assert not list(root.iter(ns+'ErrorInfo')) and not list(root.iter(ns+'InnerResults'))
    assert definition.get('name') == NAME
    method = one(definition, 'TestMethod')
    assert method.get('className') == CLASS and method.get('name') == METHOD
    assert Path(method.attrib['codeBase']).name == 'AIQuantTradingResearch.Infrastructure.Tests.dll'
    assert guid(row.attrib['testId']) == definition.get('id') == entry.get('testId')
    assert guid(row.attrib['executionId']) == one(definition, 'Execution').get('id') == entry.get('executionId')
    summary = one(root, 'ResultSummary')
    assert summary.get('outcome') == 'Completed'
    counts = one(summary, 'Counters').attrib
    fields = ('total executed passed failed error timeout aborted inconclusive passedButRunAborted '
              'notRunnable notExecuted disconnected warning completed inProgress pending')
    assert set(fields.split()) == counts.keys()
    assert all(info.get('outcome') in ('Passed', 'Completed', 'Information')
               for info in root.iter(ns+'RunInfo'))
    for key, value in counts.items():
        assert value == ('1' if key in ('total', 'executed', 'passed') else '0')


    output, = row.findall(ns+'Output')
    stdout, = output.findall(ns+'StdOut')
    return measurements(stdout.text)


def loopback():
    assert [name for _, name in socket.if_nameindex()] == ['lo']
    with socket.socket() as listener:
        listener.settimeout(2)
        listener.bind(('127.0.0.1', 0))
        listener.listen(1)
        with socket.create_connection(listener.getsockname(), timeout=2) as client:
            peer, address = listener.accept()
            with peer:
                assert address == client.getsockname() and address[0] == '127.0.0.1'


def dotnet(*args, version=False):
    command = [DOTNET, *args]
    if version:
        return sp.check_output(command, timeout=30).decode().strip()
    sp.run(command, check=True, stdout=sp.DEVNULL, stderr=sp.DEVNULL, timeout=300)


def environment():
    os.chdir(SRC)
    os.environ.update(PATH='/build/sdk:/usr/bin', DOTNET_ROOT='/build/sdk',
                      DOTNET_CLI_TELEMETRY_OPTOUT='1', DOTNET_NOLOGO='1', DOTNET_PROCESSOR_COUNT='1',
                      DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE='true', NUGET_PACKAGES='/build/packages',
                      NUGET_CERT_REVOCATION_MODE='offline', MSBUILDDISABLENODEREUSE='1', UseSharedCompilation='false')
    return ('-r', 'linux-x64', '-p:SelfContained=false', '--disable-build-servers', '--no-restore', '-c', 'Release')


def fingerprint():
    h = hashlib.sha256()
    for p in sorted(OUT.rglob('*')):
        assert not p.is_symlink()
        if not p.is_dir():
            assert p.is_file() and p.stat().st_nlink == 1
            h.update(str(p.relative_to(OUT)).encode()+bytes(1)+hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest()


def prepare():
    phase('loopback')
    loopback()
    phase('versions')
    os.chdir(SRC)
    (BUILD/'sdk').mkdir()
    with tarfile.open(BUILD/'sdk.gz') as archive:
        archive.extractall(BUILD/'sdk', filter='data')
    (BUILD/'sdk.gz').unlink()
    options = environment()
    assert dotnet('--version', version=True) == '10.0.402'
    runtimes = dotnet('--list-runtimes', version=True).splitlines()
    for fw in ('Microsoft.AspNetCore.App', 'Microsoft.NETCore.App'):
        assert fw+' 10.0.13 [/build/sdk/shared/'+fw+']' in runtimes
    phase('restore')
    target = ('-r', 'linux-x64', '-p:SelfContained=false')
    for project in (PROJECT, APP):
        dotnet('restore', project, *target, '--locked-mode', '--source', '/build/feed', '-p:NuGetAudit=false')
    phase('publish')
    dotnet('publish', APP, *options, '-o', str(OUT), '-p:UseAppHost=false', '-p:DebugType=None', '-p:PublishDocumentationFiles=false')
    required = {'T03FullPair.dll', 'T03FullPair.deps.json', 'T03FullPair.runtimeconfig.json',
                'Microsoft.Data.Sqlite.dll', 'SQLitePCLRaw.batteries_v2.dll', 'SQLitePCLRaw.core.dll',
                'SQLitePCLRaw.provider.e_sqlite3.dll', 'libe_sqlite3.so'}
    names = {p.name for p in OUT.iterdir()}
    assert required <= names <= required | {'web.config', 'T03FullPair.staticwebassets.endpoints.json'}
    for name in ('host', 'shared'):
        shutil.copytree(BUILD/'sdk'/name, OUT/name)
    shutil.copy2(DOTNET, OUT/'dotnet')
    for p in OUT.rglob('*'):
        p.chmod(0o755 if p.is_dir() or p.name == 'dotnet' else 0o644)
    (BUILD/'seal').write_text(fingerprint())
    phase('build')
    dotnet('build', PROJECT, *options)


def qualify():
    options = environment()
    assert os.statvfs(OUT).f_flag & os.ST_RDONLY and fingerprint() == (BUILD/'seal').read_text()
    os.environ['AIQ_T03_BROKER'] = '/broker.sock'
    phase('test')
    os.umask(0o077)
    os.environ.update(TMPDIR='/state', AIQ_RESEARCH_EXPECTED_MOUNT_PATH='/state')
    results = BUILD/'results'
    results.mkdir(mode=0o700)
    dotnet('test', PROJECT, *options, '--no-build', '--filter', 'FullyQualifiedName='+NAME,
           '--results-directory', str(results), '--logger', 'trx')
    phase('trx')
    report, = results.rglob('*.trx')
    assert report.parent == results and not report.is_symlink() and report.is_file()
    with report.open('rb') as stream:
        launches, longest = validate_trx(stream.read(MIB+1))
    for launch in launches:
        phase('fact:%d:%d:%d:%d:%d:%d' % launch)
    phase('longest:%d' % longest)
    assert fingerprint() == (BUILD/'seal').read_text()
    phase('trx_pass')


if __name__ == '__main__':
    assert __debug__ and os.getresuid() == os.getresgid() == (1654,)*3 and not os.getgroups()
    dict(acquire=acquire, prepare=prepare, qualify=qualify)[sys.argv[1]]()
