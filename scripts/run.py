"""Explicit smoke/formal modes, pre-recorded seeded order, no automatic formal launch."""
import argparse,datetime,hashlib,json,os,platform,random,shutil,subprocess,sys,fcntl
from pathlib import Path
from validate import validate
from plan import make_plan
p=argparse.ArgumentParser();p.add_argument('--mode',choices=['smoke','formal'],required=True);a=p.parse_args()
root=Path.cwd()
for relative,expected in json.loads((root/'evidence/source-hashes.json').read_text()).items():
    assert hashlib.sha256((root/relative).read_bytes()).hexdigest()==expected,'approved source changed: '+relative
lock=(root/'.experiment.lock').open('w');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
assert platform.machine()=='x86_64' and 'ID=ubuntu\n' in Path('/etc/os-release').read_text() and 'VERSION_ID="24.04"' in Path('/etc/os-release').read_text()
assert subprocess.check_output(['findmnt','-T',str(root),'-n','-o','FSTYPE'],text=True).strip()=='ext4'
for c in ['gcc','g++','clang','clang++']:
    assert ('13.3.0' if c in ['gcc','g++'] else '18.1.3') in subprocess.check_output(['/usr/bin/'+c,'--version'],text=True)
assert subprocess.check_output(['findmnt','-T',str(root),'-n','-o','FSTYPE'],text=True).strip()=='ext4','ext4 required'
for c,v in [('gcc','13.3.0'),('g++','13.3.0'),('clang','18.1.3'),('clang++','18.1.3')]:
    assert v in subprocess.check_output(['/usr/bin/'+c,'--version'],text=True)
stamp=datetime.datetime.now().strftime('%Y%m%dT%H%M%S')
base=root/'results'/('smoke' if a.mode=='smoke' else 'raw')/stamp;base.mkdir(parents=True,exist_ok=False)
iterations=100 if a.mode=='smoke' else 10000
plan=make_plan(1 if a.mode=='smoke' else 3)
(base/'plan.json').write_text(json.dumps({'mode':a.mode,'seed':20261123,'iterations':iterations,'init_value':3,'entries':plan},indent=2)+'\n')
def call(cmd,log):
    with log.open('w') as f:
        f.write('COMMAND='+json.dumps(cmd)+'\n');f.flush()
        return subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT).returncode
for item in plan:
    family,opt=item['family'],item['optimization'];d=base/('round-%02d'%item['round'])/(family+opt);d.mkdir(parents=True)
    cc,cxx=('/usr/bin/gcc','/usr/bin/g++') if family=='gcc' else ('/usr/bin/clang','/usr/bin/clang++')
    options=['CC='+cc,'CXX='+cxx,'OPTLEVEL='+opt,'ITERATIONS='+str(iterations),'INIT_VALUE=3']
    m={**item,'mode':a.mode,'status':'RUNNING','started':datetime.datetime.now().astimezone().isoformat(),'source_sha256':hashlib.sha256((root/'code/sum_sequence.cpp').read_bytes()).hexdigest()}
    try:
        m['clean_exit']=call(['make','clean']+options,d/'clean.log');assert m['clean_exit']==0
        assert not (root/'sum_sequence').exists(),'stale binary'
        m['build_exit']=call(['make','all']+options,d/'build.log');assert m['build_exit']==0
        binary=root/'sum_sequence';shutil.copy2(binary,d/'binary')
        m['binary_bytes']=binary.stat().st_size;m['binary_sha256']=hashlib.sha256(binary.read_bytes()).hexdigest()
        for cmd,name in [(['stat',str(binary)],'stat.txt'),(['stat','-c','%s',str(binary)],'stat-bytes.txt'),(['size',str(binary)],'size.txt')]:
            (d/name).write_text(subprocess.check_output(cmd,text=True))
        parts=(d/'size.txt').read_text().splitlines()[-1].split()
        m.update(dict(zip(['text','data','bss'],map(int,parts[:3]))))
        for c in [cc,cxx]:
            with (d/'compiler-paths.txt').open('a') as f:
                subprocess.run(['sh','-c','command -v "$1"; readlink -f "$1"; file "$(readlink -f "$1")"; sha256sum "$(readlink -f "$1")"','sh',c],stdout=f,stderr=subprocess.STDOUT,check=True)
        m['report_exit']=call(['make','report']+options+['REPORT_FILE='+str(d/'report.txt'),'METRICS_FILE='+str(d/'metrics.json')],d/'run.log')
        m.update(json.loads((d/'metrics.json').read_text()))
        (d/'metadata.json').write_text(json.dumps(m,indent=2)+'\n')
        validate(d,iterations);m['status']='PASS'
    except Exception as exc:
        m['status']='FAIL';m['error']=repr(exc)
    m['finished']=datetime.datetime.now().astimezone().isoformat()
    (d/'metadata.json').write_text(json.dumps(m,indent=2)+'\n')
    print(a.mode,item,m['status'],flush=True)
    if m['status']!='PASS':raise SystemExit('Stopped; failure evidence: '+str(d))
print('COMPLETED',a.mode,len(plan),base,flush=True)
