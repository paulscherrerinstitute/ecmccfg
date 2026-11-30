"""Versioned independent deterministic sensor streams and native encoding."""
import hashlib
import math

RNG_VERSION = "sha256-counter-v1"


class Sensor:
    def __init__(self, root_seed, axis_id, signal_id="encoder"):
        # Length-independent unambiguous tuple encoding.
        import json
        self.key = hashlib.sha256(json.dumps([root_seed, axis_id, signal_id],
                                             ensure_ascii=True).encode("ascii")).digest()

    def sample(self, noise, step):
        dist = noise["distribution"]
        if dist == "none":
            return 0.
        digest = hashlib.sha256(self.key + step.to_bytes(16, "big")).digest()
        # Open interval with 52 random bits; avoids log(0) and rounding to 1.
        u = ((int.from_bytes(digest[:8], "big") >> 12)+.5)/2**52
        if dist == "uniform":
            return (2*u-1)*noise["peak"]
        w = ((int.from_bytes(digest[8:16], "big") >> 12)+.5)/2**52
        n = noise["sigma"]*math.sqrt(-2*math.log(u))*math.cos(2*math.pi*w)
        if "clip_abs" in noise:
            n = min(noise["clip_abs"], max(-noise["clip_abs"], n))
        return n


def encode(position, encoder, noise=0.):
    """Counts per output-coordinate unit, including explicit motor gearing scaling."""
    raw = round((position+encoder["bias"]+noise)*encoder["counts_per_output_unit"])
    modulus = 1 << encoder["counter_bits"]
    raw %= modulus
    if encoder["signed"] and raw >= modulus//2:
        raw -= modulus
    return raw


def unwrap(raw, previous, bits):
    modulus = 1 << bits
    delta = (raw-previous) % modulus
    if delta == modulus//2:
        raise ValueError("ambiguous half-range position command")
    return previous + (delta-modulus if delta > modulus//2 else delta)
