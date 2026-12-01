"""Auxiliary localization using rounded original clock group totals, not wall times."""
from analyze_final import ROOT,BATCH,analyze
import re,json,csv,statistics
rows,_,_=analyze();data=[]
for r in rows:
    text=(ROOT/r['raw_directory']/'report.txt').read_text()
    groups=re.findall(r'Total absolute time for (.*?) sum_sequence: ([0-9.]+) sec',text)
    assert len(groups)==10
    for kind,seconds in groups:data.append({'round':int(r['round']),'configuration':r['compiler']+r['optimization'],'type':kind,'rounded_internal_cpu_seconds':float(seconds)})
out=ROOT/'results/processed'/BATCH/'analysis'
with (out/'group-cpu-analysis.csv').open('w',newline='',encoding='utf-8-sig') as f:
    w=csv.DictWriter(f,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
summary={}
for config in ['gcc-O2','gcc-O3','clang-O2','clang-O3']:
    summary[config]={kind:statistics.mean(d['rounded_internal_cpu_seconds'] for d in data if d['configuration']==config and d['type']==kind) for kind in dict(groups)}
(out/'group-cpu-means.json').write_text(json.dumps(summary,indent=2))
print(json.dumps(summary,indent=2))
