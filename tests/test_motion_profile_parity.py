"""Compare real best-practice YAML files, not synthetic profile examples.

Offline configuration rendering only; no IOC, EtherCAT or motion.
The explicit examples are the independent reference. Use the same representative
startup macro values on both sides, and emulate addSlave's hardware registration.
"""
import os
from pathlib import Path
import re
import sys
import tempfile
from unittest.mock import patch

import unittest
import yaml

ROOT = Path(__file__).resolve().parents[1]
JINJA = ROOT / "scripts/jinja2"
sys.path.insert(0, str(JINJA))
from ecmcAxes import EcmcAxis
from ecmcEnc import EcmcEnc

MOTION = ROOT / "examples/PSI/best_practice/motion"
PROFILES = MOTION.with_name("motion_hw_profiles")
MACRO = re.compile(r"\$\((\w+)(?:=([^()]*))?\)|\$\{(\w+)(?:=([^{}]*))?\}")
SECTIONS = ("drive", "encoder", "input")


def configs(root):
    return {
        p.relative_to(root).as_posix()
        for p in root.rglob("*.yaml")
        if isinstance(doc := yaml.safe_load(p.read_text()), dict)
        and ("axis" in doc or "encoder" in doc)
    }


def has_selectors(path):
    doc = yaml.safe_load(path.read_text())
    return any(isinstance(doc.get(s), dict) and "slave" in doc[s] for s in SECTIONS)


def expand(value, env, preserve_selectors=False):
    """Expand ordinary IOC macros consistently; leave profile selectors for Jinja.

    Parse scalar macro values with YAML when used as complete scalar values.
    PDO channel suffixes use the original zero-padded spelling.
    """
    if isinstance(value, dict):
        return {k: expand(v, env, preserve_selectors) for k, v in value.items()}
    if isinstance(value, list):
        return [expand(v, env, preserve_selectors) for v in value]
    if not isinstance(value, str):
        return value

    def replace(m):
        name = m.group(1) or m.group(3)
        default = m.group(2) if m.group(1) else m.group(4)
        if name.startswith("HP_") and preserve_selectors:
            return m.group(0)
        if name not in env and default is None:
            raise ValueError(f"Missing fixture macro: {name}")
        return str(env.get(name, default))

    result = MACRO.sub(replace, value)
    if MACRO.fullmatch(value) and result != value:
        # Decimal channel numbers and IDs are not YAML octal.
        if re.fullmatch(r"[0-9]+", result):
            return int(result)
        return yaml.safe_load(result)
    return result


def fixture(rel, channel=1):
    """Representative topology for each actual example, independent of resolver."""
    drive, encoder = 14, 9
    drive_hw, encoder_hw = "EL7041-0052", "EL5042"
    if rel.startswith("servo/csv/"):
        drive = encoder = 0
        drive_hw = encoder_hw = "EP7211-0034_STD"
    elif rel.startswith(("pvt/", "stepper_openloop_asr/", "syncs/slit/")):
        encoder, encoder_hw = drive, drive_hw
    elif rel.startswith("stepper_incremental/el7047"):
        drive, encoder = 2, 3
        drive_hw, encoder_hw = "EL7047", "EL5112_ABC" if "el7047_el5112" in rel else "EL5102"
    elif rel.startswith("stepper_bissc/el7062"):
        drive_hw = "EL7062_CSP"
    elif rel.startswith("stepper_incremental/ex7062"):
        drive = encoder = 22 if "CSV" in rel else 3
        drive_hw = encoder_hw = "ED7062" if "CSV" in rel else "EL7062_CSP"
    elif rel.startswith("syncs/mirror/"):
        match = re.search(r"/ax([1-5])_", rel)
        if match:
            i = int(match.group(1)) - 1
            drive, encoder = 15 + i, (5, 5, 8, 8, 7)[i]
            channel = (1, 2, 1, 2, 1)[i]

    # The EL7062/EL5042 example's secondary open-loop encoder is on the drive.
    if rel.startswith("stepper_bissc/el7062") and "/enc_" in rel:
        encoder, encoder_hw = drive, drive_hw
    env = dict(ECMC_EC_MASTER_ID="0", MASTER_ID="0", IOC="MTEST",
               DRV_SID=str(drive), DRV_SLAVE=str(drive), DRV_ID=str(drive),
               ENC_SID=str(encoder), ENC_SLAVE=str(encoder),
               ENC_CH=f"{channel:02d}", ENC_CHANNEL=f"{channel:02d}",
               DRV_CH=f"{channel:02d}", BO_SID="5", BO_ID="5", BO_CH="01",
               AX_ID="1", AXIS_ID="1", AX_NAME="M1",
               MCS2_CHID="1", MCS2_SLAVE_NUM="15")
    for name in ("DRV_SID", "DRV_SLAVE", "DRV_ID", "ENC_SID", "ENC_SLAVE",
                 "DRV_CH", "ENC_CH", "ENC_CHANNEL"):
        env["HP_" + name] = str(int(env[name]))
    for sid, hw in ((drive, drive_hw), (encoder, encoder_hw)):
        component = {"EL7041-0052": "EL7041", "EL7062_CSP": "EL7062",
                     "ED7062": "EL7062", "EP7211-0034_STD": "EL7211_OCT"}.get(hw, hw)
        env[f"ECMC_HW_M0_S{sid}"] = component
        env[f"ECMC_HW_SCRIPT_M0_S{sid}"] = hw
    return env


