"""Stage-four collection layer; reuse frozen Makefile/report/validator unchanged.
Adds round gates, host snapshots and command CPU accounting required for this stage.
"""
from pathlib import Path
import datetime,fcntl,hashlib,json,os,platform,re,shutil,subprocess,sys,time
sys.dont_write_bytecode=True
project=Path('/home/gubingren/a4-stage3-20261123-local/A4')
e=Path('/mnt/e/software_system/A4/evidence/stage4')
pre=json.loads((e/'preflight-linux.json').read_text());assert pre['status']=='PASS'
assert json.loads((e/'preflight-windows.json').read_text())['status']=='PASS'
os.chdir(project);sys.path.insert(0,str(project/'scripts'))
from validate import validate
from plan import make_plan
def now():return datetime.datetime.now().astimezone().isoformat()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,data):p.write_text(json.dumps(data,indent=2)+'\n')
def capture(cmd,path):
    with path.open('w') as f:
        f.write('COMMAND='+json.dumps(cmd)+'\n');f.flush()
        p=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT)
    return p.returncode
frozen=pre['frozen_files']
def frozen_check():
    for f in frozen:assert sha(project/f['path'])==f['sha256'],'Frozen baseline mismatch: '+f['path']
    assert platform.machine()=='x86_64'
    assert subprocess.check_output(['findmnt','-T',str(project),'-n','-o','FSTYPE'],text=True).strip()=='ext4'
def snapshot(item):
    mem={}
    for line in Path('/proc/meminfo').read_text().splitlines():
        key,value=line.split(':',1);mem[key]=value.strip()
    model=next(line.split(':',1)[1].strip() for line in Path('/proc/cpuinfo').read_text().splitlines() if line.startswith('model name'))
    return {'timestamp':now(),'configuration':item,'cpu_model':model,'logical_cpus':os.cpu_count(),'loadavg':Path('/proc/loadavg').read_text().strip(),'memory':mem,
            'processes_by_cpu':subprocess.check_output(['ps','-eo','pid,comm,pcpu,pmem,etime','--sort=-pcpu'],text=True).splitlines()[:26]}
def round_check(round_id,entries,base):
    checked=[];signatures=set()
    for item in entries:
        d=base/('round-%02d'%round_id)/(item['family']+item['optimization']);m=validate(d,10000)
        assert m['status']=='PASS' and m['mode']=='formal' and m['round']==round_id
        assert all(m[k]==item[k] for k in ['family','optimization'])
        for name in ['compiler-paths.txt','system-before.json','system-after.json','command-resource.txt','binary.sha256']:assert (d/name).is_file()
        assert (d/'binary.sha256').read_text().split()[0]==sha(d/'binary')
        signatures.add((m['family'],m['optimization']));checked.append({'family':m['family'],'optimization':m['optimization'],'wall_seconds':m['wall_seconds'],'binary_sha256':m['binary_sha256']})
    assert len(checked)==len(signatures)==8
    frozen_check()
    return {'round':round_id,'checked_at':now(),'status':'PASS','configurations_checked':8,'actual_order':entries,'records':checked,'next_round_allowed':round_id<3}
