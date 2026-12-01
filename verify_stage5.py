"""Read-only verification of frozen A4 teacher submission. Never builds or runs binaries."""
from pathlib import Path
import hashlib,csv,json,re,statistics,math,sys
ROOT=Path(__file__).resolve().parent;BATCH='formal-20261123T105321'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def js(p):return json.loads(p.read_text('utf-8-sig'))
def close(a,b):assert math.isclose(float(a),float(b),rel_tol=1e-11,abs_tol=1e-11),(a,b)
def verify():
 listed={}
 for line in (ROOT/'SHA256SUMS.txt').read_text('utf8').splitlines():
  h,n=line.split('  ',1);p=ROOT/n;assert n not in listed and p.resolve().is_relative_to(ROOT.resolve())
  assert sha(p)==h,n;listed[n]=h
 actual={p.relative_to(ROOT).as_posix() for p in ROOT.rglob('*') if p.is_file() and '.git' not in p.relative_to(ROOT).parts};assert set(listed)==actual-{'SHA256SUMS.txt'}
 assert sha(ROOT/'Makefile')=='f4719a83a4e69f563da11c9c2daaa28e2364ee553203f5e403219d43978c75fc'
 assert sha(ROOT/'code/sum_sequence.cpp')=='ce7a373aa5fc9cd2fae3289b149ab7402051d8427619066dcba0640d38276254'
 assert sha(ROOT/'README.md')=='463ef927f9abc4911eb10154f75144637ded662d95737714df1137557b41632d'
 for n,h in js(ROOT/'evidence/source-hashes.json').items():assert sha(ROOT/n)==h,n
 processed=ROOT/'results/processed'/BATCH
 rows=list(csv.DictReader((processed/'benchmark-results.csv').open(encoding='utf-8-sig',newline='')));records=js(processed/'benchmark-results.json')
 assert len(rows)==len(records)==24 and len({(r['round'],r['compiler'],r['optimization']) for r in rows})==24
 expected=js(ROOT/'scripts/expected-output.json');plan=js(ROOT/'results/raw'/BATCH/'plan.json')
 assert [(int(r['round']),r['compiler'],r['optimization']) for r in rows]==[(e['round'],e['family'],e['optimization']) for e in plan['entries']]
 for r,j in zip(rows,records):
  for k,v in r.items():
   if isinstance(j[k],(float,int)):close(v,j[k])
   elif isinstance(j[k],str):assert v==j[k]
   else:assert json.loads(v)==j[k]
  d=ROOT/r['raw_directory'];m=js(d/'metadata.json');q=js(d/'metrics.json')
  assert m['mode']=='formal' and m['status']=='PASS' and m['binary_reuse'] is False
  assert all(m[k]==0 for k in ['clean_exit','build_exit','report_exit','run_exit'])
  assert (m['iterations'],m['init_value'],m['size'])==(10000,3,8000) and m['command']==['./sum_sequence','10000','3']
  assert m['flags']=='-std=c++14 -Icode '+r['optimization']
  assert ('13.3.0' if r['compiler']=='gcc' else '18.1.3') in m['compiler_version']
  assert m['source_sha256']==sha(ROOT/'code/sum_sequence.cpp') and m['makefile_sha256']==sha(ROOT/'Makefile')
  for file in ['clean.log','build.log','run.log','metadata.json','metrics.json','report.txt','compiler-paths.txt','stat.txt','stat-bytes.txt','size.txt','binary','binary.sha256','system-before.json','system-after.json','command-resource.txt']:assert (d/file).is_file()
  for kind in ['clean','build']:assert json.loads((d/(kind+'.log')).read_text('utf8').splitlines()[0].removeprefix('COMMAND='))==m[kind+'_command']
  lines=[l for l in (d/'build.log').read_text('utf8').splitlines() if l.startswith(m['cxx']+' ')];assert len(lines)==1 and re.findall(r'-O[0-3]',lines[0])==[r['optimization']]
  assert 'rm -f' in (d/'clean.log').read_text('utf8')
  b=(d/'binary').read_bytes();assert b[:5]==b'\x7fELF\x02' and b[18:20]==b'\x3e\x00'
  assert sha(d/'binary')==r['binary_sha256']==m['binary_sha256']==(d/'binary.sha256').read_text('utf8').split()[0]
  assert len(b)==int(r['executable_bytes'])==m['binary_bytes']==int((d/'stat-bytes.txt').read_text('utf8'))
  assert list(map(int,(d/'size.txt').read_text('utf8').splitlines()[-1].split()[:3]))==[int(r[k]) for k in ['text','data','bss']]
  output=(d/'report.txt').read_text('utf8').split('## PROGRAM OUTPUT\n',1)[1]
  assert not re.search(r'\b(failed|incorrect|error)\b',output,re.I)
  assert re.findall(r'^\s*\d+\s+"([^"]+)"',output,re.M)==expected['labels'] and len(expected['labels'])==391
  totals=re.findall(r'^Total absolute time for (.*): ([0-9.]+) sec',output,re.M);assert len(totals)==10 and [g[0] for g in totals]==expected['groups']
  close(sum(float(t[1]) for t in totals),r['internal_time']);close(q['wall_seconds'],r['wall_time_seconds']);close(m['wall_seconds'],r['wall_time_seconds'])
 for n in range(1,4):
  g=js(ROOT/'results/raw'/BATCH/f'round-{n:02d}-check.json');assert g['status']=='PASS' and g['configurations_checked']==8
 for s in js(processed/'analysis/statistics.json'):
  rr=sorted([r for r in rows if r['compiler']+r['optimization']==s['configuration']],key=lambda r:int(r['round']))
  t=[float(r['wall_time_seconds']) for r in rr];assert len(t)==3 and t==s['times_seconds']
  for k,v in [('mean_seconds',statistics.mean(t)),('median_seconds',statistics.median(t)),('sample_sd_seconds',statistics.stdev(t)),('cv_percent',100*statistics.stdev(t)/statistics.mean(t)),('min_seconds',min(t)),('max_seconds',max(t))]:close(s[k],v)
  assert len({r['binary_sha256'] for r in rr})==1
 report=ROOT/'README.md';text=report.read_text('utf8');assert all('## Write-up '+str(n) in text for n in range(1,6))
 images=re.findall(r'!\[[^\]]*\]\(([^)]+)\)',text);assert len(images)==6
 for rel in images:
  b=(report.parent/rel).read_bytes();assert b[:8]==b'\x89PNG\r\n\x1a\n' and min(int.from_bytes(b[16:20],'big'),int.from_bytes(b[20:24],'big'))>0
 for md in [ROOT/'README.md',report]:
  for rel in re.findall(r'\]\(([^)]+)\)',md.read_text('utf8')):
   if '://' not in rel:assert (md.parent/rel.split('#')[0]).exists(),rel
 assert not (ROOT/'results/smoke').exists()
 return dict(status='PASS',files=len(actual),formal_records=24,binaries=24,round_gates=3,statistics_groups=8,report_images=6,formal_plots=4,source_makefile_report_hashes='SOURCE_MAKEFILE_UNCHANGED_README_LINKS_ADJUSTED',perf='NOT_PERFORMED_OPTIONAL',new_benchmark_runs=0)
if __name__=='__main__':
 if not __debug__:raise RuntimeError('Do not disable assertions with -O')
 print(json.dumps(verify(),ensure_ascii=False,indent=2))
