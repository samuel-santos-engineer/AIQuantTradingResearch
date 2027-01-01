"""T04 synthetic producer only. Both roles run unprivileged inside the fixed job jail."""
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

REV = 'c63144e6187e15f0d61b56088bb3a12d016aeacb'
BUILD = Path('/build')
SRC = BUILD/'src'
DOTNET = '/build/sdk/dotnet'
TEST = 'tests/AIQuantTradingResearch.Infrastructure.Tests'
MIB = 1 << 20
# Microsoft dotnet/core release-notes/10.0/releases.json, SDK includes runtime 10.0.13.
SDK = ('https://builds.dotnet.microsoft.com/dotnet/Sdk/10.0.402/dotnet-sdk-10.0.402-linux-x64.tar.gz',
       '1904a98dda2db34ba78ba3c4fb1b224455329af91c341d83547843c1839e112b04ae699ee92fa2449a8f62249196a938723078c0c60b9f65c88539d5687729c2')

SOURCE = '060fd59f815845af0d637b21ecb66026de806e339cb8817978334206a2b019cf'
ADDITIONS = {
    'src/AIQuantTradingResearch.Worker/ResearchTransformedPairExporter.cs': 'ea3f05aee1166a95ebb62c30af7cab9675aafc16',
    TEST+'/ResearchTransformedPairExporterTests.cs': 'ac9bd8048483303a0058fae6f0e4f5e81886a6e9',
}
CLASS = 'AIQuantTradingResearch.Infrastructure.Tests.ResearchTransformedPairExporterTests'
METHODS = (
    'CanonicalDocumentsMatchSeparateWorkerReadsAcrossObservationChanges',
    'RejectsMissingOrSubstitutedEvidenceAndProjectionTampering',
    'RejectsMixedRevisionAndRollbackOrCollisionDespiteMatchingManifest',
    'RejectsPollOnlyDriftAndRotation',
    'ProtectedBracketRejectsInterleavingExpiryClockRegressionAndMidnight',
)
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


def oid(kind, data):
    return hashlib.sha1(kind+b' '+str(len(data)).encode()+bytes(1)+data).digest()


def tree(path, omit=()):
    entries = {}
    for p in path.iterdir():
        assert not p.is_symlink()
        if p.relative_to(SRC).as_posix() in omit:
            continue
        if p.is_dir():
            entries[p.name.encode()+b'/'] = b'40000', tree(p, omit)
        else:
            mode = b'100755' if p.relative_to(SRC).as_posix() == 'eng/qualification/release-2.0/qualify-local.sh' else b'100644'
            entries[p.name.encode()] = mode, oid(b'blob', p.read_bytes())
    return oid(b'tree', b''.join(mode+b' '+name.rstrip(b'/')+bytes(1)+digest
                                for name, (mode, digest) in sorted(entries.items())))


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
            assert count <= 2518 and size <= 512*MIB and Path(name).as_posix() == name
            path = SRC/name
            path.parent.mkdir(exist_ok=True, parents=True)
            with path.open('xb') as dest:
                shutil.copyfileobj(stream.extractfile(member), dest)
    archive.unlink()
    digest = hashlib.sha256()
    for name in sorted(str(p.relative_to(SRC)).encode() for p in SRC.rglob('*') if p.is_file()):
        digest.update(name+b'\0'+hashlib.sha256((SRC/name.decode()).read_bytes()).digest())
    assert count == 2518 and digest.hexdigest() == SOURCE
    for name, blob in ADDITIONS.items():
        assert oid(b'blob', (SRC/name).read_bytes()).hex() == blob
    assert tree(SRC).hex() == 'ba3c00b4ca2071d5b40268e011011af320b60dec'
    assert tree(SRC, ADDITIONS).hex() == '076f9c7b645706893f46fdec493447d5d7fe2739'
    phase('sdk')
    fetch(SDK[0], BUILD/'sdk.gz', SDK[1], 350)
    phase('nuget')
    lock = json.loads((SRC/'tests/runtime/release_1_15/p1_dependency_locks.json').read_bytes())
    assert len(lock['packages']) == 22 and len(lock['locks']) == 5
    (BUILD/'feed').mkdir()
    for name, sha in lock['packages'].items():
        fetch('https://api.nuget.org/v3-flatcontainer/'+name, BUILD/'feed'/Path(name).name, sha)
    for name, data in lock['locks'].items():
        (SRC/name).write_text(json.dumps(data)+'\n')