frozen_check()
assert sorted(p.name for p in (project/'results/raw').iterdir())==['.gitkeep']
lock=(project/'.experiment.lock').open('w');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
plan=json.loads((project/'evidence/formal-order.json').read_text());assert plan==pre['approved_plan'] and plan['entries']==make_plan(3)
stamp=datetime.datetime.now().strftime('%Y%m%dT%H%M%S')
base=project/'results/raw'/('formal-'+stamp);base.mkdir(exist_ok=False)
dump(base/'plan.json',{'mode':'formal','seed':20261123,'iterations':10000,'init_value':3,'size':8000,'entries':plan['entries'],'created':now()})
dump(base/'execution-provenance.json',{'collector':str(Path(__file__).resolve()),'collector_sha256':sha(Path(__file__)),'preflight_sha256':sha(e/'preflight-linux.json'),'frozen_stage3_runner_not_modified':True,'invoked_build_and_report':'unchanged approved Makefile and scripts/report.py','extra_layer':'Round gates, snapshots, command-level /usr/bin/time CPU accounting and explicit evidence files','started':now()})
(e/'active-batch.txt').write_text(str(base)+'\n')
print('FORMAL_BATCH',base,flush=True)
for round_id in [1,2,3]:
    entries=[x for x in plan['entries'] if x['round']==round_id]
    for seq,item in enumerate(entries,1):
        frozen_check()
        family,opt=item['family'],item['optimization'];d=base/('round-%02d'%round_id)/(family+opt);d.mkdir(parents=True,exist_ok=False)
        cc,cxx=('/usr/bin/gcc','/usr/bin/g++') if family=='gcc' else ('/usr/bin/clang','/usr/bin/clang++')
        options=['CC='+cc,'CXX='+cxx,'OPTLEVEL='+opt,'ITERATIONS=10000','INIT_VALUE=3']
        m={**item,'mode':'formal','status':'RUNNING','sequence_in_round':seq,'job_started':now(),'source_sha256':sha(project/'code/sum_sequence.cpp'),'makefile_sha256':sha(project/'Makefile'),'binary_reuse':False}
        dump(d/'metadata.json',m)
        failure_kind='ENVIRONMENT_EXCEPTION'
        try:
            versions={}
            with (d/'compiler-paths.txt').open('w') as f:
                for c in [cc,cxx]:
                    version=subprocess.check_output([c,'--version'],text=True);versions[c]=version
                    assert ('13.3.0' if family=='gcc' else '18.1.3') in version
                    real=Path(c).resolve();f.write('COMMAND='+c+' --version\n'+version+'\nENTRY='+c+'\nREAL='+str(real)+'\nSHA256='+sha(real)+'\n')
                    f.write(subprocess.check_output(['file',c,str(real)],text=True))
            m['clean_command']=['make','clean']+options;m['build_command']=['make','all']+options
            failure_kind='BUILD_FAILURE'
            m['clean_exit']=capture(m['clean_command'],d/'clean.log');assert m['clean_exit']==0
            assert not (project/'sum_sequence').exists(),'clean did not remove previous binary'
            m['build_exit']=capture(m['build_command'],d/'build.log');assert m['build_exit']==0
            binary=project/'sum_sequence';shutil.copy2(binary,d/'binary')
            m['binary_bytes']=binary.stat().st_size;m['binary_sha256']=sha(binary);(d/'binary.sha256').write_text(m['binary_sha256']+'  binary\n')
            for cmd,name in [(['stat',str(binary)],'stat.txt'),(['stat','-c','%s',str(binary)],'stat-bytes.txt'),(['size',str(binary)],'size.txt')]:
                (d/name).write_text(subprocess.check_output(cmd,text=True))
            parts=(d/'size.txt').read_text().splitlines()[-1].split();m.update(dict(zip(['text','data','bss'],map(int,parts[:3]))))
            before=snapshot(item);before['compiler_versions']=versions;dump(d/'system-before.json',before)
            assert 'AMD Ryzen 9 7940HX' in before['cpu_model']
            m['load_observations']=[]
            if float(before['loadavg'].split()[0])>before['logical_cpus']:m['load_observations'].append('load1 exceeds visible logical CPU count; retained')
            if int(before['memory']['MemAvailable'].split()[0])<512*1024:m['load_observations'].append('MemAvailable below 512MiB; retained')
            failure_kind='MEASUREMENT_FAILURE'
            m['report_command']=['make','report']+options+['REPORT_FILE='+str(d/'report.txt'),'METRICS_FILE='+str(d/'metrics.json')]
            command=['/usr/bin/time','-v','-o',str(d/'command-resource.txt')]+m['report_command']
            m['report_exit']=capture(command,d/'run.log')
            after=snapshot(item);after['compiler_versions']=versions;dump(d/'system-after.json',after)
            m.update(json.loads((d/'metrics.json').read_text()))
            failure_kind='PROGRAM_OR_OUTPUT_FAILURE' if m['run_exit'] else 'DATA_VALIDATION_FAILURE'
            dump(d/'metadata.json',m);validate(d,10000)
            raw=(d/'report.txt').read_text().split('## PROGRAM OUTPUT\n',1)[1]
            m['internal_group_times']=[{'group':g,'clock_seconds_printed':float(s)} for g,s in re.findall(r'^Total absolute time for (.*): ([0-9.]+) sec',raw,re.M)]
            m['internal_clock_sum_seconds']=sum(g['clock_seconds_printed'] for g in m['internal_group_times'])
            resource=(d/'command-resource.txt').read_text()
            for key,pattern in [('report_command_cpu_user_seconds',r'User time \(seconds\): ([0-9.]+)'),('report_command_cpu_system_seconds',r'System time \(seconds\): ([0-9.]+)')]:m[key]=float(re.search(pattern,resource).group(1))
            m['cpu_time_scope']='GNU time wraps make report: includes make, Python header/report overhead and benchmark; distinct from benchmark-only wall and internal clock groups'
            m['status']='PASS'
        except BaseException as exc:
            m['status']='FAIL';m['failure_kind']=failure_kind;m['error']=repr(exc)
            if not (d/'system-after.json').exists():dump(d/'system-after.json',snapshot(item))
        m['job_finished']=now();dump(d/'metadata.json',m)
        print('FORMAL',round_id,seq,family,opt,m['status'],m.get('wall_seconds'),flush=True)
        if m['status']!='PASS':raise SystemExit('STOP; preserve failure: '+str(d))
    try:
        result=round_check(round_id,entries,base)
    except BaseException as exc:
        dump(base/('round-%02d-check.json'%round_id),{'round':round_id,'status':'FAIL','error':repr(exc),'checked_at':now()})
        raise SystemExit('STOP: round audit failed')
    dump(base/('round-%02d-check.json'%round_id),result)
    print('ROUND_AUDIT',round_id,'PASS',flush=True)
dump(base/'completion.json',{'status':'PASS','rounds':3,'runs':24,'finished':now()})
print('FORMAL_COMPLETE_24',base,flush=True)
