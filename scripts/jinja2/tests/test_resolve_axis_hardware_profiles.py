"""Regression tests for Jinja-native family/variant hardware profiles."""
import json
import pathlib
import unittest

import jinja2

ROOT = pathlib.Path(__file__).resolve().parents[1]
TEMPLATES = ROOT  # Installed scripts are flattened into the module root.


def render(axis, env):
    loader = jinja2.FileSystemLoader([str(ROOT / "templates"), str(ROOT)])
    template = jinja2.Environment(loader=loader).get_template(
        "hwProfileResolve.jinja2")
    result = json.loads(template.render(axis_config=axis, hardware_env=env))
    if "__hardware_profile_error__" in result:
        raise ValueError(result["__hardware_profile_error__"])
    return result


class HardwareProfileTests(unittest.TestCase):
    def test_legacy_unchanged(self):
        axis = {"drive": {"setpoint": "ec0.s2.velocitySetpoint01"},
                "input": {"limit": {"forward": "plcOverride", "backward": "plcOverride"}}}
        self.assertEqual(render(axis, {}), axis)

    def test_el7041_csv_and_override(self):
        axis = {"axis": {"mode": "CSV"},
                "drive": {"slave": 7, "numerator": 10.0, "denominator": 99},
                "encoder": {"slave": 7, "numerator": 1.0}}
        got = render(axis, {"ECMC_HW_M0_S7": "EL7041", "ECMC_HW_SCRIPT_M0_S7": "EL7041"})
        self.assertEqual(got["drive"]["setpoint"], "ec0.s7.velocitySetpoint01")
        self.assertEqual(got["drive"]["denominator"], 99)
        self.assertEqual(got["encoder"]["denominator"], 12800)
        self.assertEqual(got["encoder"]["position"], "ec0.s7.positionActual01")

    def test_el70xx_openloop_default_denominator(self):
        for model in ("EL7031", "EL7037", "EL7041", "EL7047"):
            with self.subTest(model=model):
                env = {"ECMC_HW_M0_S7": model, "ECMC_HW_SCRIPT_M0_S7": model}
                got = render({"encoder": {"slave": 7, "numerator": 1.0}}, env)
                self.assertEqual(got["encoder"]["denominator"], 12800)
                override = render({"encoder": {"slave": 7, "numerator": 1.0,
                                               "denominator": 12345}}, env)
                self.assertEqual(override["encoder"]["denominator"], 12345)


    def test_index_homing_latch_profiles(self):
        for model, channel in (("EL5101", 1), ("EL5102", 1), ("EL5102", 2), ("EL7062", 1), ("EL7062", 2)):
            for home_type in (11, 12):
                with self.subTest(model=model, channel=channel, home_type=home_type):
                    enc = {"slave": 7, "channel": channel, "numerator": 1,
                           "denominator": 4096, "homing": {"type": home_type, "position": 0}}
                    if model == "EL7062":
                        enc["feedback"] = "incremental"
                    result = render({"encoder": enc},
                                    {"ECMC_HW_M0_S7": model, "ECMC_HW_SCRIPT_M0_S7": model})["encoder"]
                    suffix = f"{channel:02d}"
                    latch = result["latch"]
                    if model == "EL7062":
                        self.assertEqual(result["position"], f"ec0.s7.positionActual{suffix}_2")
                        self.assertEqual(result["control"], f"ec0.s7.touchProbeControl{suffix}")
                        self.assertEqual(result["status"], f"ec0.s7.touchProbeStatus{suffix}")
                        self.assertEqual(latch["position"], f"ec0.s7.touchProbePositionPos{suffix}_1")
                        self.assertEqual((latch["control"], latch["status"], latch["armCmd"], latch["armBits"]), (0, 1, 17, 5))
                    else:
                        self.assertEqual(result["control"], f"ec0.s7.encoderControl{suffix}")
                        self.assertEqual(result["status"], f"ec0.s7.encoderStatus{suffix}")
                        self.assertEqual(latch["position"], f"ec0.s7.encoderLatchPosition{suffix}")
                        self.assertEqual((latch["control"], latch["status"], latch["armCmd"], latch["armBits"]), (0, 0, 1, 1))

    def test_index_homing_override_and_validation(self):
        env = {"ECMC_HW_M0_S7": "EL5102"}
        enc = {"slave": 7, "numerator": 1, "denominator": 4096,
               "homing": {"type": 11}, "latch": {"armCmd": 3}}
        got = render({"encoder": enc}, env)["encoder"]
        self.assertEqual(got["latch"]["armCmd"], 3)
        self.assertEqual(got["latch"]["armBits"], 1)
        got = render({"encoder": {"slave": 7, "numerator": 1,
                                    "denominator": 4096}}, env)["encoder"]
        self.assertNotIn("latch", got)
        with self.assertRaisesRegex(ValueError, "oversampling"):
            render({"encoder": {"slave": 7, "homing": {"type": 11}}},
                   {"ECMC_HW_M0_S7": "EL5101", "ECMC_HW_SCRIPT_M0_S7": "EL5101-0011"})
        with self.assertRaisesRegex(ValueError, "requires encoder.feedback"):
            render({"encoder": {"slave": 7, "homing": {"type": 12}}},
                   {"ECMC_HW_M0_S7": "EL7062"})

    def test_el70xx_csv_only(self):
        for model in ("EL7031", "EL7037", "EL7041", "EL7047"):
            with self.subTest(model=model):
                env = {"ECMC_HW_M0_S7": model}
                got = render({"drive": {"slave": 7}}, env)
                self.assertEqual(got["drive"]["denominator"], 32768)
                self.assertEqual(got["drive"]["reset"], 1)
                self.assertEqual(got["drive"]["reduceTorque"], 2)
                self.assertIs(got["drive"]["reduceTorqueEnable"], True)
                for enabled in (True, False):
                    torque = render({"drive": {"slave": 7, "reduceTorqueEnable": enabled}}, env)["drive"]
                    self.assertEqual(torque["reduceTorque"], 2)
                    self.assertEqual(torque["reduceTorqueEnable"], enabled)
                self.assertEqual(got["drive"]["warning"], 2)
                self.assertEqual(got["drive"]["error"], [3, 7, 13] if model in ("EL7037", "EL7047") else [3, 13])
                self.assertEqual(got["drive"]["setpoint"], "ec0.s7.velocitySetpoint01")
                self.assertEqual(render({"drive": {"slave": 7, "denominator": 99}}, env)["drive"]["denominator"], 99)
                for script, mode in ((model, "CSP"), (model + "_CSP", "CSV"), (model + "_CSP", "CSP")):
                    with self.assertRaisesRegex(ValueError, "CSV only"):
                        render({"axis": {"mode": mode}, "drive": {"slave": 7}},
                               {"ECMC_HW_M0_S7": model, "ECMC_HW_SCRIPT_M0_S7": script})

    def test_el7062_feedback_and_swapped_inputs(self):
        axis = {"axis": {"mode": "CSV"},
                "drive": {"slave": "$(SLAVE=7)", "channel": "$(CH=2)"},
                "encoder": {"slave": 7, "channel": 2, "feedback": "incremental"},
                "input": {"limit": {"swap": "$(SWAP=true)"}}}
        got = render(axis, {"ECMC_HW_M0_S7": "EL7062",
                            "ECMC_HW_SCRIPT_M0_S7": "EL7062",
                            "CH": "2"})
        self.assertEqual(got["drive"]["setpoint"], "ec0.s7.velocitySetpoint02")
        self.assertEqual(got["encoder"]["position"], "ec0.s7.positionActual02_2")
        self.assertEqual(got["input"]["limit"]["forward"], "ec0.s7.binaryInputs02.0")
        self.assertEqual(got["input"]["limit"]["backward"], "ec0.s7.binaryInputs02.1")
        self.assertNotIn("swap", got["input"]["limit"])

    def test_encoder_terminals(self):
        for model, bits in [("EL5042", 32), ("EL5102", 32)]:
            with self.subTest(model=model):
                got = render({"encoder": {"slave": 5, "channel": 2, "numerator": 360.0}},
                             {"ECMC_HW_M0_S5": model})
                self.assertEqual(got["encoder"]["position"], "ec0.s5.positionActual02")
                self.assertEqual(got["encoder"]["bits"], bits)
                self.assertEqual(got["encoder"]["numerator"], 360.0)

    def test_el5042_diagnostics_and_width_override(self):
        for channel in (1, 2):
            env = {"ECMC_HW_M0_S5": "EL5042"}
            for width in (32, 33):
                enc = {"slave": 5, "channel": channel, "absBits": width}
                if width != 32:
                    enc["bits"] = width
                got = render({"encoder": enc}, env)["encoder"]
                self.assertEqual(got["bits"], width)
                self.assertEqual(got["absBits"], width)
                self.assertEqual(got["status"], f"ec0.s5.encoderStatus{channel:02d}")
                self.assertEqual((got["ready"], got["warning"], got["error"]), (2, 0, [1, 13]))

    def test_el5021_sincos_encoder(self):
        got = render({"encoder": {"slave": 11, "numerator": 360.0,
                                  "denominator": 65536}},
                     {"ECMC_HW_M0_S11": "EL5021",
                      "ECMC_HW_SCRIPT_M0_S11": "EL5021"})
        self.assertEqual(got["encoder"]["position"], "ec0.s11.positionActual01")
        self.assertEqual(got["encoder"]["bits"], 32)
        self.assertEqual(got["encoder"]["type"], 0)
        self.assertEqual(got["encoder"]["denominator"], 65536)
        self.assertEqual(got["encoder"]["numerator"], 360.0)
        with self.assertRaisesRegex(ValueError, "Unsupported channel"):
            render({"encoder": {"slave": 11, "channel": 2}},
                   {"ECMC_HW_M0_S11": "EL5021"})

    def test_servo_variants(self):
        for model in ("EL7201_RES", "EL7211_OCT", "EL7221_OCT"):
            with self.subTest(model=model):
                got = render({"axis": {"mode": "CSV"}, "drive": {"slave": 7}},
                             {"ECMC_HW_M0_S7": model,
                              "ECMC_HW_SCRIPT_M0_S7": "EL7211-9014_STD"})
                self.assertEqual(got["drive"]["setpoint"], "ec0.s7.velocitySetpoint01")

    def test_mode_specific_denominator_defaults(self):
        for component, csv, csp in (("EL7062", 2147483648, 1048576),
                                     ("EL7211_OCT", 2147483648, 1048576),
                                     ("EL7201_RES", 2147483648, 1048576)):
            for mode, denominator in (("CSV", csv), ("CSP", csp)):
                env = {"ECMC_HW_M0_S7": component,
                       "ECMC_HW_SCRIPT_M0_S7": component + "_" + mode}
                axis = {"axis": {"mode": mode}, "drive": {"slave": 7},
                        "encoder": {"slave": 7}}
                got = render(axis, env)
                self.assertEqual(got["drive"]["denominator"], denominator)
                self.assertEqual(got["encoder"]["denominator"], 1048576)
                axis["drive"]["denominator"] = 123
                axis["encoder"]["denominator"] = 456
                got = render(axis, env)
                self.assertEqual(got["drive"]["denominator"], 123)
                self.assertEqual(got["encoder"]["denominator"], 456)
        got = render({"drive": {"slave": 7}}, {"ECMC_HW_M0_S7": "EL7047"})
        self.assertEqual(got["drive"]["denominator"], 32768)
        got = render({"encoder": {"slave": 7}}, {"ECMC_HW_M0_S7": "EL7201_RES"})
        self.assertEqual(got["encoder"]["denominator"], 1048576)
        self.assertEqual(got["encoder"]["type"], 1)
        self.assertEqual(got["encoder"]["absBits"], 32)

    def test_el5112_abc_profiles(self):
        for model in ("EL5112_ABC", "EL5112_ABC_DC32", "EL5112_ABC_DC64"):
            with self.subTest(model=model):
                env = {"ECMC_HW_M0_S7": model, "ECMC_HW_SCRIPT_M0_S7": model}
                got = render({"encoder": {"slave": 7}}, env)["encoder"]
                self.assertEqual((got["type"], got["bits"], got["absBits"]), (0, 32, 0))
                self.assertEqual(got["position"], "ec0.s7.positionActual01")
                self.assertNotIn("denominator", got)
                self.assertNotIn("latch", got)
                for seq in (11, 12):
                    enc = {"slave": 7, "denominator": 4096, "homing": {"type": seq}}
                    got = render({"encoder": enc}, env)["encoder"]
                    self.assertEqual(got["control"], "ec0.s7.encoderControl01")
                    self.assertEqual(got["status"], "ec0.s7.encoderStatus01")
                    self.assertEqual(got["latch"], {"position": "ec0.s7.encoderLatchPosition01",
                                     "control": 0, "status": 0, "armCmd": 1, "armBits": 1})
                    self.assertEqual(got["denominator"], 4096)
                with self.assertRaisesRegex(ValueError, "Unsupported channel"):
                    render({"encoder": {"slave": 7, "channel": 2}}, env)
                with self.assertRaisesRegex(ValueError, "Encoder-only"):
                    render({"drive": {"slave": 7}}, env)
        with self.assertRaisesRegex(ValueError, "Unsupported hardware"):
            render({"encoder": {"slave": 7}}, {"ECMC_HW_M0_S7": "EL5112_AB"})

    def test_opt_requires_explicit_mapping(self):
        with self.assertRaisesRegex(ValueError, "mismatch"):
            render({"axis": {"mode": "CSV"}, "drive": {"slave": 7}},
                   {"ECMC_HW_M0_S7": "EL7211_OCT",
                    "ECMC_HW_SCRIPT_M0_S7": "EL7211-9014_OPT"})


if __name__ == "__main__":
    unittest.main()
