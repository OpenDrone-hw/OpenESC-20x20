# OpenESC-20x20

Open source 4-in-1 BLDC ESC with a 20 x 20 mm mounting pattern, part of the
incutec OpenDrone line. Four independent motor controllers, each with its own
MCU, gate driver and six MOSFETs, running AM32 and taking DShot over the
standard 8-pin connector.

<p>
<img src="images/front.png" width="400" alt="OpenESC-20x20 top" />
<img src="images/back.png" width="400" alt="OpenESC-20x20 bottom" />
</p>

[![Status](https://img.shields.io/endpoint?url=https://opendrone.be/api/status/OpenESC-20x20.json)](https://github.com/OpenDrone-hw/.github/blob/main/CONTRIBUTING.md#the-life-of-a-project)
[![Shop](https://img.shields.io/badge/shop-opendrone.be-ffb700)](https://opendrone.be/products/openesc?Model=20%C3%9720)
[![Discord](https://img.shields.io/badge/Discord-%23esc-5865F2?logo=discord&logoColor=white)](https://discord.com/channels/1494019459822653512/1494782966302507118)
[![Video](https://img.shields.io/badge/YouTube-How%20Drone%20ESCs%20Work-FF0000?logo=youtube&logoColor=white)](https://www.youtube.com/watch?v=TwAmmPxOpTM)
[![OSHWA](https://img.shields.io/badge/OSHWA-BE000028-0099b0)](https://certification.oshwa.org/be000028.html)

## Specifications

| | |
|---|---|
| Continuous | 40 A / channel |
| Firmware | AM32 |
| PWM frequency | 8-96 kHz |
| ESC protocol | DShot, bidirectional |
| Telemetry | Extended DShot |
| Input | 2-6S LiPo (6.0-25.2 V) |
| BEC | None |
| MCU | One per motor |
| MOSFETs | 6 per motor |
| Current sense | Built-in, 165 A |
| FC connector | JST-SH 8-pin |
| Mounting | 20 x 20 mm, 3.0 mm holes |
| Dimensions | 33.2 x 33.8 mm |
| Dimensions, rev3.3 | 31.2 x 33.0 mm |
| PCB | 6-layer, 1.6 mm, 2 oz copper |

**2S.** The gate drivers ([NSG2065Q](https://github.com/OpenDrone-hw/KiCad-Library/blob/a0173b7d0da858393d75821ce3bcb744eac48778/datasheet/NSG2065Q.pdf#page=5))
run from a 10 V buck ([LMR54406](https://github.com/OpenDrone-hw/KiCad-Library/blob/a0173b7d0da858393d75821ce3bcb744eac48778/datasheet/LMR54406.pdf)).
Below about 10.2 V input the buck is in dropout and the driver supply follows
the battery, about 5.9 to 8.2 V on 2S at the 98 % typical maximum duty cycle.
As the pack discharges it falls below the driver's recommended 8 V minimum,
while staying above the 4.9 V maximum rising undervoltage lockout threshold. The DOY180N03T is specified down to
4.5 V gate drive.

The FC cable goes pin 1 to pin 1 on an OpenFC. [FC connector pinout](AGENTS.md#connectors-and-io) and [design notes](AGENTS.md).

## Firmware and first power-up

| | |
|---|---|
| Firmware | [AM32](https://github.com/am32-firmware/AM32) |
| Ships with | 2.21 |
| Newest tested | 2.21 |
| Official release | [2.22](https://github.com/am32-firmware/AM32/releases/tag/v2.22) or newer |
| Name on am32.ca | `OPENESC_20_F421` |
| Bootloader | F421 PB4 V17 |
| Source of 2.21 | [OpenDrone AM32 fork](https://github.com/OpenDrone-hw/AM32/tree/feat/openesc-20-target) |
| Settings and updates | [am32.ca](https://am32.ca) |

You don't have to update to fly. To update, connect and read the ESC [like this](https://opendrone.be/guides/openesc),
click **Flash firmware**, pick the newest release and click **Start flash**.
am32.ca picks the file with the name the ESC reports. Leave "Ignore current mcu
layout" off.

The ESC ships flashed. Before the first flight:

1. Solder the included 470 uF 35 V low-ESR capacitor across the battery pads, with short leads. It is required.
2. Power up the first time through a smoke stopper or a current-limited supply. With no throttle signal the ESC beeps every few seconds and draws almost nothing. If it draws clearly more, unplug at once.
3. Props off: check each motor's direction in Betaflight or am32.ca before fitting props.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). What pairs with what, and what is
available: [opendrone.be](https://opendrone.be).

## License

Hardware licensed under [CERN-OHL-S-2.0](https://ohwr.org/cern_ohl_s_v2.txt),
see [LICENSE](LICENSE).
