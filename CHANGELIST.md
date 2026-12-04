# Changes for the next revision

Known changes to make in the next hardware revision. The current boards (rev3.3) ship as they are.

| Change | Why |
| --- | --- |
| More room on the solder pads | Easier soldering |
| Move the hole for the capacitor leads | |
| Gate driver NSG2065Q (C41414478) -> SD6288Q (C44606223): pin for pin, same QFN-24 4.0 x 4.0 footprint, no schematic change | Lower part cost. Verify on the first article: turn-on dv/dt and gate resistor values (source current 1.0 A vs 1.2 A, sink 1.5 A on both), and scope VS undershoot during dead time (rec-op VS minimum -5 V vs -9 V) |
