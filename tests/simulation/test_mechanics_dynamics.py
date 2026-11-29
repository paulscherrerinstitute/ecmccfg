#!/usr/bin/env python3
"""Analytic dynamics, backlash, encoder and deterministic stream checks."""
import math
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"tools/simulation"))
from mechanics.dynamics import advance
from mechanics.transmission import play
from mechanics.sensor import Sensor, encode, unwrap

def close(a,b,tol=1e-10):
    assert abs(a-b)<=tol, (a,b)

q=v=0.
for _ in range(200):
    q,v=advance(q,v,.1,.02,0.,0.,0.,.001)
close(q,.1)
close(v,1.)
q,v=0.,1.
for _ in range(200):
    q,v=advance(q,v,0.,.02,.1,0.,0.,.001)
close(v,math.exp(-1))
close(q,(1-math.exp(-1))/5)
for sign in (-1,1):
    for u in (.014,.015):
        assert advance(0.,0.,sign*u,.02,0.,.01,.015,.1)==(0.,0.)
    assert sign*advance(0.,0.,sign*.016,.02,0.,.01,.015,.1)[1]>0
    q,v=advance(0.,sign*.1,0.,.02,0.,.01,.015,.3)
    close(q,sign*.01)
    assert v==0.
    assert sign*advance(0.,sign*.1,-sign*.03,.02,0.,.01,.015,.3)[1]<0
q,v=0.,.37
for _ in range(10000):
    q,v=advance(q,v,0.,.02,0.,0.,0.,.001)
close(v,.37,1e-12)
close(q,3.7)
for sign in (-1,1):
    y=0.
    for x in (.001,0.,-.001):
        close(play(sign*x,y,.002),0.)
    close(play(-sign*.0015,y,.002),-sign*.0005)
close(play(.5,0.,0.),.5)
s=Sensor(42,"slide")
n={"distribution":"uniform","peak":1e-5}
values=[s.sample(n,i) for i in range(100000)]
assert max(map(abs,values))<=1e-5
assert abs(sum(values)/len(values))<5e-5/math.sqrt(3*len(values))
assert values[:10]==[Sensor(42,"slide").sample(n,i) for i in range(10)]
assert values[0]!=Sensor(42,"other").sample(n,0)
n={"distribution":"gaussian","sigma":1e-6}
values=[s.sample(n,i) for i in range(100000)]
mean=sum(values)/len(values)
var=sum((x-mean)**2 for x in values)/len(values)
assert abs(mean)<5e-6/math.sqrt(len(values))
assert abs(var/1e-12-1)<.03
n["clip_abs"]=1e-6
assert all(abs(s.sample(n,i))<=1e-6 for i in range(1000))
e={"bias":0.,"counts_per_output_unit":1.,"counter_bits":16,"signed":False}
assert encode(-1,e)==65535
assert encode(2.5,e)==2
e["signed"]=True
assert encode(65535,e)==-1
assert unwrap(5,65530,16)==65541
try:
    unwrap(32768,0,16)
except ValueError:
    pass
else:
    raise AssertionError("ambiguous wrap accepted")
print("mechanics numeric checks passed")
