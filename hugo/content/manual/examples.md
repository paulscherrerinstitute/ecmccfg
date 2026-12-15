+++
title = "Examples"
weight = 50
chapter = false
+++

<a id="how-to-use-this-page"></a>
<a id="start-from-these-first"></a>
<a id="motion-examples"></a>
<a id="synchronization-examples"></a>
<a id="plc-and-general-examples"></a>
<a id="simulation-and-hardware-acceptance-fixtures"></a>
<a id="legacy-ess-examples"></a>
<a id="notes"></a>

Start from the public best-practice examples rather than mutable laboratory
or test configurations. Copy an example and adapt it to your actual rack,
motor, feedback and mechanics.

| Area | Example collection |
| --- | --- |
| Motion with hardware profiles | [Profile-based examples](https://github.com/anderssandstrom/ecmccfg/tree/v11.2.4_RC1/examples/PSI/best_practice/motion_hw_profiles) |
| Explicit motion YAML | [Motion examples](https://github.com/paulscherrerinstitute/ecmccfg/tree/master/examples/PSI/best_practice/motion) |
| PLCs | [PLC examples](https://github.com/paulscherrerinstitute/ecmccfg/tree/master/examples/PSI/best_practice/plcs) |
| Data storage and general I/O | [General examples](https://github.com/paulscherrerinstitute/ecmccfg/tree/master/examples/PSI/best_practice/general) |

For a guided selection of stepper, servo, PVT, motor-record and synchronized
motion examples, see [Motion best practice]({{< relref "/manual/motion_cfg/best_practice/_index.md" >}}).
For selector syntax and inherited mappings, see [Hardware profiles]({{< relref "/manual/motion_cfg/hardware_profiles.md" >}}).

Simulation and real-hardware test fixtures are listed in
[Testing and validation]({{< relref "/manual/testing.md" >}}). Older ESS classic motion examples
are described in [Legacy motion]({{< relref "/manual/motion_cfg/legacy.md" >}}).
