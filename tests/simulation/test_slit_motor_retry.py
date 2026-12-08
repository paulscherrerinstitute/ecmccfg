"""Offline positive and negative controls for motor retry terminal verdict."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'integration'))
from slit.cases.motor_compliance import retry_verdict

assert retry_verdict(2,0,.003,5,.008,False)
assert retry_verdict(2,1,.025,1,.008,True)
assert retry_verdict(2,1,-.025,1,.008,True)
assert not retry_verdict(0,0,.003,5,.008,False)
assert not retry_verdict(2,1,.003,5,.008,False)
assert not retry_verdict(2,0,.02,5,.008,False)
assert not retry_verdict(6,0,.003,5,.008,False)
assert not retry_verdict(0,1,.025,1,.008,True)
assert not retry_verdict(1,1,.025,1,.008,True)
assert not retry_verdict(3,1,.025,1,.008,True)
assert not retry_verdict(2,0,.025,1,.008,True)
assert not retry_verdict(2,1,.003,1,.008,True)
print('Motor retry verdict: success, exhaustion, and negative controls passed.')
