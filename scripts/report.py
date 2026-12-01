"""Time only the benchmark child, excluding report headers and compilation."""
import argparse,datetime,json,os,platform,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser()
for name in ['binary','cc','cxx','opt','iterations','init','flags','report','metrics']: p.add_argument('--'+name,required=True)
a=p.parse_args()
version=lambda c:subprocess.check_output([c,'--version'],text=True)
metadata={'cc':a.cc,'cxx':a.cxx,'compiler_version':version(a.cxx),'cc_version':version(a.cc),'optimization':a.opt,'iterations':int(a.iterations),'init_value':int(a.init),'size':8000,'flags':a.flags,'started':datetime.datetime.now().astimezone().isoformat(),'command':[a.binary,a.iterations,a.init]}
with Path(a.report).open('w') as f:
    f.write('## A4 sum_sequence report\n'+json.dumps(metadata,indent=2)+'\n')
    f.write('## OS\n'+Path('/etc/os-release').read_text()+'## Architecture: '+platform.machine()+'\n## PROGRAM OUTPUT\n')
    f.flush()
    start=time.perf_counter_ns()
    try:
        r=subprocess.run(metadata['command'],stdout=f,stderr=subprocess.STDOUT,timeout=600)
        metadata['run_exit']=r.returncode
    except subprocess.TimeoutExpired:
        metadata['run_exit']=124
    metadata['wall_seconds']=(time.perf_counter_ns()-start)/1e9
metadata['finished']=datetime.datetime.now().astimezone().isoformat()
Path(a.metrics).write_text(json.dumps(metadata,indent=2)+'\n')
raise SystemExit(metadata['run_exit'])
