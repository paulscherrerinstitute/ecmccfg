"""Transient CA read timeout is recoverable, but faults and writes are not hidden."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'integration'))
from slit.rig import Client

class PV:
    def __init__(self, replies, disconnect=False):
        self.replies=iter(replies)
        self.connected=True
        self.disconnect=disconnect
        self.calls=0
    def wait_for_connection(self, timeout): return self.connected
    def get(self, **kwargs):
        self.calls+=1
        assert kwargs['use_monitor'] is False
        value=next(self.replies)
        if self.disconnect: self.connected=False
        return value

for replies, disconnect, expected, calls in (
    ([None, 16386],False,16386,2),
    ([0],False,0,1),
    ([None,None],False,None,2),
    ([None,16386],True,None,1),
    ([float('nan'),16386],False,None,1),
    ([float('inf'),16386],False,None,1)):
    pv=PV(replies,disconnect)
    c=Client(lambda *args,**kwargs:pv)
    try: actual=c.get('TEST:TR_HI.MSTA')
    except RuntimeError:
        assert expected is None
    else:
        assert expected is not None and actual==expected
    assert pv.calls==calls
print('CA read handling: one transient timeout retried; persistent timeout, disconnect and nonfinite values rejected.')
