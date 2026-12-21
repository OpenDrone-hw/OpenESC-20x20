# OpenESC-20x20

Open-Source 4-in-1 sensorless BLDC motor Electronic Speed Controller (ESC), 20 x
20 mm mounting pattern (FPV Drone standard). Part of OpenDrone by Incutec
product lineup.

## Architecture

Four independent channels share one power input and one connector. Per channel:
an **AT32F421G8U7** (Cortex-M4, QFN-28) drives an **NSG2065Q** three-phase
half-bridge gate driver, which drives six **DOY180N03T** MOSFETs, two per phase.
One channel is drawn once in `ESC.kicad_sch` and instantiated four times.

Current sensing is **board level, not per motor**: an INA186A3IDCKR at 100 V/V
across a single 0.2 mOhm 2512 shunt in the +BATT feed. That gives 20 mV/A and
an ideal 3.3 V ADC scale of 165 A on `/CURR`. The 30x30 sibling
uses two shunts in parallel and reads twice the current at half the sensitivity.

## Power

```
Battery + (2S-6S) ─► 0.2mOhm shunt ─► +BATT
+BATT ─┬─► MOSFET drains, motor phases
       └─► LMR54406DBVR buck ─► +10V ─┬─► 4x gate driver
                                      └─► TLV76733DRVR ─► +3V3 ─► 4x MCU, INA186
```

