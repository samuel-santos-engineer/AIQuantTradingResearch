#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$PublishedResearchDirectory,
    [Parameter(Mandatory=$true)][string]$FixtureDirectory,
    [string]$Python='python',
    [switch]$Execute,
    [switch]$KeepImages
)
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
# Windows PowerShell 5.1; all orchestration uses existing Python standard library.
$names=@('AIQ_WP07_REPO','AIQ_WP07_PUBLISH','AIQ_WP07_FIXTURE','AIQ_WP07_EXECUTE','AIQ_WP07_KEEP')
$saved=@{}
foreach ($name in $names) { $saved[$name]=[Environment]::GetEnvironmentVariable($name,'Process') }
try {
    $env:AIQ_WP07_REPO=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../../..'))
    $env:AIQ_WP07_PUBLISH=[IO.Path]::GetFullPath($PublishedResearchDirectory)
    $env:AIQ_WP07_FIXTURE=[IO.Path]::GetFullPath($FixtureDirectory)
    $env:AIQ_WP07_EXECUTE=[string][bool]$Execute
    $env:AIQ_WP07_KEEP=[string][bool]$KeepImages
    $code=@'
import os,sys,json,time,uuid,subprocess,hashlib,shutil,tarfile,io,tempfile
from pathlib import Path
root=Path(os.environ['AIQ_WP07_REPO']).resolve()
published=Path(os.environ['AIQ_WP07_PUBLISH']).resolve()
fixture=Path(os.environ['AIQ_WP07_FIXTURE']).resolve()
execute=os.environ['AIQ_WP07_EXECUTE']=='True'
keep=os.environ['AIQ_WP07_KEEP']=='True'
owner='aiq-wp07-'+uuid.uuid4().hex
out=Path(tempfile.gettempdir())/owner;out.mkdir()
record={'PUBLIC_RUNTIME_VERIFIED':False,'owner':owner,'result':'BLOCKED','cases':{},'commands':[]}
owned=[];env=dict(os.environ);browser=None
bases=['mcr.microsoft.com/dotnet/aspnet:10.0@sha256:e4b445f93a5deeb6bd7de300febceb8dd7e481ac65ccf1b474eddc3642a3010f','python:3.13-slim@sha256:8fb4cfa1a2616d7b8e0c2175cc6ad68f5729c34ea8488c0b360d2934b7be9024']
dependency='sha256:98501ff282a7b1fb053d3abd9653acff3dde8d4182bfdfc2a9c426de462168ed'
def run(args,timeout=30,data=None):
    record['commands'].append(args)
    r=subprocess.run(args,input=data,capture_output=True,timeout=timeout,env=env)
    (out/(str(len(record['commands']))+'.log')).write_bytes(r.stdout+r.stderr)
    if r.returncode:raise RuntimeError(args[0]+' '+args[1]+' failed; see owned local log '+str(len(record['commands'])))
    return r.stdout.decode('utf-8',errors='replace').strip()
def docker(*args,timeout=30,data=None):return run(['docker',*args],timeout,data)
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
research=owner+'-research';ui=owner+'-ui'
probe=r"""import os,json,urllib.request,urllib.error,ssl,time,sys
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
 results[instrument]=dict(identity=identity,rows=len(s['candles']),lastClose=s['candles'][-1]['close'])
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
def probe_api():
    value=docker('exec',ui,'/opt/venv/bin/python','-B','-c',probe,timeout=30)
    return json.loads(value)
def ready():
    for _ in range(30):
        try:return probe_api()
        except RuntimeError:time.sleep(.5)
    raise RuntimeError('Actual research HTTPS readiness not achieved')
try:
    endpoint=docker('context','inspect','--format','{{.Endpoints.docker.Host}}')
    assert endpoint.startswith('npipe://'),'Local Windows Docker context required'
    record['docker']=docker('info','--format','{{.ServerVersion}} {{.OSType}} {{.Architecture}}')
    for image in bases+[dependency]:
        meta=json.loads(docker('image','inspect',image))[0]
        assert meta['Os']=='linux' and meta['Architecture']=='amd64'
        record.setdefault('baseImages',[]).append(dict(id=meta['Id'],reference=image))
    assert (published/'AIQuantTradingResearch.Worker.dll').is_file()
    assert (published/'runtimes/linux-x64/native/libe_sqlite3.so').is_file(),'Portable publish missing Linux SQLite native library'
    assert json.loads((fixture/'fixture.json').read_text())==dict(testOnly=True,rowsPerInstrument=1000,readiness400=False,readiness401=True)
    for p in ['private/research.sqlite','private/watermark.json','tls/server.pfx','tls/ca.pem','service.key']:assert (fixture/p).is_file()
    if not execute:
        record['result']='PREFLIGHT_READY';print('Preflight only; runtime NOT RUN; use explicit -Execute');sys.exit(0)
    env['AIQ_RESEARCH_API_KEY']=(fixture/'service.key').read_text().strip()
    assert len(env['AIQ_RESEARCH_API_KEY'])>=32
    record['publishManifestSha256']=hashlib.sha256(json.dumps({p.relative_to(published).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(published.rglob('*')) if p.is_file()},sort_keys=True).encode()).hexdigest()
    context=out/'context';(context/'research').mkdir(parents=True)
    shutil.copytree(published,context/'research',dirs_exist_ok=True)
    bootstrap=context/'container/release_1_15';bootstrap.mkdir(parents=True)
    shutil.copyfile(root/'container/release_1_15/research-bootstrap.sh',bootstrap/'research-bootstrap.sh')
    presentation=context/'python/presentation';presentation.mkdir(parents=True)
    modules=['realtime_financial_visualization.py','research_chart.py','research_snapshot_client.py','research_chart_component.js','research_chart_component.html','visualization_read_model.py','historical_market_bridge.py','local_synthetic_chart.py','immutable_synthetic_chart.py','public_preview_api.py']
    record['sourceHashes']={}
    for name in modules:
        p=root/'python/presentation'/name;shutil.copyfile(p,presentation/name);record['sourceHashes'][name]=hashlib.sha256(p.read_bytes()).hexdigest()
    shutil.copyfile(root/'favicon.ico',context/'favicon.ico')
    docker('tag',dependency,owner+':dependencies');owned.append(('dependency',owner+':dependencies'))
    for role,file in [('research','research-api.Dockerfile'),('ui','research-chart.Dockerfile')]:
        tag=owner+':'+role
        docker('build','--platform','linux/amd64','--pull=false','--network=none','--label','aiq.owner='+owner,'--build-context','qualified_python=docker-image://'+owner+':dependencies','-f',str(root/'container/release_1_15'/file),'-t',tag,str(context),timeout=180)
        owned.append(('image',tag))
        meta=json.loads(docker('image','inspect',tag))[0]
        record[role+'Image']=dict(id=meta['Id'],os=meta['Os'],architecture=meta['Architecture'],user=meta['Config']['User'],localManifestDigest=meta.get('Descriptor',{}).get('digest'))
        assert meta['Config']['User'] not in ('','0','root')
    docker('network','create','--internal','--label','aiq.owner='+owner,owner);owned.append(('network',owner))
    docker('network','create','--label','aiq.owner='+owner,owner+'-ingress');owned.append(('network',owner+'-ingress'))
    for volume in ('private','tls'):
        name=owner+'-'+volume;docker('volume','create','--label','aiq.owner='+owner,name);owned.append(('volume',name))
    research_create=['create','--name',research,'--network',owner,'--network-alias','wp07-research','--network-alias','wp07-wrong-host','--label','aiq.owner='+owner,
        '--read-only','--tmpfs','/tmp:rw,nosuid,noexec,size=32m','--cap-drop=ALL','--security-opt=no-new-privileges','--memory=256m','--pids-limit=128',
        '--mount','type=volume,source='+owner+'-private,target=/private','--mount','type=volume,source='+owner+'-tls,target=/tls',
        '--env','AIQ_RESEARCH_API_KEY','--env','DOTNET_PROCESSOR_COUNT=1','--env','AIQ_RESEARCH_PRIVATE_DIRECTORY=/private/data','--env','AIQ_RESEARCH_TLS_PFX=/tls/server.pfx',owner+':research']
    docker(*research_create)
    owned.append(('container',research))
    docker('cp','-a','-',research+':/private',data=archive(fixture/'private',1654,'data'))
    # Populate while stopped, then recreate with a read-only TLS mount before startup.
    # No root application process or privileged helper service is launched.
    docker('cp','-a','-',research+':/tls',data=archive(fixture/'tls',1654))
    assert docker('container','inspect','--format','{{index .Config.Labels "aiq.owner"}}',research)==owner
    docker('container','rm',research);owned.pop()
    index=research_create.index('type=volume,source='+owner+'-tls,target=/tls')
    research_create[index]+=',readonly'
    docker(*research_create);owned.append(('container',research))
    docker('create','--name',ui,'--network',owner+'-ingress','--label','aiq.owner='+owner,'--publish','127.0.0.1::8501',
        '--read-only','--tmpfs','/tmp:rw,nosuid,noexec,size=64m','--cap-drop=ALL','--security-opt=no-new-privileges','--memory=512m','--pids-limit=128',
        '--mount','type=bind,source='+str(fixture/'tls/ca.pem')+',target=/ca.pem,readonly','--env','AIQ_RESEARCH_API_KEY',
        '--env','AIQ_RESEARCH_BASE_URL=https://wp07-research:52731','--env','AIQ_RESEARCH_CA_FILE=/ca.pem',owner+':ui')
    owned.append(('container',ui))
    docker('network','connect',owner,ui)
    began=time.monotonic();docker('start',research);docker('start',ui)
    record['apiBefore']=ready();record['startupToApiProbeSeconds']=time.monotonic()-began
    record['cases']['real_https_contract_and_negatives']='PASS'
    for role,name in [('research',research),('ui',ui)]:
        top=docker('top',name,'-eo','pid,user,args');record[role+'Processes']=top
        assert len(top.splitlines())==2,'Expected one principal application process'
        assert ('dotnet' if role=='research' else 'streamlit') in top
    permissions=docker('exec',research,'/bin/sh','-c','id; stat -c "%u:%g %a %n" /private/data /private/data/research.sqlite /private/data/watermark.json')
    assert '1654:1654 700 /private/data' in permissions and '1654:1654 600 /private/data/research.sqlite' in permissions
    record['permissions']=permissions;record['cases']['private_modes']='PASS'
    assert docker('exec',ui,'/bin/sh','-c','test ! -e /private && test ! -e /tls/server.pfx && echo isolated')=='isolated'
    record['cases']['ui_no_private_mount']='PASS'
    record['uiState']=json.loads(docker('inspect','--format','{{json .State}}',ui))
    assert record['uiState']['Running'],'Actual UI principal exited before browser readiness'
    host=docker('port',ui,'8501/tcp');assert host.startswith('127.0.0.1:')
    browser_env=dict(env,AIQ_WP07_EXTERNAL_UI_URL='http://'+host,AIQ_WP07_CONTAINER_CONTROL=str(out))
    with (out/'browser.log').open('wb') as log:
        browser=subprocess.Popen([sys.executable,'-B',str(root/'tests/runtime/release_1_15/wp07_browser_qualification.py')],env=browser_env,stdout=log,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW)
        deadline=time.monotonic()+180;handled=None
        while browser.poll() is None:
            if time.monotonic()>deadline:raise RuntimeError('Browser deadline')
            command=out/'browser-command.json'
            if command.exists():
                action=json.loads(command.read_text())['action']
                if action!=handled:
                    if action=='stop':docker('stop','--time','5',research)
                    elif action=='start':docker('start',research)
                    else:raise RuntimeError('Unexpected owned browser command')
                    handled=action
                    (out/'browser-ack.pending').write_text(json.dumps(dict(action=action)),encoding='utf-8')
                    (out/'browser-ack.pending').replace(out/'browser-ack.json')
            time.sleep(.1)
        assert browser.returncode==0,'Actual Linux UI browser failed; inspect owned browser.log'
    record['browser']=json.loads((out/'browser.log').read_text().splitlines()[-1])
    record['apiAfter']=ready();assert record['apiAfter']['instruments']==record['apiBefore']['instruments']
    record['cases']['restart_persistence']='PASS'
    docker('kill','--signal','KILL',research)
    docker('start',research)
    record['apiAfterKill']=ready()
    assert record['apiAfterKill']['instruments']==record['apiBefore']['instruments']
    record['cases']['abrupt_process_restart_persistence']='PASS'
    contender=owner+'-writer-contender'
    docker('create','--name',contender,'--label','aiq.owner='+owner,'--network','none','--read-only',
        '--tmpfs','/tmp:rw,nosuid,noexec,size=32m','--cap-drop=ALL','--security-opt=no-new-privileges',
        '--memory=256m','--pids-limit=128','--env','AIQ_RESEARCH_API_KEY','--env','DOTNET_PROCESSOR_COUNT=1',
        '--env','AIQ_RESEARCH_PRIVATE_DIRECTORY=/private/data','--env','AIQ_RESEARCH_TLS_PFX=/tls/server.pfx',
        '--mount','type=volume,source='+owner+'-private,target=/private',
        '--mount','type=volume,source='+owner+'-tls,target=/tls,readonly',owner+':research')
    owned.append(('container',contender))
    try:docker('start','-a',contender,timeout=15)
    except RuntimeError:pass  # Expected only if the contender itself exits nonzero; inspect below.
    assert docker('inspect','--format','{{.State.ExitCode}}',contender)=='1'
    assert docker('inspect','--format','{{.State.Running}}',contender)=='false'
    assert ready()['instruments']==record['apiBefore']['instruments']
    record['cases']['same_volume_writer_exclusion']='PASS'

    record['stats']=[json.loads(line) for line in docker('stats','--no-stream','--format','{{json .}}',research,ui).splitlines()]
    for name in (research,ui):
        logs=docker('logs',name);assert env['AIQ_RESEARCH_API_KEY'] not in logs
    record['cases']['logs_no_service_key']='PASS'
    record['result']='PASS_LOCAL_ONLY'
except Exception as error:
    record['error']=str(error)
    record['result']='FAIL' if execute else 'BLOCKED'
finally:
    if browser and browser.poll() is None:
        # The PID is our still-running Popen child; its fresh-profile browser tree is owned.
        stopped=subprocess.run(['taskkill','/PID',str(browser.pid),'/T','/F'],capture_output=True,timeout=15)
        try:browser.wait(timeout=5)
        except subprocess.TimeoutExpired:
            record.setdefault('cleanupErrors',[]).append('Owned browser tree did not terminate')
            browser.kill();browser.wait(timeout=5)
    for kind,name in owned:
        if kind=='container':
            try:docker('logs',name)
            except Exception:pass
    for kind,name in reversed(owned):
        if kind=='image' and keep:continue
        try:
            if kind=='dependency':docker('image','rm',name);continue
            label=docker(kind,'inspect','--format','{{index .Config.Labels "aiq.owner"}}' if kind in ('container','image') else '{{index .Labels "aiq.owner"}}',name)
            assert label==owner,'Ownership mismatch; cleanup refused'
            docker(kind,'rm',*(['-f'] if kind in ('container','image') else []),name)
        except Exception as error:record.setdefault('cleanupErrors',[]).append(str(error))
    if record.get('cleanupErrors'):record['result']='FAIL_CLEANUP'
    (out/'result.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8',newline='\n')
    print('Owned local report: '+str(out))
    print('Result='+record['result']+'; PUBLIC_RUNTIME_VERIFIED=False')
if record['result'] not in ('PASS_LOCAL_ONLY','PREFLIGHT_READY'):sys.exit(1)

'@
    $code | & $Python -B -
    if ($LASTEXITCODE -ne 0) { throw 'Local Linux qualification failed or blocked; inspect the owned report. No deployment is authorized.' }
}
finally { foreach ($name in $names) { [Environment]::SetEnvironmentVariable($name,$saved[$name],'Process') } }

# Executed only by the manual P1 job. The Windows path above remains independent.
$pairedLinux=@'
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
import time
import urllib.request
import uuid
from pathlib import Path

ROOT = Path.cwd()
TEST = ROOT / 'tests/runtime/release_1_15'
LOCK = json.loads((TEST/'p1_dependency_locks.json').read_bytes())
OWNER = 'p1-' + uuid.uuid4().hex
LABEL = 'aiq.owner=' + OWNER
DOCKER = ['docker', '--host', 'unix:///var/run/docker.sock']
START = time.monotonic() - (time.time() - int(sys.argv[1]))
MIB = 1024**2
owned = []
pulled = {}
images = {}
phase = 'admission'
bounded = []
scratch = ROOT / '.p1'
fixture = scratch / 'work/export'
deadline = START + 1190
success = False
observations = {}
# Reuse every Windows probe assertion. Add an in-memory chart/HTTPS comparison
# over all 1,000 timestamps and closes, bound to the exact snapshot identity.
check_point = ' results[instrument]=dict('
if probe.count(check_point) != 1:
    raise ValueError('probe shape')
probe = probe.replace(check_point, ''' import hashlib
 assert s['type'] == 'full'
 rows = [(row['time'], float(row['close']).hex()) for row in s['candles']]
 digest = hashlib.sha256(json.dumps([identity,rows],sort_keys=True).encode()).hexdigest()
 results[instrument]=dict(digest=digest,''')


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
    print('P1 ' + event, flush=True)


def remaining():
    seconds = deadline - time.monotonic()
    check(seconds > 0)
    return seconds


def run(*args, data=None, limit=30, accept=(0,)):
    if phase == 'cleanup':
        remaining()
        limit = min(limit, 1.5)
    env = {k: os.environ[k] for k in ('PATH', 'HOME', 'LC_ALL') if k in os.environ}
    for key in ('AIQ_RESEARCH_API_KEY', 'AIQ_P1_KEY_HASH'):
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
        return output.read().decode().strip()


def inspect(kind, name):
    records = json.loads(run(kind, 'inspect', name))
    check(type(records) is list and len(records) == 1 and type(records[0]) is dict)
    return records[0]


def monitor(*_):
    remaining()
    if phase != 'cleanup':
        control = ROOT.parent/'control'
        check(not (control/'failed').exists())
        check(0 <= time.monotonic() - float((control/'pulse').read_text()) <= 12)
        for path, cap in bounded:
            if path.exists():
                check(sum(p.lstat().st_blocks*512 for p in path.rglob('*')) <= cap)


def package(url, dest, digest, size):
    check(url.startswith(('https://api.nuget.org/v3-flatcontainer/', 'https://files.pythonhosted.org/',
                          'https://dl.google.com/linux/chrome/deb/', 'https://deb.debian.org/debian/')))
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
    phase = 'browser_packages'
    browser = scratch/'browser'
    browser.mkdir()
    check(len(LOCK['debian']) == 186)
    for name, (_, path, digest, size) in LOCK['debian'].items():
        package('https://deb.debian.org/debian/' + path, browser/(name+'.deb'), digest, int(size))
    package('https://dl.google.com/linux/chrome/deb/pool/main/g/google-chrome-stable/google-chrome-stable_'
            + LOCK['chromeVersion'] + '_amd64.deb', browser/'chrome.deb', LOCK['chrome'], 151773312)
    package(LOCK['wheelUrl'], browser/'websockets.whl', LOCK['wheel'], MIB)
    shutil.copyfile(TEST/'wp07_browser_qualification.py', browser/'browser.py')
    # Unpack verified bytes offline. No apt resolution or package maintainer scripts.
    (browser/'Dockerfile').write_text('FROM ' + images['python'] + """
RUN --mount=type=bind,target=/input set -eu; \
    for archive in /input/*.deb; do dpkg-deb -x "$archive" /; done; \
    python -m zipfile -e /input/websockets.whl /client; \
    cp /input/browser.py /client/browser.py; chmod -R a+rX /client; \
    test -x /opt/google/chrome/chrome
ENV HOME=/tmp PYTHONDONTWRITEBYTECODE=1
USER 12003:12003
ENTRYPOINT ["python","-B","/client/browser.py"]
""")
    build('browser', browser, browser/'Dockerfile')


def build(role, context, file, *extra):
    # Public build contexts contain neither the fixture nor the temporary service key.
    # Ensure root-owned COPY results remain readable by the image's existing USER.
    for path in context.rglob('*'):
        check(not path.is_symlink())
        path.chmod(0o755 if path.is_dir() else 0o644)
    tag = OWNER + ':' + role
    owned.append(('image', tag))
    run('build', '--builder', 'default', '--platform=linux/amd64', '--network=none', '--pull=false', '--label', LABEL,
        *extra, '-f', str(file), '-t', tag, str(context), limit=180)
    meta = inspect('image', tag)
    check(meta['Config']['User'] == dict(browser='12003:12003', research='1654:1654', ui='12002:12002')[role])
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
    for folder in (work, scratch/'feed'):
        for item in [folder, *folder.rglob('*')]:
            check(not item.is_symlink())
            item.chmod(0o755 if item.is_dir() else 0o644)
    empty = scratch/'empty'
    empty.mkdir()
    vol = volume('sdk-data', empty, 1654, 'job')
    create(sdk, '--network=none', '--user', '1654:1654', '--memory=2g',
           '--memory-swap=2g', '--cpus=1', '--pids-limit=256', '--tmpfs=/tmp:rw,size=512m',
           '-v', str(work)+':/source:ro', '-v', str(scratch/'feed')+':/feed:ro',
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
    shutil.rmtree(scratch/'feed')
    check(json.loads((fixture/'fixture.json').read_bytes()) ==
          dict(testOnly=True, rowsPerInstrument=1000, readiness400=False, readiness401=True))
    service_key = (fixture/'service.key').read_text().strip()
    check(len(base64.b64decode(service_key, validate=True)) == 32)
    os.environ['AIQ_RESEARCH_API_KEY'] = service_key
    os.environ['AIQ_P1_KEY_HASH'] = hashlib.sha256(service_key.encode()).hexdigest()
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
    memory, pids, tmp = {'research': (256, 128, 32), 'ui': (512, 128, 64), 'browser': (1024, 256, 256)}[role]
    return ['--cpus=1', '--pids-limit='+str(pids), '--memory='+str(memory)+'m',
            '--memory-swap='+str(memory)+'m', '--tmpfs=/tmp:rw,nosuid,noexec,size='+str(tmp)+'m',
            '--shm-size=128m' if role == 'browser' else '--shm-size=16m']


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
    memory, pids, uid = {'research': (256,128,1654), 'ui': (512,128,12002), 'browser': (1024,256,12003)}[role]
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


def browser_run(mode):
    name = OWNER + '-' + mode
    # A tmpfs mailbox stays private to this container. No Docker socket or host control mount.
    create(name, *limits('browser'), '--network', OWNER, '-e', 'AIQ_P1='+mode,
           '-e', 'AIQ_WP07_EXTERNAL_UI_URL=http://wp07-ui:8501', '-e', 'AIQ_WP07_CONTAINER_CONTROL=/tmp',
           *(['-e', 'AIQ_P1_KEY_HASH'] if mode == 'matrix' else []), images['browser'])
    run('start', name)
    resource_check(name, 'browser')
    actions = ['stop', 'start', 'revised', 'expired'] if mode == 'matrix' else []
    handled = None
    end = time.monotonic() + (180 if actions else 40)
    sample = time.monotonic()
    while not finished(name):
        check(time.monotonic() < end)
        if mode == 'matrix' and handled != json.dumps(dict(action='stop')) and time.monotonic() >= sample:
            check(int(run('exec', research, 'du', '-sk', '/private/data').split()[0]) <= 64*1024)
            sample = time.monotonic() + 5
        if actions:
            raw = run('exec', name, 'sh', '-c', 'if test -f /tmp/browser-command.json; then cat /tmp/browser-command.json; fi')
            if raw and raw != handled:
                action = json.loads(raw)['action']
                check(action == actions.pop(0))
                lifecycle(action)
                run('exec', name, 'sh', '-ec', 'cp /tmp/browser-command.json /tmp/ack && mv /tmp/ack /tmp/browser-ack.json')
                handled = raw
        time.sleep(.2)
    check(time.monotonic() < end)
    check(not actions and inspect('container', name)['State']['ExitCode'] == 0)
    logs = run('logs', name)
    check(len(logs.encode()) < MIB)
    result = json.loads(logs.splitlines()[-1])
    if mode == 'probe':
        check(result == dict(result='SANDBOX', cases={}))
    else:
        cases = ('BTC_actual_component bounded_retention_and_gap supplied_RSI ETH_actual_component '
                 'research_outage_last_good restart_reconnect no_CDN_or_browser_upstream presets_sessions '
                 'revision_comparison_viewport retention_expiry real_timer').split()
        check(set(observations) == {'btc','eth','revised','expired'})
        check(result == dict(result='PASS', cases=dict.fromkeys(cases, 'PASS'), charts=observations))
        emit('chart_api_alignment=4x1000')
        for case in cases:
            emit(case + '=PASS')
    remove('container', name)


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
    run('start', name)
    if primary:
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
        run('stop', '-t', '5', research)
        check(finished(research))
        return
    if action == 'start':
        run('start', research)
        resource_check(research, 'research')
        check(api_check() == initial)
        return
    check(action in ('revised', 'expired', 'private'))
    run('stop', '-t', '5', research)
    check(finished(research))
    check_logs(research)
    remove('container', research)
    server(action)
    next_state = api_check()
    if action != 'private':
        for symbol in initial:
            check(next_state[symbol]['identity'] != current[symbol]['identity'])
            check(next_state[symbol]['lastClose'] != current[symbol]['lastClose'])
    else:
        check(next_state == initial)
    if action != 'private':
        observations[action] = next_state['ETH/USD']['digest']
    current = next_state


def screen():
    global phase, initial, current
    phase = 'isolation'
    owned.append(('network', OWNER))
    run('network', 'create', '--internal', '--opt', 'com.docker.network.bridge.gateway_mode_ipv4=isolated',
        '--label', LABEL, OWNER)
    net = inspect('network', OWNER)
    check(net['Internal'] and not net['EnableIPv6'] and net['Driver'] == 'bridge')
    check(net['Options']['com.docker.network.bridge.gateway_mode_ipv4'] == 'isolated')
    for role in ('research', 'ui', 'browser'):
        name = OWNER + '-check-' + role
        create(name, *limits(role), '--network', OWNER, '--entrypoint=/bin/sh', images[role], '-c', 'sleep 60')
        run('start', name)
        resource_check(name, role)
        remove('container', name)
        check(not run('ps', '-aq', '--filter', 'name=^/'+name+'$'))
    phase = 'sandbox'
    browser_run('probe')
    check(not run('ps', '-aq', '--filter', 'label='+LABEL))
    emit('renderer_sandbox=verified preflight_cleanup=verified')
    phase = 'app_start'
    volume('tls', fixture/'tls', 1654, None)
    for which in ('private', 'revised', 'expired'):
        volume(which, fixture/which, 1654, 'data')
    server('private')
    ca = fixture/'tls/ca.pem'
    ca.chmod(0o444)
    create(ui, *limits('ui'), '--network', OWNER, '--network-alias=wp07-ui', '-v', str(ca)+':/ca.pem:ro',
           '-e', 'AIQ_RESEARCH_API_KEY', '-e', 'AIQ_RESEARCH_BASE_URL=https://wp07-research:52731',
           '-e', 'AIQ_RESEARCH_CA_FILE=/ca.pem', images['ui'])
    run('start', ui)
    resource_check(ui, 'ui')
    run('exec', ui, 'sh', '-ec', 'test ! -e /private && test ! -e /tls/server.pfx')
    phase = 'https'
    initial = current = api_check()
    observations.update(btc=initial['BTC/USD']['digest'], eth=initial['ETH/USD']['digest'])
    for name, principal in ((research, 'dotnet'), (ui, 'streamlit')):
        top = run('top', name, '-eo', 'pid,user,args')
        check(len(top.splitlines()) == 2 and principal in top)
    emit('authenticated_pair=PASS denial_tls=PASS private_modes=PASS')
    phase = 'browser_matrix'
    browser_run('matrix')
    phase = 'rollback_restart'
    lifecycle('private')
    run('kill', '--signal', 'KILL', research)
    run('start', research)
    check(api_check() == initial)
    contender = OWNER + '-contender'
    server('private', contender)
    check(run('wait', contender, limit=15) == '1' and finished(contender))
    check(api_check() == initial)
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
    os.environ.pop('AIQ_P1_KEY_HASH', None)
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
'@
