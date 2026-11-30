"""Opt-in mechanical-only transport. Scheduler never performs CA calls."""
from dataclasses import dataclass, field
import logging
import math
import os
import threading
import time
import ds402
import el7041
from .native import Adapter, validate_target


def require_isolation(prefix, env=None):
    env = os.environ if env is None else env
    if not prefix.endswith(":SIM:"):
        raise ValueError("mechanics requires a dedicated :SIM: prefix")
    if env.get("EPICS_CA_AUTO_ADDR_LIST", "").upper() != "NO" or env.get(
            "EPICS_CA_ADDR_LIST", "").split() != ["127.0.0.1"]:
        raise ValueError("mechanics requires localhost-only CA discovery")
    if env.get("EPICS_CA_NAME_SERVERS", "").strip():
        raise ValueError("CA name servers not supported in isolated mode")


def compatible_hardware(requested, discovered):
    # Legacy EL7211-9014 scripts reported EL7211-0010. Both share the
    # identical CSV PDO contract; native record validation remains mandatory.
    return requested == discovered or {requested, discovered} == {"EL7211-9014", "EL7211-0010"}


def plan(config, slaves, settings):
    result, used = [], set()
    for key, axis in config.axes.items():
        t = axis["target"]
        matches = [s for s in slaves if s.master == t["master"] and
                   s.position == t["slave"] and compatible_hardware(t["hardware"], s.hardware)]
        if len(matches) != 1:
            raise ValueError(f"{key}: target {t['hardware']} at ec{t['master']}.s{t['slave']} not found; discovered: " + ", ".join(f"{s.base_path}={s.hardware}" for s in slaves))
        s = matches[0]
        hw, channel = s.hardware, t["channel"]
        module = ds402 if ("72" in hw or "7062" in hw) else el7041
        if channel != "01" and "7062" not in hw:
            raise ValueError("single-channel target requires channel 01")
        path = s.base_path+".ch"+channel
        values = dict(settings.get(s.base_path, {}))
        values.update(settings.get(path, {}))
        used.update((s.base_path, path))
        if "initial_position_revs" in values:
            raise ValueError("mechanics owns initial position")
        if "channel" in values and str(values.pop("channel")).zfill(2) != channel:
            raise ValueError("conflicting channel override")
        if module is ds402:
            values.setdefault("mode", axis["drive"]["mode"])
        options = module.Settings(**values)
        validate_target(axis, module, options)
        result.append((key, s, channel, module, options))
    if set(settings)-used:
        raise ValueError("settings include non-mechanical targets")
    return result


@dataclass
class Mailbox:
    lock: object = field(default_factory=threading.Lock)
    ready: object = field(default_factory=threading.Event)
    command: object = None
    feedback: object = None
    ack: int = 0
    ack_time: float = 0.
    error: object = None
    adapter: object = None


def run_mechanics(config, slaves, prefix, settings, pv_factory, thread_factory,
                  timeout, duration=None, check_only=False):
    """One CA worker per target, latest-only exchange, explicit start.
    
    Other separately launched simulators must be stopped by the operator.
    A fault stops this run; no automatic reset or axis motion is issued.
    """
    require_isolation(prefix)
    targets = plan(config, slaves, settings)
    dt = config.clock["step_s"]
    period = config.clock["publish_s"]
    age = config.clock["max_input_age_s"]
    max_steps = config.clock["max_catch_up_steps"]
    timeout = min(timeout, age)
    stop, start = threading.Event(), threading.Event()
    boxes = {key: Mailbox() for key, *_ in targets}
    threads = []
    failed = False

    def worker(key, slave, channel, module, options):
        box = boxes[key]
        io, active = None, False
        try:
            io = module.EpicsIO(prefix, slave.master, slave.position, channel,
                                timeout, pv_factory)
            if module is ds402:
                io.mode = options.mode
            io.connect()
            adapter = Adapter(config, key, module, options, io.initial_position())
            command = io.read()
            logging.info("%s: native records verified (%s, channel %s, %s); initial counter %s", key, slave.hardware, channel, getattr(options, "mode", "csv"), adapter.raw)
            with box.lock:
                box.adapter = adapter
                box.command = (time.monotonic(), command)
            box.ready.set()
            while not stop.is_set() and not start.wait(.01):
                pass
            if stop.is_set():
                return
            active = True
            while not stop.is_set():
                command = io.read()
                with box.lock:
                    box.command = (time.monotonic(), command)
                    pending, ack = box.feedback, box.ack
                if pending is not None and pending[0] > ack and not stop.is_set():
                    io.publish(pending[1])
                    with box.lock:
                        box.ack, box.ack_time = pending[0], time.monotonic()
                stop.wait(min(period/4, .01))
        except Exception as exc:
            with box.lock:
                box.error = str(exc)
            box.ready.set()
            stop.set()
        finally:
            if io is not None:
                try:
                    if active:
                        pv = io.pvs["status"]
                        if not pv.connected or pv.put(8, wait=True, timeout=timeout) != 1:
                            raise RuntimeError("fault status withdrawal failed")
                except Exception as exc:
                    with box.lock:
                        box.error = str(exc)
                finally:
                    io.close()

    try:
        for target in targets:
            thread = thread_factory(target=worker, args=target, name="mechanics-"+target[0])
            threads.append(thread)
            thread.start()
        deadline = time.monotonic()+max(2., 40*timeout)
        for box in boxes.values():
            if not box.ready.wait(max(0., deadline-time.monotonic())) or box.error:
                raise RuntimeError(box.error or "native capability check timed out")
        if check_only:
            logging.info("Mechanical native record check passed; no feedback written")
        if not check_only:
            logging.info("Mechanical plant active: %d axis/axes; waiting for IOC drive commands", len(targets))
            # Refresh commands after the complete read-only preflight.
            start.set()
            epoch = time.monotonic()
            step, published = 0, 0
            every = round(period/dt)
            pending_since = {key: None for key in boxes}
            last_ack = {key: 0 for key in boxes}
            while not stop.is_set():
                now = time.monotonic()
                if duration is not None and now-epoch >= duration:
                    break
                due = math.floor((now-epoch)/dt+1e-9)-step
                if due > max_steps:
                    raise RuntimeError("mechanical catch-up limit exceeded")
                commands = {}
                for key, box in boxes.items():
                    with box.lock:
                        stamp, command = box.command
                        ack, ack_time, error = box.ack, box.ack_time, box.error
                    if error or now-stamp > age:
                        raise RuntimeError(f"{key}: {error or 'stale command'}")
                    if ack > last_ack[key]:
                        last_ack[key] = ack
                        pending_since[key] = ack_time if ack < published else None
                    if pending_since[key] is not None and now-pending_since[key] > age:
                        raise RuntimeError(f"{key}: stale feedback publication")
                    commands[key] = command
                for _ in range(due):
                    snapshots = {key: box.adapter.step(*commands[key], dt)
                                 for key, box in boxes.items()}
                    step += 1
                    if step % every == 0:
                        published = step
                        for key, box in boxes.items():
                            with box.lock:
                                box.feedback = (step, snapshots[key])
                            if pending_since[key] is None:
                                pending_since[key] = now
                stop.wait(max(0., epoch+(step+1)*dt-time.monotonic()))
    except KeyboardInterrupt:
        pass
    except (RuntimeError, ValueError, ArithmeticError) as exc:
        logging.error("Mechanical simulation stopped: %s", exc)
        failed = True
    finally:
        stop.set()
        for thread in threads:
            thread.join()
        for key, box in boxes.items():
            if box.error:
                logging.error("%s: %s", key, box.error)
                failed = True
    return int(failed)