def render(source, env):
    raw = yaml.safe_load(source.read_text())
    doc = expand(raw, env, preserve_selectors=True)
    # Identical temporary filenames; avoid irrelevant source-path differences.
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "config.yaml"
        path.write_text(yaml.safe_dump(doc, sort_keys=False))
        with patch.dict(os.environ, env, clear=True):
            if "axis" in doc:
                renderer = EcmcAxis(path, JINJA / "templates")
                renderer.create()
                renderer.make()
                result = renderer.axisTemplate.product
            else:
                renderer = EcmcEnc(path, JINJA / "templates")
                renderer.create()
                renderer.make()
                result = renderer.encTemplate.product
    # Compare ALL executable lines, preserving their order and multiplicity.
    # Ignore comments, blank lines and leading/trailing formatting only.
    return [line.strip() for line in result.splitlines()
            if line.strip() and not line.lstrip().startswith("#")]


def check_parallel_config_inventory():
    assert configs(MOTION) == configs(PROFILES)
    assert sum(has_selectors(PROFILES / rel) for rel in configs(MOTION)) >= 27


CASES = [(rel, ch) for rel in sorted(configs(MOTION))
         for ch in ((1, 2) if ("ex7062_" in rel or "el7062_el5042" in rel) else (1,))]


def check_motion_profile_command_parity(rel, channel):
    env = fixture(rel, channel)
    legacy = render(MOTION / rel, env)
    profile = render(PROFILES / rel, env)
    assert legacy, f"No commands rendered for {rel}"
    # These exact warnings are redundant when a profile explicitly supplies
    # the same fallback bits. Never filter links, configuration commands,
    # or any other warnings. Check that profiles did not introduce them.
    redundant = {
        'ecmcLogBufferWrite("WARNING","Drive enable bit not defined. Using Beckhoff default bit, 0, for enable in control word.")',
        'ecmcLogBufferWrite("WARNING","Drive status bit not defined. Using Beckhoff default bit, 1, for enabled in status word.")',
    }
    if has_selectors(PROFILES / rel):
        assert all(profile.count(w) <= legacy.count(w) for w in redundant)
        for w in redundant:
            if legacy.count(w) > profile.count(w):
                legacy.remove(w)
    import difflib
    assert profile == legacy, "\n" + "\n".join(difflib.unified_diff(legacy, profile, fromfile="legacy", tofile="profile"))


class UniqueKeyLoader(yaml.SafeLoader):
    """Reject duplicate mapping keys in example configurations."""


def unique_mapping(loader, node):
    loader.flatten_mapping(node)
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node)
        if key in result:
            raise ValueError(f"Duplicate YAML key {key!r} at line {key_node.start_mark.line + 1}")
        result[key] = loader.construct_object(value_node)
    return result


UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, unique_mapping)


def check_example_configuration_consistency(rel):
    for root in (MOTION, PROFILES):
        doc = yaml.load((root / rel).read_text(), Loader=UniqueKeyLoader)
        if "axis" not in doc:
            continue
        velocity = doc.get("monitoring", {}).get("velocity", {})
        trajectory = doc.get("trajectory", {}).get("axis", {})
        if velocity.get("enable") and isinstance(velocity.get("max"), (int, float)):
            for value in (trajectory.get("velocity"), doc.get("trajectory", {}).get("jog", {}).get("velocity")):
                if isinstance(value, (int, float)):
                    assert velocity["max"] >= abs(value), (root, rel, velocity, value)
        limits = doc.get("softlimits", {})
        if limits.get("enable") and limits.get("forwardEnable") and limits.get("backwardEnable"):
            if all(isinstance(limits.get(k), (int, float)) for k in ("forward", "backward")):
                assert limits["forward"] > limits["backward"], (root, rel, limits)


class MotionProfileParityTests(unittest.TestCase):
    def test_parallel_config_inventory(self):
        check_parallel_config_inventory()

    def test_motion_profile_command_parity(self):
        for rel, channel in CASES:
            with self.subTest(rel=rel, channel=channel):
                check_motion_profile_command_parity(rel, channel)

    def test_example_configuration_consistency(self):
        for rel in sorted(configs(MOTION)):
            with self.subTest(rel=rel):
                check_example_configuration_consistency(rel)
