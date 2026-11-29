"""Exact constant-effort segments with bounded stick/slip transitions."""
import math


def _segment(q, v, force, mass, damping, dt):
    a = force / mass
    z = damping / mass * dt
    if z < 1e-4:
        # Stable Taylor expansions of (1-exp(-z))/z and its integral.
        p = 1-z/2+z*z/6-z**3/24+z**4/120
        r = .5-z/6+z*z/24-z**3/120+z**4/720
    else:
        p = -math.expm1(-z)/z
        r = (1-p)/z
    return q + v*dt*p + a*dt*dt*r, v*math.exp(-z)+a*dt*p


def advance(q, v, effort, mass, damping, coulomb, static, dt):
    """Integrate one constant-input step; friction alone cannot reverse motion."""
    if v == 0:
        if abs(effort) <= static:
            return q, 0.
        sign = math.copysign(1., effort)
        return _segment(q, 0., effort-sign*coulomb, mass, damping, dt)
    sign = math.copysign(1., v)
    force = effort-sign*coulomb
    q1, v1 = _segment(q, v, force, mass, damping, dt)
    if v1*sign > 0:
        return q1, v1
    if force*sign >= 0:
        return q1, 0.
    # Solve for the zero-velocity event analytically.
    t0 = -mass*v/force
    k = damping/mass
    t = math.log1p(k*t0)/k if k and k*t0 else t0
    t = min(dt, max(0., t))
    qs, _ = _segment(q, v, force, mass, damping, t)
    if abs(effort) <= static:
        return qs, 0.
    return _segment(qs, 0., effort-math.copysign(coulomb, effort),
                    mass, damping, dt-t)


def drive_effort(drive, q, v, command, enabled=True, quick_stop=False,
                 quick_stop_effort=0.):
    """Return (bounded effort, saturation flag). Commands use output SI units."""
    if quick_stop:
        raw = -math.copysign(quick_stop_effort, v) if v else 0.
    elif not enabled:
        return 0., False
    elif drive["mode"] == "effort":
        raw = command
    else:
        target = command
        if drive["mode"] == "csp":
            target = drive["kp"]*(command-q)
        vmax = drive["velocity_max"]
        target = min(vmax, max(-vmax, target))
        raw = drive["kv"]*(target-v)
    limit = drive["effort_max"]
    return min(limit, max(-limit, raw)), abs(raw) > limit
