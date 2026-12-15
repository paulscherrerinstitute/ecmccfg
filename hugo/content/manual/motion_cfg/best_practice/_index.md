+++
title = "Motion best practice"
weight = 30
chapter = false
+++

<a id="purpose"></a>
<a id="start-with-these"></a>
<a id="stepper-examples"></a>
<a id="stepper-and-biss-c"></a>
<a id="stepper-and-incremental"></a>
<a id="special-motion-examples"></a>
<a id="smaract"></a>
<a id="pvt"></a>
<a id="servo"></a>
<a id="motor-record-related-examples"></a>
<a id="auto-save-restore"></a>
<a id="open-loop-retries"></a>
<a id="no-motor-record"></a>
<a id="related-pages"></a>

Two parallel example trees are available:

- [Hardware profiles](https://github.com/anderssandstrom/ecmccfg/tree/v11.2.4_RC1/examples/PSI/best_practice/motion_hw_profiles): compact YAML with inherited mappings.
- [Explicit configurations](https://github.com/paulscherrerinstitute/ecmccfg/tree/master/examples/PSI/best_practice/motion): complete explicit mappings.

Choose the corresponding subdirectory in either tree.

| Application | Example subdirectory |
| --- | --- |
| Stepper with BiSS-C | `stepper_bissc/` |
| EL7047 + EL5102 | `stepper_incremental/el7047_el5102/` |
| EX7062 incremental | `stepper_incremental/ex7062_CSV/`, `ex7062_CSP/` |
| Servo CSV | `servo/csv/` |
| SmarAct MCS2 | `smaract/mcs2/` (explicit configuration) |
| PVT | `pvt/el7041_0052/` |
| Autosave | `stepper_openloop_asr/` |
| Motor-record retries | `stepper_openloop_mr_rtry_bissc/` |
| No motor record | `stepper_bissc_no_mr/` |
| Hardware substitution | `stepper_bissc_hw_subst/` |
| Slit and mirror | `syncs/slit/`, `syncs/mirror/` |

Detailed guides: [Stepper and BiSS-C]({{< relref "/manual/motion_cfg/best_practice/stepper_biss_c.md" >}}),
[Servo]({{< relref "/manual/motion_cfg/best_practice/servo.md" >}}) and
[Motor record examples]({{< relref "/manual/motion_cfg/best_practice/motor.md" >}}).

See [Hardware profiles]({{< relref "/manual/motion_cfg/hardware_profiles.md" >}}) for defaults and
overrides and [Motion configuration]({{< relref "/manual/motion_cfg/_index.md" >}}) for commissioning.
