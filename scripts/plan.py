"""Pure planning function: no compilation, measurements or filesystem writes."""
import random,json
def make_plan(rounds):
    rng=random.Random(20261123);entries=[]
    for round_id in range(1,rounds+1):
        configs=[(f,'-O'+str(o)) for f in ['gcc','clang'] for o in range(4)];rng.shuffle(configs)
        entries.extend({'round':round_id,'family':f,'optimization':o} for f,o in configs)
    return entries
if __name__=='__main__': print(json.dumps({'seed':20261123,'entries':make_plan(3)},indent=2))
