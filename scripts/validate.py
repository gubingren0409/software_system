"""Read-only validation shared by execution and subsequent independent analysis."""
import hashlib,json,re
from pathlib import Path
def validate(directory,expected_iterations):
    d=Path(directory);m=json.loads((d/'metadata.json').read_text())
    hashes=json.loads((Path(__file__).parents[1]/'evidence/source-hashes.json').read_text())
    assert m['source_sha256']==hashes['code/sum_sequence.cpp'],'source identity'
    assert m['build_exit']==m['clean_exit']==m['report_exit']==m['run_exit']==0,'nonzero exit'
    assert m['iterations']==expected_iterations and m['init_value']==3 and m['size']==8000,'parameters'
    assert m['command'][1:]==[str(expected_iterations),'3'],'executed arguments'
    assert m['optimization'] in ['-O0','-O1','-O2','-O3'],'optimization'
    family=m['family'];cxx='g++' if family=='gcc' else 'clang++';cc='gcc' if family=='gcc' else 'clang'
    assert Path(m['cxx']).name==cxx and Path(m['cc']).name==cc,'compiler pair'
    assert ('13.3.0' if family=='gcc' else '18.1.3') in m['compiler_version'],'version'
    assert m['flags']=='-std=c++14 -Icode '+m['optimization'],'flags'
    build=(d/'build.log').read_text()
    actual=[l for l in build.splitlines() if l.startswith(m['cxx']+' ')];assert len(actual)==1,'compile command'
    assert re.findall(r'-O[0-3s]',actual[0])==[m['optimization']],'conflicting optimization'
    assert 'rm -f' in (d/'clean.log').read_text(),'clean evidence'
    data=(d/'binary').read_bytes();assert data[:5]==b'\x7fELF\x02' and data[18:20]==b'\x3e\x00','ELF'
    assert len(data)>0 and len(data)==m['binary_bytes'],'size'
    assert hashlib.sha256(data).hexdigest()==m['binary_sha256'],'binary hash'
    assert int((d/'stat-bytes.txt').read_text().strip())==len(data),'stat'
    parts=(d/'size.txt').read_text().splitlines()[-1].split();assert list(map(int,parts[:3]))==[m[k] for k in ['text','data','bss']],'sections'
    report=(d/'report.txt').read_text();raw=report.split('## PROGRAM OUTPUT\n',1)[1]
    assert not re.search(r'\b(failed|incorrect|error)\b',raw,re.I),'failure output'
    labels=re.findall(r'^\s*\d+\s+"([^"]+)"',raw,re.M)
    groups=re.findall(r'^Total absolute time for (.*): ([0-9.]+) sec',raw,re.M)
    expected=json.loads((Path(__file__).parent/'expected-output.json').read_text())
    assert labels==expected['labels'] and [g[0] for g in groups]==expected['groups'],'incomplete/reordered output'
    assert len(labels)==391 and len(groups)==10,'shape'
    assert m['wall_seconds']>0,'wall time'
    return m
if __name__=='__main__':
    import sys
    print(json.dumps(validate(sys.argv[1],int(sys.argv[2])),indent=2))
