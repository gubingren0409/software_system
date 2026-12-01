"""Read frozen observations; never builds or executes a benchmark."""
from pathlib import Path
import csv,json,statistics,hashlib,re
ROOT=Path(__file__).resolve().parents[1]
BATCH='formal-20261123T105321'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def analyze():
    base=ROOT/'results'/'processed'/BATCH
    with (base/'benchmark-results.csv').open(encoding='utf-8-sig',newline='') as f: rows=list(csv.DictReader(f))
    assert len(rows)==24
    assert len({(r['round'],r['compiler'],r['optimization']) for r in rows})==24
    for r in rows:
        assert (r['iterations'],r['init_value'],r['size'],r['exit_code'],r['validation_status'])==('10000','3','8000','0','PASS')
        assert sha(ROOT/r['raw_directory']/'binary')==r['binary_sha256']
        assert sha(ROOT/'code/sum_sequence.cpp')==r['source_sha256']
        assert sha(ROOT/'Makefile')==r['makefile_sha256']
    summaries=[]
    for compiler in ('gcc','clang'):
        for opt in ('-O0','-O1','-O2','-O3'):
            selected=sorted([r for r in rows if r['compiler']==compiler and r['optimization']==opt],key=lambda r:int(r['round']))
            times=[float(r['wall_time_seconds']) for r in selected]
            m=statistics.mean(times); sd=statistics.stdev(times)
            s={'configuration':compiler+opt,'compiler':compiler,'optimization':opt,'n':3,'times_seconds':times,'mean_seconds':m,'median_seconds':statistics.median(times),'sample_sd_seconds':sd,'cv_percent':sd/m*100,'min_seconds':min(times),'max_seconds':max(times)}
            for key in ('executable_bytes','text','data','bss'):
                assert len({r[key] for r in selected})==1
                s[key]=int(selected[0][key])
            s['binary_sha256']=selected[0]['binary_sha256']
            assert len({r['binary_sha256'] for r in selected})==1
            sections=(ROOT/'evidence/analysis'/s['configuration']/'sections.txt').read_text()
            for name in ('.text','.rodata','.eh_frame'):
                match=re.search(r'\]\s+'+re.escape(name)+r'\s+\S+\s+\S+\s+\S+\s+([0-9a-fA-F]+)',sections)
                s['section_'+name[1:]+'_bytes']=int(match[1],16)
            summaries.append(s)
    dest=base/'analysis';dest.mkdir(exist_ok=True)
    (dest/'statistics.json').write_text(json.dumps(summaries,indent=2),encoding='utf-8')
    with (dest/'statistics.csv').open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.DictWriter(f,fieldnames=summaries[0].keys());writer.writeheader();writer.writerows(summaries)
    comparisons=[]
    for old,new in [('gcc-O2','gcc-O3'),('clang-O2','clang-O3')]+[(f'gcc-O{i}',f'clang-O{i}') for i in range(4)]:
        a=next(s for s in summaries if s['configuration']==old);b=next(s for s in summaries if s['configuration']==new)
        comparisons.append({'reference':old,'comparison':new,'time_reduction_percent':100*(1-b['mean_seconds']/a['mean_seconds']),'speedup':a['mean_seconds']/b['mean_seconds'],'elf_change_percent':100*(b['executable_bytes']/a['executable_bytes']-1)})
    (dest/'comparisons.json').write_text(json.dumps(comparisons,indent=2),encoding='utf-8')
    (dest/'data-provenance.json').write_text(json.dumps({'source_csv_sha256':sha(base/'benchmark-results.csv'),'source_json_sha256':sha(base/'benchmark-results.json'),'observations':24,'performance_source':BATCH,'removed_observations':0,'new_measurements':0},indent=2),encoding='utf-8')
    return rows,summaries,comparisons
if __name__=='__main__':
    _,s,_=analyze();print(json.dumps(s,indent=2))
