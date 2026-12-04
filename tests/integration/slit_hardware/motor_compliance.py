"""Opt-in hardware motor compliance; all motion stays inside the rig envelope."""
import unittest
from contextlib import contextmanager
from slit.cases.motor_compliance import status_matches
from slit_motion_checks import MotionExpectation
from slit_recovery import motor_idle

PHYSICAL = ('TR_LO', 'TR_HI')
VIRTUAL = ('CENTERY', 'GAPY')
AXES = PHYSICAL + VIRTUAL


class HardwareMotorTests(unittest.TestCase):
    axis = 'TR_HI'

    @property
    def step(self):
        step = min(.5, self.rig.profile['step']/4)
        self.assertGreater(step, 8*self.rig.profile['tolerance'])
        return step

    @property
    def speed(self):
        return min(self.rig.profile['velocity'], self.step/3)

    def get(self, field, axis=None):
        return self.rig.get(axis or self.axis, field)

    def write(self, field, value, axis=None, ordinary=False):
        rig, axis = self.rig, axis or self.axis
        if not rig.authorized or axis not in AXES:
            raise RuntimeError('hardware identity preflight required')
        if field not in ('.CNEN','.VELO','.ACCL','.VBAS','.JVEL','.JAR',
                         '.SPMG','.JOGF','.JOGR','.BDST','.BVEL','.BACC',
                         '.RTRY','.RMOD','.RDBD','.SPDB','.MRES','.SET','.FOFF'):
            raise RuntimeError('unsupported compliance setting')
        rig.touched.add(axis)
        return rig.client.put(rig.prefix+axis+field, value, wait=not ordinary,
                              notify=not ordinary)

    @contextmanager
    def settings(self, *fields):
        saved = {f:self.get(f) for f in fields}
        try:
            yield saved
        finally:
            self.rig.stop_and_disable_axes()
            for f,v in saved.items():
                self.write(f,v)
            self.rig.wait_configuration(lambda: all(abs(self.get(f)-v)<1e-8
                 for f,v in saved.items()), 'original motor settings restored')

    def setUp(self):
        rig = self.rig
        rig.stop_and_disable_axes()
        rig.wait(lambda: motor_idle(rig, AXES), 'all motor records idle')
        rig.sync_motor(self.axis)
        self.origin = self.get('-PosAct')
        self.saved_speed = self.get('.VELO')
        self.addCleanup(self.write,'.VELO',self.saved_speed)

    def tearDown(self):
        self.rig.stop_and_disable_axes()
        self.rig.motion_expectation = None

    def enable(self, axis, interface, value):
        if interface == 'motor':
            self.write('.CNEN',value,axis,ordinary=True)
        else:
            self.rig.native_put(axis,'-EnaCmd',value)

    def power(self, axis, value):
        return (self.get('-EnaAct',axis)==value
                and self.get('-EnaCmd-RB',axis)==value
                and status_matches(self.get('.MSTA',axis),power=value))

    def positions(self):
        return {a:self.get('-PosAct',a) for a in PHYSICAL}

    def held(self, positions):
        for axis,pos in positions.items():
            self.rig.holds_position(axis,pos,seconds=.2)

    def command(self, field, value, target, ordinary=False):
        rig=self.rig
        rig.healthy()
        rig.validate_target(self.axis,target)
        rig.touched.add(self.axis)
        rig.stop_requested=False
        if not ordinary:
            rig.motion_expectation=MotionExpectation(rig,self.axis)
        return rig.client.put(rig.prefix+self.axis+field,value,wait=False,notify=not ordinary)

    def finish(self, target, complete):
        self.rig.finish(self.axis,target,complete)
        self.rig.wait(lambda:motor_idle(self.rig,AXES),'terminal motor flags')

    def move(self,target,field='.VAL',value=None):
        self.assertTrue(self.rig.idle())
        self.write('.VELO',self.speed)
        if value is None: value=self.rig.user_position(self.axis,target)
        self.finish(target,self.command(field,value,target))

    def test_hw_motor_relative_dial_raw(self):
        o,d=self.origin,self.step
        self.move(o+d,'.RLV',d)
        self.move(o+2*d,'.RLV',d)
        self.move(o-d,'.DVAL',o-d)
        res=self.get('.MRES')
        self.assertNotEqual(res,0)
        raw=round((o+d)/res)
        self.move(raw*res,'.RVAL',raw)
        self.assertAlmostEqual(self.get('.RRBV')*res,self.get('.DRBV'),
                               delta=max(abs(res),self.rig.profile['tolerance']))
        self.move(o)

    def test_hw_motor_retarget(self):
        rig,o,d=self.rig,self.origin,self.step
        for field,target in (('.VAL',o+d),('.DVAL',o-d)):
            self.write('.VELO',self.speed/2)
            complete=self.command('.VAL',o+2*d,o+2*d)
            rig.wait(lambda:self.get('-Busy') and self.get('-PosAct')>o+d/4,
                     'moving before retarget')
            self.assertFalse(complete.is_set())
            self.command(field,target,target,ordinary=True)
            self.finish(target,complete)
            self.move(o)

    def test_hw_motor_deadband(self):
        rig,o=self.rig,self.origin
        with self.settings('.SPDB','.RDBD'):
            self.write('.SPDB',4*rig.profile['tolerance'])
            self.write('.RDBD',rig.profile['tolerance'])
            self.move(o+self.step)
            before=self.positions()
            for target in (o+self.step,o+self.step+rig.profile['tolerance']):
                complete=rig.put(self.axis,'.VAL',target)
                rig.wait(lambda:complete.is_set() and motor_idle(rig,AXES),'deadband completion')
                self.held(before)
            self.move(o)

    def test_hw_motor_msta_motion(self):
        rig,o=self.rig,self.origin
        self.enable(self.axis,'native',1)
        rig.wait(lambda:self.power(self.axis,1),'MSTA power on')
        for direction,target in ((True,o+self.step),(False,o)):
            self.write('.VELO',self.speed)
            complete=self.command('.VAL',target,target)
            rig.wait(lambda:status_matches(self.get('.MSTA'),moving=True,done=False,
                      direction=direction,problem=False),'MSTA moving direction')
            self.finish(target,complete)
        self.enable(self.axis,'native',0)
        rig.wait(lambda:self.power(self.axis,0) and status_matches(self.get('.MSTA'),
                 done=True,moving=False,problem=False,comm_error=False),'MSTA disabled done')

    def test_hw_motor_speed_settings(self):
        rig,o=self.rig,self.origin
        with self.settings('.ACCL','.VBAS'):
            self.write('.VBAS',0)
            for speed,target,ramp in ((self.speed,o+self.step,.4),(self.speed/2,o,.6)):
                self.write('.VELO',speed)
                self.write('.ACCL',ramp)
                complete=self.command('.VAL',target,target)
                rig.wait(lambda:self.get('-Busy') and abs(self.get('-TgtVelCmd')-speed)<.002,
                         'motor velocity reaches native command')
                self.finish(target,complete)

    def test_hw_motor_retry_clean(self):
        with self.settings('.RTRY','.RMOD','.RDBD'):
            self.write('.RDBD',2*self.rig.profile['tolerance'])
            for count in (0,2):
                self.write('.RTRY',count)
                self.write('.RMOD',0)
                self.move(self.origin+self.step)
                self.assertEqual(self.get('.RCNT'),0)
                self.assertEqual(self.get('.MISS'),0)
                self.move(self.origin)

    def test_hw_motor_rapid_enable_cancel(self):
        rig=self.rig
        for axis in PHYSICAL:
            for first,second in (('motor','native'),('native','motor')):
                rig.stop_and_disable_axes()
                before=self.positions()
                for _ in range(3):
                    self.enable(axis,first,1)
                    self.enable(axis,second,0)
                    rig.wait(lambda:self.power(axis,0),'cancel pending enable')
                self.held(before)
                self.enable(axis,first,1)
                rig.wait(lambda:self.power(axis,1),'fresh enable after cancellation')
                rig.move(axis,before[axis]+self.step)
                rig.move(axis,before[axis])
                rig.stop_and_disable_axes()

    def test_hw_motor_master_enable_during_slave(self):
        rig=self.rig
        for slave,master,interface in (('TR_LO','CENTERY','motor'),('TR_HI','GAPY','native')):
            rig.stop_and_disable_axes()
            origin=self.get('-PosAct',slave)
            target=origin+self.step
            rig.validate_target(slave,target)
            if slave not in rig.saved_velocity:
                rig.saved_velocity[slave]=self.get('.VELO',slave)
            self.write('.VELO',self.speed/2,slave)
            rig.motion_expectation=MotionExpectation(rig,slave)
            complete=rig.put(slave,'.VAL',target)
            rig.wait(lambda:self.get('-Busy',slave) and self.get('-PosAct',slave)>origin+self.step/5,
                     'slave owns trajectory')
            self.enable(master,interface,1)
            rig.wait(lambda:self.get('-Busy',slave) and all(self.get('-EnaAct',a)==0
                     and self.get('-Blocked',a)==1 for a in VIRTUAL),'master cannot steal trajectory')
            rig.finish(slave,target,complete)
            rig.move(slave,origin)


MOTOR_NAMES = tuple(name for name in vars(HardwareMotorTests) if name.startswith('test_'))