def validate_trx(data):
    # Only a fresh, single VSTest run for the five committed Facts can emit trx_pass.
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
    for parent, tag in ((results, 'UnitTestResult'), (definitions, 'UnitTest'), (entries, 'TestEntry')):
        assert len(parent) == 5 and list(parent) == list(root.iter(ns+tag))
    for tag in ('Execution', 'TestMethod'):
        assert len(list(root.iter(ns+tag))) == 5
    assert not list(root.iter(ns+'ErrorInfo')) and not list(root.iter(ns+'InnerResults'))

    # The three tables may arrive in different orders. Bind each execution once.
    expected = {CLASS+'.'+method for method in METHODS}
    tests = {}
    executions = set()
    for definition in definitions:
        method, = definition.findall(ns+'TestMethod')
        execution, = definition.findall(ns+'Execution')
        name = definition.attrib['name']
        expected.remove(name)
        assert method.get('className') == CLASS and CLASS+'.'+method.attrib['name'] == name
        assert Path(method.attrib['codeBase']).name == 'AIQuantTradingResearch.Infrastructure.Tests.dll'
        test = guid(definition.attrib['id'])
        run = guid(execution.attrib['id'])
        assert test not in tests and run not in executions
        tests[test] = run, name
        executions.add(run)
    assert not expected
    for table in (entries, results):
        remaining = tests.copy()
        for row in table:
            run, name = remaining.pop(row.attrib['testId'])
            assert row.get('executionId') == run
            if table is results:
                assert row.get('outcome') == 'Passed' and row.get('testName') == name
        assert not remaining
    summary = one(root, 'ResultSummary')
    assert summary.get('outcome') == 'Completed'
    counts = one(summary, 'Counters').attrib
    fields = ('total executed passed failed error timeout aborted inconclusive passedButRunAborted '
              'notRunnable notExecuted disconnected warning completed inProgress pending')
    assert set(fields.split()) == counts.keys()
    assert all(info.get('outcome') in ('Passed', 'Completed', 'Information')
               for info in root.iter(ns+'RunInfo'))
    for key, value in counts.items():
        assert value == ('5' if key in ('total', 'executed', 'passed') else '0')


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


def qualify():
    phase('loopback')
    loopback()
    phase('versions')
    os.chdir(SRC)
    (BUILD/'sdk').mkdir()
    with tarfile.open(BUILD/'sdk.gz') as archive:
        archive.extractall(BUILD/'sdk', filter='data')
    (BUILD/'sdk.gz').unlink()
    os.environ.update(PATH='/build/sdk:/usr/bin', DOTNET_ROOT='/build/sdk',
                      DOTNET_CLI_TELEMETRY_OPTOUT='1', DOTNET_NOLOGO='1', DOTNET_PROCESSOR_COUNT='1',
                      DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE='true', NUGET_PACKAGES='/build/packages',
                      NUGET_CERT_REVOCATION_MODE='offline', MSBUILDDISABLENODEREUSE='1', UseSharedCompilation='false')
    assert dotnet('--version', version=True) == '10.0.402'
    runtimes = dotnet('--list-runtimes', version=True).splitlines()
    for fw in ('Microsoft.AspNetCore.App', 'Microsoft.NETCore.App'):
        assert fw+' 10.0.13 [/build/sdk/shared/'+fw+']' in runtimes
    phase('restore')
    target = ('-r', 'linux-x64', '-p:SelfContained=false')
    dotnet('restore', PROJECT, *target, '--locked-mode', '--source', '/build/feed', '-p:NuGetAudit=false')
    phase('build')
    options = (*target, '--disable-build-servers', '--no-restore', '-c', 'Release')
    dotnet('build', PROJECT, *options)
    phase('test')
    os.umask(0o077)
    os.environ.update(TMPDIR='/state', AIQ_RESEARCH_EXPECTED_MOUNT_PATH='/state')
    results = BUILD/'results'
    results.mkdir(mode=0o700)
    dotnet('test', PROJECT, *options, '--no-build', '--filter', 'FullyQualifiedName~'+CLASS,
           '--results-directory', str(results), '--logger', 'trx')
    phase('trx')
    report, = results.rglob('*.trx')
    assert report.parent == results and not report.is_symlink() and report.is_file()
    with report.open('rb') as stream:
        validate_trx(stream.read(MIB+1))
    phase('trx_pass')


if __name__ == '__main__':
    assert __debug__ and os.getresuid() == os.getresgid() == (1654,)*3 and not os.getgroups()
    dict(acquire=acquire, qualify=qualify)[sys.argv[1]]()