U13 steps down to a nominal 10 V. The recommended NSG2065Q supply range
is 8-20 V at pin 4 (VCC). See the [2S limit](README.md#specifications).

## Key parts

| Function | Ref | Part | LCSC | Note |
|---|---|---|---|---|
| Motor MCU, x4 | U2, U6, U8, U10 | AT32F421G8U7, QFN-28 | C2765098 | One per channel. |
| Gate driver, x4 | U3, U7, U9, U11 | NSG2065Q, QFN-24 | C41414478 | Standard footprint, many alternatives exist. Exposed pad 25 tied to GND, 15 Ω gate resistors |
| Power MOSFET, x24 | Q1-Q24 | DOY180N03T, PowerDI3333-8 | C49441966 | 30 V, 6 per channel. Standard 3x3 DFN footprint, many alternatives exist. |
| Current sense amp | U12 | INA186A3IDCKR, SC-70-6 | C2058245 | 100 V/V, board level high side |
| Current shunt | Rsense2 | 0.2 mOhm 2512 | C695806 | Single, in the +BATT feed |
| Buck | U13 | LMR54406DBVR, SOT-23-6 | C5219316 | 36 V in, 0.6 A; FB 115k/10k against 0.8 V, 10.0 V out |
| Buck inductor | U5 | FTC160808S4R7MBCA | C46594347 | 4.7 uH |
| LDO | U1 | TLV76733DRVR, WSON-6 | C2848334 | +10 V to +3V3 |
| Connector | J1 | SM08B-SRSS-TB, JST SH 8-pin | C160407 | Also broken out as solder pads. |
| Bulk electrolytic. | / | 470 uF 35V | / | To be installed on the battery connector by the user. |
| Bulk ceramic | See PCB | 4.7 uF 1206, X7R 50 V | C380366 | 22 fitted |

## Connectors and I/O

Betaflight Standard:

| Pin | Net | Function |
|---|---|---|
| 1 | +BATT | Battery positive after the shunt |
| 2 | GND | Ground |
| 3 | /CURR | Analog board current, 20 mV/A via R73 |
| 4 | NC | Unused |
| 5 | /M1 | DShot, channel 1 |
| 6 | /M2 | DShot, channel 2 |
| 7 | /M3 | DShot, channel 3 |
| 8 | /M4 | DShot, channel 4 |

Pin 4 is the dedicated telemetry pin in the Betaflight 8-pin standard and is
intentionally left unconnected: telemetry rides the motor signal lines over
bidirectional extended DShot instead. J1 pin 4 and the solder pad marked `T`
(U4 pad 6) are separate, unconnected pads. Each motor signal goes through
220 Ω to PB4 (pin 25) on its own MCU.

## Layout rules

The 22 bulk capacitors CL32-CL55 (CL52 and CL53 unused) sit on +BATT and GND
in the root schematic, one symbol per footprint, so Update PCB from Schematic
keeps them.

## Firmware

AM32 2.21 from the [OpenDrone AM32 fork](https://github.com/OpenDrone-hw/AM32/tree/feat/openesc-20-target),
target `OPENESC_20_F421`, on bootloader F421 PB4 V17 with the AM32 EEPROM v4
defaults. OpenESC-30x30 ships the same image. The shipped build and the update
advice: [opendrone.be/guides/flash](https://opendrone.be/guides/flash)
(machine-readable: [/api/firmware.json](https://opendrone.be/api/firmware.json)).
Upstream AM32 has the `OPENESC_20_F421` target from 2.22 on; never flash a
generic AT32 target.

`hardware/flash_openesc20.sh` flashes the bootloader, firmware and EEPROM
defaults on the pogo-pin jig with an ST-LINK. Set `AM32_UNLOCKER_DIR` and
`AM32_IMAGE_DIR` (the three `.bin` files named in its header, checked against
their SHA-256 before flashing). Configuration is in-browser at
[am32.ca](https://am32.ca). Works with Betaflight and any other DShot-capable
flight controller.

## Repo

| | |
|---|---|
| Maintainer | @Just4Stan (Discord: juststan_) |
| KiCad project | `hardware/4in1-mini.kicad_pro` |
| Root schematic | `hardware/4in1-mini.kicad_sch` (power, current sense, connector) plus `hardware/ESC.kicad_sch`, one channel instantiated 4x |
| Board | `hardware/4in1-mini.kicad_pcb`, 6 layers, 1.6 mm, 2 oz outer copper, 1 oz inner copper. |
| Fixtures | [OpenDrone-Fixtures](https://github.com/OpenDrone-hw/OpenDrone-Fixtures): `OpenESC-20x20-QC/` press-contact QC fixture, `OpenESC-20x20-Flashing/` ST-LINK pogo-pin jig used by the flash script |
| Local library | `hardware/components.kicad_sym`, `hardware/4in1ESC.pretty/`, `hardware/4in1ESC.3dshapes/`. Frozen pre-consolidation libraries: use them, do not add new parts to them. They also hold `C_0402_WIDE` (the board's 0402 footprint for the 50 V 100 nF caps) and byte-identical copies of the KiCad 3D models the board uses that `KiCad-Library` does not carry. Every 3D model resolves through `${KIPRJMOD}` or `OPENDRONE_LIB`, none through KiCad's machine-global model folders. The footprint library links of the standard passives and test points still name KiCad's own libraries (`Resistor_SMD`, `Capacitor_SMD`, `Package_SON`, `TestPoint`), which the project `fp-lib-table` does not list; the board keeps its own copies of those footprints |
| Design rules | `hardware/4in1-mini.kicad_dru` |
| Board setup | 6 layers, 0.09 mm clearance and track, 0.16mm on outer layers (2 oz), via 0.35 on 0.20 drill |

The project is named `4in1-mini`, not after the repo. Renaming it would break
the fab archive names, the release assets and the website board art.

## Environment

```sh
# schematic and board checks
kicad-cli sch erc hardware/4in1-mini.kicad_sch
kicad-cli pcb drc --schematic-parity --refill-zones hardware/4in1-mini.kicad_pcb

# netlist, for scripted analysis
kicad-cli sch export netlist --format kicadsexpr -o /tmp/4in1-mini.net hardware/4in1-mini.kicad_sch
```

## Rules

The [OpenDrone board rules](https://github.com/OpenDrone-hw/.github/blob/main/CONTRIBUTING.md#board-rules) apply. Only what differs for this board is listed here.

## Revisions

| Rev | Date | Change |
|---|---|---|
| Rev3.4 | 2026-12-20 | Export `OpenESC-20x20-rev3.4`. New outline, 33.2 x 33.8 mm, with larger edge solder pads (motor and battery solder pads at least 1.0 mm from the nearest component body; the signal pad row is not, about 0.2 mm from Q8 and Q20); two 1.0 mm plated capacitor-lead holes 0.5 mm from the edge; 1.6 mm stackup, 2 oz outer, 1 oz inner copper; footprint silkscreen removed; bulk capacitors in the schematic and the BOM. Gate driver stays NSG2065Q. |
| [Rev3.3.1](https://github.com/OpenDrone-hw/OpenESC-20x20/releases/tag/rev3.3.1) | 2026-10-02 | CCTC TCC1206X7R475K500HT bulk capacitors. Schematic PDF and STEP downloads on the release. |
| Rev3.3 | 2026-08-25 | Export OpenESC-20x20-rev3.3. Silkscreen brand: incutec. |
| Rev3.2 | 2026-08-22 | Export OpenESC-20x20-rev3.2. Matched input network at the current-sense amplifier (R91/R92 1k, C52/C54 100n 50V, C51 1u) against the high-side common-mode feedthrough. |
| Rev3.1 | 2026-08-14 | Export `20x20_ESC_Rev3.1`. Bulk bank: 22 x 10 uF 1206 on +BATT/GND, 21 of them PCB-only (19 CL refs absent from the schematic, CL50/CL51 doubled). Board setup moved to the line standard. |
| Rev3 | 2026-08-11 | Input clamp diodes D1-D3 removed, TVS diodes offer no protection when rail voltage is this close to the MOSFET Vds. |
| Rev2-20x20 | 2026-06-05 | Tag `rev2`. |
| V2 | 2026-05-04 | Export `V2`. |
| V1 | 2026-03-18 | Export `V1`. A variant export preceded it on 2026-03-14. |
| v0.3 | 2025-11-13 | Export `v0.3`. |
| v0.2 | 2025-11-13 | Export `v0.2`. |
| v0.1 | 2025-11-10 | First production export. |

## By task

- Render the board for the README: `$KPY <hardware-tooling>/hardware/kicad/render_board.py hardware/4in1-mini.kicad_pcb --outdir images`, KiCad closed.
- After a board change, list what is now stale (README renders, release, web board art and 3D, production pack): `python3 <hardware-tooling>/hardware/derived_check.py .`; outputs and their sources are in `derived.json`, `--rebuild <output>` regenerates one.
- Estimate MOSFET losses and temperature (AM32 6-step, complementary PWM): `python3 hardware/tools/esc_thermal.py -p 20x20 -i 30 -v 16.8 -d 80 --comp-pwm` (`--help` for sweeps and the 30x30 profile). The 20x20 profile uses the DOY180N03T datasheet values, the 15R gate resistors and the 2 oz / 1 oz, 950 mm2 rev3.4 board outline. Cooling: both board faces in forced convection at `--airspeed` (default 20 m/s; flat-plate correlation over the 33.8 mm outline side) times a prop-wash turbulence factor of 1.7, an assumption; still air is a fixed 15 W/m2K case. Battery leads (default 2 x 18 AWG, 60 mm) and motor wires (12 x 26 AWG, 40 mm) are copper pin fins with their own I2R heating, in parallel with the board (`--no-wires` to drop them). Fit the factor from one steady measurement with `--calibrate <MOSFET case C>` at the measured current, duty and airspeed, then pass `--h-factor`. Until then it is an estimate: at 30 A per phase, 4S, 80 % it gives 24.7 W on the board and about 91 C on the board at 20 m/s (about 126 C at 8 m/s), never reaching 150 C.
