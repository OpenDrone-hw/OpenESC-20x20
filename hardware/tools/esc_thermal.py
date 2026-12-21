#!/usr/bin/env python3
"""
4in1 ESC Power Loss & Thermal Calculator

Models AM32 trapezoidal 6-step commutation with steady-state and transient thermal.

Thermal model (an estimate until calibrated with --calibrate):
  Board: forced convection on both sides, flat-plate correlation at --airspeed
         (default 20 m/s), times a prop-wash turbulence factor (--h-factor,
         assumed 1.7). Still air is a fixed h = 15 W/m2K case.
  Wires: battery leads and motor wires as copper pin fins with an adiabatic tip
         and their own I2R heating, in parallel with the board.
  Defaults are assumptions, listed in the THERMAL ASSUMPTIONS block below.

MOSFET profiles:
  20x20: DOY180N03T (Doingter V1.0, hardware/KiCad-Library/datasheet/DOY180N03T.pdf),
         Q1-Q24, Rg=15R (R1, R2, ...), 6L 2 oz outer / 1 oz inner, 950 mm2 outline (rev3.4).
  30x30: SP40N01GHNK (Siliup Ver-1.1), Rg=8Ω, 6L 2 oz outer / 1 oz inner, 1753 mm2 outline
         (OpenESC-30x30 rev3.4).
  Gate driver for both: NSG2065Q (NSIC V1.0).
"""

import argparse
import math

# ═══════════════════════════════════════════════════════════════
#  MOSFET profiles: all values from datasheets
# ═══════════════════════════════════════════════════════════════

PROFILES = {
    "20x20": {
        "name":         "20x20  DOY180N03T (3x3mm PowerDI3333-8)",
        # -- DOY180N03T datasheet, Doingter V1.0 (KiCad-Library/datasheet/DOY180N03T.pdf) --
        "rds_on":       1.0e-3,     # Ohm typ @ Vgs=10V, ID=20A, 25C (p2 table)
        "rds_on_max":   1.2e-3,     # Ohm max (p2 table)
        "rds_tempco":   1.38,       # normalized @ 100C (p3 Fig 5, read from curve)
        "rds_tempco_150": 1.72,     # normalized @ 150C (p3 Fig 5)
        "qg_at_10v":    39.8e-9,    # C  Qg typ @ Vgs=10V, VDS=20V, ID=30A (p2 table)
        "qgd":          5.9e-9,     # C  gate-drain (Miller) charge (p2 table)
        "vgs":          10.0,       # V  NSG2065Q VCC = +10V
        "rg":           15.0,       # Ohm external gate resistor (15R, schematic)
        "v_plateau":    2.9,        # V  Miller plateau (p4 Fig 7)
        # Switching: Qgd / I_gate through Rg
        #   I_on  = (10-2.9)/15 = 0.47A -> tr = 5.9nC/0.47A = 12.5ns
        #   I_off = 2.9/15      = 0.19A -> tf = 5.9nC/0.19A = 30.5ns
        "tr":           12.5e-9,
        "tf":           30.5e-9,
        "vf_body_cold": 1.2,        # V  VSD max @ ISD=30A, 25C (p2 table)
        "vf_body_hot":  1.2,        # V  no diode curve in the datasheet: the 25C max is used
        "trr":          85e-9,      # s  (p2 table)
        "qrr":          34e-9,      # C  (p2 table)
        "rth_jc":       1.43,       # C/W: the p1 table says 0.33, but p4 Fig 9 derates 87.5 W at
                                    # Tc=25C to 0 at 150C, which is 1.43 C/W; the worse value is used
        "pd_max":       87.5,       # W  (p4 Fig 9; the p1 table says 379 W)
        "tj_max":       150.0,      # C  (p1)
        # Board (hardware/4in1-mini.kicad_pcb)
        "board_mm":     20,         # mm mounting pattern
        "board_area":   950.0,      # mm2 rev3.4 board outline polygon (33.2 x 33.8 mm)
        "board_len":    33.8,       # mm  flow length: rev3.4 outline side
        # Wires (typical for 20x20 stacks on 3-4 inch quads; assumptions, override on the CLI)
        "bat_awg":      18,         # battery leads (+ and -), XT30 class
        "bat_len":      60.0,       # mm  board to connector
        "motor_awg":    26,         # motor wires, 1404-2004 class motors
        "motor_len":    40.0,       # mm  board to motor bell, per wire
        "r_copper":     1.6e-3,     # Ohm per phase: the earlier 3.2 mOhm estimate for 1 oz / 0.5 oz,
                                    # halved for 2 oz / 1 oz; an estimate, not measured
        "r_shunt":      0.2e-3,     # Ohm Rsense2
        "layers":       6,
        "oz_outer":     2,          # oz copper
        "oz_inner":     1,
    },
    "30x30": {
        "name":         "30×30  SP40N01GHNK (5×6mm)",
        # ── SP40N01GHNK datasheet (Ver-1.1) ──
        "rds_on":       1.2e-3,     # Ω typ @ Vgs=10V, ID=20A, 25°C
        "rds_on_max":   1.5e-3,     # Ω max
        "rds_tempco":   1.45,       # normalized @ 100°C (p3 curve)
        "rds_tempco_150": 1.70,     # normalized @ 150°C
        "qg_at_10v":    65e-9,      # C  (from gate charge curve p3 @ Vgs=10V)
        "qgd":          15.5e-9,    # C  gate-drain (Miller) charge
        "vgs":          10.0,       # V
        "rg":           8.0,        # Ω  external gate resistor
        "v_plateau":    3.5,        # V  Miller plateau (transfer curve p3, higher Vth)
        # Switching: Qgd / I_gate through Rg
        #   I_on  = (10-3.5)/8 = 0.81A → tr = 15.5nC/0.81A = 19.1ns
        #   I_off = 3.5/8      = 0.44A → tf = 15.5nC/0.44A = 35.2ns
        "tr":           19.1e-9,
        "tf":           35.2e-9,
        "vf_body_cold": 0.75,       # V  @ ~30A, 25°C (p3 source-drain diode curve)
        "vf_body_hot":  0.60,       # V  @ ~30A, 100°C
        "trr":          29e-9,      # s  (p2)
        "qrr":          113e-9,     # C  (p2)
        "rth_jc":       0.96,       # °C/W (p2), better, larger package
        "pd_max":       130.0,      # W
        "tj_max":       150.0,      # °C
        # Board
        "board_mm":     30,         # mm mounting pattern
        "board_area":   1753.0,     # mm2 rev3.4 board outline polygon (44.4 x 44.9 mm)
        "board_len":    44.9,       # mm  flow length: rev3.4 outline side
        # Wires (typical for 30x30 stacks on 5 inch quads; assumptions, override on the CLI)
        "bat_awg":      14,         # battery leads (+ and -), XT60 class
        "bat_len":      100.0,      # mm  board to connector
        "motor_awg":    20,         # motor wires, 2207 class motors
        "motor_len":    60.0,       # mm  board to motor bell, per wire
        "r_copper":     2.0e-3,     # Ω per phase (wider traces, more area)
        "r_shunt":      0.2e-3,     # Ω
        "layers":       6,
        "oz_outer":     2,          # oz copper (rev3.4 stackup)
        "oz_inner":     1,
    },
}

# ─── NSG2065Q gate driver (shared) ───
GATE_DRIVER = {
    "dead_time_typ":  200e-9,   # s  hardware dead time (100-300ns, p6)
    "dead_time_min":  100e-9,
    "dead_time_max":  300e-9,
    "io_source":      1.2,      # A
    "io_sink":        1.5,      # A
}

# ═══════════════════════════════════════════════════════════════
#  THERMAL ASSUMPTIONS (all estimates until calibrated)
# ═══════════════════════════════════════════════════════════════
# Air at a 50 C film temperature, 1 atm (standard property tables).
AIR_K = 0.0280        # W/(m K)
AIR_NU = 1.80e-5      # m2/s kinematic viscosity
AIR_PR = 0.71
RE_CRIT = 5e5         # flat-plate laminar to turbulent transition
H_STILL = 15.0        # W/(m2 K) still air (natural convection plus radiation), bench case
# Prop wash is far more turbulent than the smooth free stream the flat-plate
# correlation assumes. Free-stream turbulence raises laminar flat-plate heat
# transfer by roughly 1.5x to 2x at high turbulence intensity (for example
# Maciejewski and Moffat, J. Heat Transfer 114, 1992). 1.7 is an assumption,
# not a measured value: replace it with the --calibrate result.
H_FACTOR_DEFAULT = 1.7
CU_K = 385.0          # W/(m K) copper
CU_RHO = 2.0e-8       # Ohm m copper near 60 C
INSULATION_MM = 0.4   # silicone wall thickness, sets the wire's convecting diameter
# Wire fins: insulation conduction resistance is neglected (optimistic), the
# far end is adiabatic (the battery and motor are not treated as heat sinks),
# battery leads carry the average battery current, motor wires carry the phase
# current for 2/3 of the 6-step cycle (RMS = I x sqrt(2/3)).


def awg_diameter_m(awg: float) -> float:
    return 0.127e-3 * 92.0 ** ((36.0 - awg) / 39.0)


def h_flat_plate(v: float, length_m: float) -> float:
    """Average h (W/m2K) over a flat plate of length L in parallel flow at v m/s."""
    re = v * length_m / AIR_NU
    if re <= RE_CRIT:
        nu = 0.664 * re ** 0.5 * AIR_PR ** (1 / 3)
    else:
        nu = (0.037 * re ** 0.8 - 871.0) * AIR_PR ** (1 / 3)
    return nu * AIR_K / length_m


def h_cylinder(v: float, d_m: float) -> float:
    """Average h (W/m2K) on a cylinder in cross flow (Churchill and Bernstein)."""
    re = v * d_m / AIR_NU
    nu = 0.3 + (0.62 * re ** 0.5 * AIR_PR ** (1 / 3)
                / (1 + (0.4 / AIR_PR) ** (2 / 3)) ** 0.25
                * (1 + (re / 282000.0) ** 0.625) ** 0.8)
    return nu * AIR_K / d_m


def wire_fin(h: float, awg: float, length_mm: float, i_rms: float):
    """Pin fin with adiabatic tip and uniform I2R heating.
    Returns (G W/K seen by the board, theta_gen K): the wire draws
    G x (T_board - T_amb - theta_gen) from the board."""
    d = awg_diameter_m(awg)
    od = d + 2 * INSULATION_MM * 1e-3
    a = math.pi * d * d / 4
    per = math.pi * od
    m = math.sqrt(h * per / (CU_K * a))
    g = math.sqrt(h * per * CU_K * a) * math.tanh(m * length_mm * 1e-3)
    q_gen = i_rms ** 2 * CU_RHO / a          # W per m of wire
    return g, q_gen / (h * per)


def thermal_network(p: dict, tc: dict, still: bool, i: float, duty: float,
                    n_active: int, area_mm2: float = None) -> dict:
    """Board conductance plus wire fins. tc: airspeed, h_factor, wires, wire sizes."""
    area = area_mm2 if area_mm2 else p["board_area"]
    def h_wire(awg):
        if still:
            return H_STILL
        od = awg_diameter_m(awg) + 2 * INSULATION_MM * 1e-3
        return h_cylinder(tc["airspeed"], od) * tc["h_factor"]

    if still:
        h_b = H_STILL
    else:
        h_b = h_flat_plate(tc["airspeed"], p["board_len"] * 1e-3) * tc["h_factor"]
    g_board = h_b * area * 2.0 * 1e-6
    g_wires = 0.0
    offset = 0.0  # sum of G_i x theta_gen_i, W
    if tc["wires"]:
        i_bat = n_active * i * duty
        for count, awg, length, irms in (
                (2, tc["bat_awg"], tc["bat_len"], i_bat),
                (3 * n_active, tc["motor_awg"], tc["motor_len"], i * math.sqrt(2 / 3))):
            g, th = wire_fin(h_wire(awg), awg, length, irms)
            g_wires += count * g
            offset += count * g * th
    return {"h_board": h_b, "g_board": g_board,
            "g_wires": g_wires, "offset": offset,
            "theta": 1.0 / (g_board + g_wires)}


def board_rise(p_board: float, net: dict) -> float:
    """Steady-state board temperature rise above ambient (K)."""
    return (p_board + net["offset"]) * net["theta"]


def estimate_banner(tc: dict):
    if tc["calibrated"]:
        print(f"  h factor {tc['h_factor']:.2f} from --h-factor: a calibrated result only if it"
              f" came from --calibrate.")
    else:
        print(f"  ESTIMATE: not calibrated. h factor {tc['h_factor']:.2f} is an assumption;"
              f" fit it with --calibrate.")


# ─── PCB stackup options for thermal comparison ───
# Copper thickness: 1oz=35µm, 2oz=70µm, 0.5oz=17.5µm
# Thermal conductivity: Cu=385 W/(m·K), FR4=0.3 W/(m·K)
PCB_OPTIONS = {
    "6L_1oz": {
        "label":    "6L 1oz/0.5oz",
        "oz_outer": 1.0, "oz_inner": 0.5, "layers": 6,
        "notes":    "",
    },
    "6L_2oz_1oz": {
        "label":    "6L 2oz/1oz (OpenESC-20x20 build)",
        "oz_outer": 2.0, "oz_inner": 1.0, "layers": 6,
        "notes":    "",
    },
    "6L_2oz": {
        "label":    "6L 2oz/2oz",
        "oz_outer": 2.0, "oz_inner": 2.0, "layers": 6,
        "notes":    "",
    },
    "4L_2oz": {
        "label":    "4L 2oz/2oz",
        "oz_outer": 2.0, "oz_inner": 2.0, "layers": 4,
        "notes":    "",
    },
    "6L_3oz": {
        "label":    "6L 3oz/1oz",
        "oz_outer": 3.0, "oz_inner": 1.0, "layers": 6,
        "notes":    "common on commercial 35 A ESCs",
    },
    "6L_4oz": {
        "label":    "6L 4oz/2oz (heavy Cu)",
        "oz_outer": 4.0, "oz_inner": 2.0, "layers": 6,
        "notes":    "",
    },
}


def board_thermal_mass(area_mm2: float, layers: int, oz_outer: float, oz_inner: float,
                       board_thickness_mm: float = 1.6) -> float:
    """Board thermal capacitance in J/K.

    Accounts for FR-4 substrate and copper layers.
    FR-4: ρ=1.85 g/cm³, cp=1.1 J/(g·K)
    Cu:   ρ=8.96 g/cm³, cp=0.385 J/(g·K)
    """
    area_cm2 = area_mm2 * 1e-2  # mm² → cm²

    # FR-4 volume (approximate: total thickness minus copper)
    cu_outer_mm = oz_outer * 0.035  # mm per oz
    cu_inner_mm = oz_inner * 0.035 if oz_inner else 0.0175
    n_inner = max(layers - 2, 0)
    total_cu_mm = 2 * cu_outer_mm + n_inner * cu_inner_mm
    fr4_mm = board_thickness_mm - total_cu_mm
    fr4_vol_cm3 = area_cm2 * fr4_mm * 0.1  # cm²×mm→cm³ needs ×0.1
    fr4_mass = fr4_vol_cm3 * 1.85
    fr4_cth = fr4_mass * 1.1

    # Copper volume
    cu_vol_cm3 = area_cm2 * total_cu_mm * 0.1
    cu_mass = cu_vol_cm3 * 8.96
    cu_cth = cu_mass * 0.385

    return fr4_cth + cu_cth


def copper_resistance_scaled(r_base: float, oz_base: float, oz_new: float) -> float:
    """Scale copper trace resistance for different copper weight.
    R ∝ 1/thickness, so doubling oz halves resistance.
    """
    return r_base * oz_base / oz_new


def calc_phase_losses(i: float, v_bus: float, duty: float, f_pwm: float,
                      comp_pwm: bool, dead_time: float, p: dict,
                      r_copper_override: float = None) -> dict:
    """Calculate losses for one active phase pair."""
    rds = p["rds_on"] * p["rds_tempco"]  # hot Rds(on)
    vf = p["vf_body_hot"]
    r_cu = r_copper_override if r_copper_override else p["r_copper"]

    # Conduction
    p_cond_hs = i**2 * rds * duty
    if comp_pwm:
        p_cond_ls = i**2 * rds * (1.0 - duty)
        p_body = 0.0
    else:
        p_cond_ls = 0.0
        p_body = vf * i * (1.0 - duty)
    p_cond_low = i**2 * rds  # LOW-phase FET, 100% on

    # Switching (Miller plateau crossing)
    p_switch = 0.5 * v_bus * i * (p["tr"] + p["tf"]) * f_pwm

    # Dead time (both edges per PWM cycle)
    p_dead = vf * i * dead_time * 2.0 * f_pwm

    # Reverse recovery (Qrr-based model)
    p_rr = p["qrr"] * v_bus * f_pwm

    # Gate drive (HS at f_pwm, LS at commutation freq ~200Hz)
    p_gate = p["qg_at_10v"] * p["vgs"] * f_pwm + p["qg_at_10v"] * p["vgs"] * 200

    # Copper (both phase traces in the current path)
    p_copper = i**2 * r_cu * 2.0

    # Shunt
    p_shunt = i**2 * p["r_shunt"]

    p_fet = p_cond_hs + p_cond_ls + p_body + p_cond_low + p_switch + p_dead + p_rr + p_gate
    p_passive = p_copper + p_shunt
    p_total = p_fet + p_passive

    return {
        "p_cond_hs": p_cond_hs, "p_cond_ls": p_cond_ls, "p_body": p_body,
        "p_cond_low": p_cond_low, "p_switch": p_switch, "p_dead": p_dead,
        "p_rr": p_rr, "p_gate": p_gate, "p_copper": p_copper, "p_shunt": p_shunt,
        "p_fet": p_fet, "p_passive": p_passive, "p_total": p_total,
    }


def transient_time_to_tj(p_board: float, net: dict, c_th: float,
                         tj_max: float, t_ambient: float) -> float:
    """Time (seconds) from ambient to Tj_max under constant power.

    Simple first-order RC model: ΔT(t) = ΔT_ss × (1 - e^(-t/τ))
    τ = C_th × θ (board thermal mass only; wire mass is ignored)
    Returns float('inf') if steady-state ΔT < (Tj_max - T_ambient).
    """
    theta_ba = net["theta"]
    dt_max = tj_max - t_ambient
    dt_ss = board_rise(p_board, net)
    if dt_ss <= dt_max:
        return float('inf')  # never reaches Tj_max
    tau = c_th * theta_ba
    return -tau * math.log(1.0 - dt_max / dt_ss)


def print_full_report(profile_key: str, i: float, v_bus: float, duty: float,
                      f_pwm: float, comp_pwm: bool, dead_time: float, n_active: int,
                      tc: dict):
    p = PROFILES[profile_key]
    rds_hot = p["rds_on"] * p["rds_tempco"]
    losses = calc_phase_losses(i, v_bus, duty, f_pwm, comp_pwm, dead_time, p)

    p_board = losses["p_total"] * n_active
    p_motor = v_bus * i * duty * n_active
    eff = p_motor / (p_motor + p_board) * 100 if p_motor > 0 else 0

    print("=" * 70)
    print(f"  4in1 ESC Power Loss Report  -  {p['name']}")
    print(f"  AM32 6-Step Trapezoidal  |  NSG2065Q gate driver")
    print("=" * 70)
    print(f"  Battery voltage:      {v_bus:.1f} V")
    print(f"  Phase current:        {i:.1f} A")
    print(f"  Duty cycle:           {duty*100:.1f}%")
    print(f"  PWM frequency:        {f_pwm/1e3:.0f} kHz")
    print(f"  Dead time:            {dead_time*1e9:.0f} ns  (NSG2065Q HW)")
    print(f"  Comp PWM:             {'ON' if comp_pwm else 'OFF'}")
    print(f"  Gate resistor:        {p['rg']:.0f}Ω  →  tr={p['tr']*1e9:.1f}ns  tf={p['tf']*1e9:.1f}ns")
    print(f"  Rds(on):              {p['rds_on']*1e3:.1f}mΩ cold → {rds_hot*1e3:.1f}mΩ hot (×{p['rds_tempco']})")
    print(f"  Active phases:        {n_active}")
    print("-" * 70)

    print(f"\n  Per phase pair (HS + LS MOSFET + copper):")
    print(f"    HS conduction:     {losses['p_cond_hs']:7.3f} W  (I²×Rds×D)")
    if comp_pwm:
        print(f"    LS sync rect:      {losses['p_cond_ls']:7.3f} W  (I²×Rds×(1-D))")
    else:
        print(f"    Body diode:        {losses['p_body']:7.3f} W  (Vf×I×(1-D))")
    print(f"    LOW-phase FET:     {losses['p_cond_low']:7.3f} W  (I²×Rds, 100%)")
    print(f"    Switching:         {losses['p_switch']:7.3f} W")
    print(f"    Dead time:         {losses['p_dead']:7.3f} W")
    print(f"    Reverse recovery:  {losses['p_rr']:7.3f} W  (Qrr={p['qrr']*1e9:.0f}nC)")
    print(f"    Gate drive:        {losses['p_gate']:7.3f} W")
    print(f"    ────────────────────────────────────────")
    print(f"    FET subtotal:      {losses['p_fet']:7.3f} W")
    print(f"    Copper (×2):       {losses['p_copper']:7.3f} W  ({p['r_copper']*1e3:.1f}mΩ/phase)")
    print(f"    Shunt:             {losses['p_shunt']:7.3f} W")
    print(f"    ────────────────────────────────────────")
    print(f"    Phase total:       {losses['p_total']:7.3f} W")

    print(f"\n  Board totals ({n_active} phases):")
    print(f"    Heat dissipation:  {p_board:7.2f} W")
    print(f"    Motor output:      {p_motor:7.1f} W")
    print(f"    Efficiency:        {eff:7.1f}%")

    # ─── Thermal ───
    area = p["board_area"]
    c_th = board_thermal_mass(area, p["layers"], p["oz_outer"], p["oz_inner"])
    t_amb = tc["ambient"]
    cases = [("Still air (bench)", True),
             (f"Airflow {tc['airspeed']:.0f} m/s", False)]

    print(f"\n  Thermal ({area:.0f}mm² board, {p['layers']}L "
          f"{p['oz_outer']:.0f}oz/{p['oz_inner']}oz, flow length {p['board_len']:.1f}mm, "
          f"ambient {t_amb:.0f}°C)")
    if tc["wires"]:
        print(f"  Wires: 2x {tc['bat_awg']:g} AWG {tc['bat_len']:.0f}mm battery, "
              f"{3*n_active}x {tc['motor_awg']:g} AWG {tc['motor_len']:.0f}mm motor")
    else:
        print("  Wires: not modelled (--no-wires)")
    estimate_banner(tc)
    print(f"  {'Case':<22s} {'h':>6s} {'G_brd':>6s} {'G_wire':>6s} {'θ':>7s} "
          f"{'ΔT':>6s} {'T_brd':>6s} {'Tj':>6s} {'t→150°C':>8s}")
    print(f"  {'-'*76}")
    p_worst_fet = max(
        losses["p_cond_hs"] + losses["p_switch"] + losses["p_dead"]/2 + losses["p_rr"],
        losses["p_cond_low"] + losses["p_body"] + losses["p_dead"]/2,
    )
    for label, still in cases:
        net = thermal_network(p, tc, still, i, duty, n_active)
        dt = board_rise(p_board, net)
        t_brd = t_amb + dt
        tj = t_brd + p_worst_fet * p["rth_jc"]
        t_max = transient_time_to_tj(p_board, net, c_th, 150, t_amb)
        t_str = "never" if t_max == float('inf') else f"{t_max:.1f} s"
        w = " !! EXCEED" if tj > 150 else " ! HOT" if tj > 125 else ""
        print(f"  {label:<22s} {net['h_board']:5.0f}  {net['g_board']:5.3f}  "
              f"{net['g_wires']:5.3f} {net['theta']:5.1f}°/W {dt:+5.0f}  {t_brd:5.0f}°C "
              f"{tj:5.0f}°C {t_str:>8s}{w}")
    print(f"  h in W/m²K (board, both sides), G in W/K, T_brd = MOSFET case/board,"
          f" Tj adds the worst FET's RθJC.")
    print(f"  Board thermal mass: {c_th:.2f} J/K")

    # ─── MOSFET limits ───
    print(f"\n  MOSFET: RθJC={p['rth_jc']:.2f}°C/W  Pd_max={p['pd_max']:.0f}W  Tj_max={p['tj_max']:.0f}°C")
    print(f"  Worst single FET: {p_worst_fet:.2f}W → ΔTjc={p_worst_fet*p['rth_jc']:.1f}°C above pad")
    print("=" * 70)


def sweep(profile_key: str, currents: list, v_bus: float, duty: float,
          f_pwm: float, comp_pwm: bool, dead_time: float, n_active: int, tc: dict):
    p = PROFILES[profile_key]
    area = p["board_area"]
    c_th = board_thermal_mass(area, p["layers"], p["oz_outer"], p["oz_inner"])
    t_amb = tc["ambient"]

    print()
    print(f"  {p['name']}  @  {v_bus:.0f}V  {duty*100:.0f}%  {f_pwm/1e3:.0f}kHz  "
          f"comp_pwm={'ON' if comp_pwm else 'OFF'}")
    print(f"  Board: {area:.0f}mm²  airflow {tc['airspeed']:.0f} m/s  "
          f"wires {'on' if tc['wires'] else 'off'}  C_th={c_th:.2f}J/K  ambient {t_amb:.0f}°C")
    estimate_banner(tc)
    print(f"  {'I':>6s}  {'Phase':>7s}  {'Board':>7s}  {'Eff':>5s}  "
          f"{'Tj_fly':>6s}  {'t→150°C':>8s}  {'Rating':>12s}")
    print(f"  {'-'*66}")

    for current in currents:
        losses = calc_phase_losses(current, v_bus, duty, f_pwm, comp_pwm, dead_time, p)
        p_board = losses["p_total"] * n_active
        p_motor = v_bus * current * duty * n_active
        eff = p_motor / (p_motor + p_board) * 100 if p_motor > 0 else 0
        net = thermal_network(p, tc, False, current, duty, n_active)
        tj_fly = t_amb + board_rise(p_board, net)
        t_max = transient_time_to_tj(p_board, net, c_th, 150, t_amb)

        if t_max == float('inf'):
            t_str = "∞"
            if tj_fly < 100:
                rating = "continuous"
            elif tj_fly < 125:
                rating = "continuous*"
            else:
                rating = "marginal"
        elif t_max > 10:
            t_str = f"{t_max:.0f}s"
            rating = "burst OK"
        elif t_max > 3:
            t_str = f"{t_max:.1f}s"
            rating = "burst limit"
        else:
            t_str = f"{t_max:.1f}s"
            rating = "DANGER"

        print(f"  {current:5.0f}A  {losses['p_total']:6.2f}W  {p_board:6.1f}W  "
              f"{eff:4.1f}%  {tj_fly:5.0f}°C  {t_str:>8s}  {rating:>12s}")

    print()
    print("  Tj_fly = board/MOSFET case temperature at the set airspeed")
    print("  continuous  = Tj < 100°C steady-state at the set airspeed")
    print("  continuous* = Tj 100-125°C (hot but survivable)")
    print("  marginal    = Tj 125-150°C (near limit)")
    print("  burst OK    = >10s to Tj_max (typical punch-out)")
    print("  burst limit = 3-10s to Tj_max")
    print()


def compare_boards(v_bus: float, duty: float, f_pwm: float, comp_pwm: bool,
                   dead_time: float, n_active: int, tc: dict):
    """Side-by-side comparison of both ESC variants."""
    currents = [5, 10, 15, 20, 25, 30, 35, 40, 50]

    print()
    print("=" * 78)
    print("  BOARD COMPARISON  -  20×20 vs 30×30")
    print(f"  {v_bus:.0f}V  {duty*100:.0f}% duty  {f_pwm/1e3:.0f}kHz  "
          f"comp_pwm={'ON' if comp_pwm else 'OFF'}  {n_active} phases")
    print(f"  airflow {tc['airspeed']:.0f} m/s, each board with its own default wires"
          f" ({'on' if tc['wires'] else 'off'})")
    estimate_banner(tc)
    print("=" * 78)

    for key in ["20x20", "30x30"]:
        p = PROFILES[key]
        area = p["board_area"]
        c_th = board_thermal_mass(area, p["layers"], p["oz_outer"], p["oz_inner"])
        ktc = dict(tc, bat_awg=p["bat_awg"], bat_len=p["bat_len"],
                   motor_awg=p["motor_awg"], motor_len=p["motor_len"])
        theta_fly = thermal_network(p, ktc, False, 30.0, duty, n_active)["theta"]
        rds_hot = p["rds_on"] * p["rds_tempco"]

        print(f"\n  {p['name']}")
        print(f"  Rds(on)={rds_hot*1e3:.1f}mΩ hot  Rg={p['rg']:.0f}Ω  "
              f"Qrr={p['qrr']*1e9:.0f}nC  RθJC={p['rth_jc']:.2f}°/W")
        print(f"  θ_fly(30A)={theta_fly:.1f}°/W  C_th={c_th:.2f}J/K  "
              f"R_cu={p['r_copper']*1e3:.1f}mΩ/phase")
        print(f"  {'I':>6s}  {'Board W':>7s}  {'Eff':>5s}  "
              f"{'Tj_fly':>6s}  {'t→150°C':>8s}")
        print(f"  {'-'*44}")

        for current in currents:
            losses = calc_phase_losses(current, v_bus, duty, f_pwm, comp_pwm, dead_time, p)
            p_board = losses["p_total"] * n_active
            p_motor = v_bus * current * duty * n_active
            eff = p_motor / (p_motor + p_board) * 100 if p_motor > 0 else 0
            net = thermal_network(p, ktc, False, current, duty, n_active)
            tj_fly = tc["ambient"] + board_rise(p_board, net)
            t_max = transient_time_to_tj(p_board, net, c_th, 150, tc["ambient"])
            t_str = "∞" if t_max == float('inf') else f"{t_max:.1f}s" if t_max < 60 else f"{t_max/60:.0f}m"
            warn = " !!" if tj_fly > 150 else " !" if tj_fly > 125 else ""
            print(f"  {current:5.0f}A  {p_board:6.1f}W  {eff:4.1f}%  "
                  f"{tj_fly:5.0f}°C  {t_str:>8s}{warn}")

    print()


def compare_pcb_options(profile_key: str, i: float, v_bus: float, duty: float,
                        f_pwm: float, comp_pwm: bool, dead_time: float, n_active: int,
                        tc: dict):
    """Show impact of different PCB stackups on thermal performance."""
    p = PROFILES[profile_key]

    print()
    print(f"  PCB stackup comparison for {p['name']} @ {i:.0f}A {v_bus:.0f}V {duty*100:.0f}%")
    estimate_banner(tc)
    print("=" * 78)
    print(f"  {'Option':<38s} {'R_cu':>5s} {'Board W':>7s} {'Tj_fly':>6s} "
          f"{'t→150':>6s} {'Notes'}")
    print(f"  {'-'*76}")

    for opt_key, opt in PCB_OPTIONS.items():
        r_cu = copper_resistance_scaled(p["r_copper"], p["oz_outer"], opt["oz_outer"])
        losses = calc_phase_losses(i, v_bus, duty, f_pwm, comp_pwm, dead_time, p,
                                   r_copper_override=r_cu)
        p_board = losses["p_total"] * n_active
        area = p["board_area"]
        c_th = board_thermal_mass(area, opt["layers"], opt["oz_outer"], opt["oz_inner"])
        net = thermal_network(p, tc, False, i, duty, n_active)
        tj = tc["ambient"] + board_rise(p_board, net)
        t_max = transient_time_to_tj(p_board, net, c_th, 150, tc["ambient"])
        t_str = "∞" if t_max == float('inf') else f"{t_max:.1f}s"

        print(f"  {opt['label']:<38s} {r_cu*1e3:4.1f}  {p_board:6.1f}W  "
              f"{tj:5.0f}°C  {t_str:>5s}  {opt['notes']}")

    print()


def calibrate(profile_key: str, i: float, v_bus: float, duty: float, f_pwm: float,
              comp_pwm: bool, dead_time: float, n_active: int, tc: dict, t_meas: float):
    """Fit the h factor so the modelled board/MOSFET case temperature matches one
    steady-state measurement at the given current and airspeed."""
    p = PROFILES[profile_key]
    losses = calc_phase_losses(i, v_bus, duty, f_pwm, comp_pwm, dead_time, p)
    p_board = losses["p_total"] * n_active

    def t_model(k):
        net = thermal_network(p, dict(tc, h_factor=k), False, i, duty, n_active)
        return tc["ambient"] + board_rise(p_board, net)

    lo, hi = 0.05, 20.0
    if not (t_model(hi) <= t_meas <= t_model(lo)):
        print(f"  Cannot calibrate: {t_meas:.0f}°C is outside the model's range "
              f"{t_model(hi):.0f} to {t_model(lo):.0f}°C for h factor {lo} to {hi}.")
        print("  Check the operating point (-i, -v, -d, --comp-pwm, --airspeed, --ambient).")
        return
    for _ in range(80):
        mid = math.sqrt(lo * hi)
        if t_model(mid) > t_meas:
            lo = mid
        else:
            hi = mid
    k = math.sqrt(lo * hi)
    print(f"  Calibration ({p['name']}): {i:.1f} A, {v_bus:.1f} V, {duty*100:.0f}%, "
          f"{tc['airspeed']:.1f} m/s, ambient {tc['ambient']:.0f}°C, "
          f"wires {'on' if tc['wires'] else 'off'}")
    print(f"  Modelled board loss {p_board:.1f} W, measured MOSFET case {t_meas:.1f}°C")
    print(f"  Fitted h factor: {k:.2f} (assumed default {H_FACTOR_DEFAULT})")
    print(f"  Use it with: --h-factor {k:.2f}")
    print("  One point fits one number: it absorbs every model error at this operating point.")


def main():
    parser = argparse.ArgumentParser(
        description="4in1 ESC power loss calculator (AM32 6-step trapezoidal)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""\
examples:
  %(prog)s -p 20x20 -i 30 -v 16.8 -d 80
  %(prog)s -p 30x30 -i 40 -v 25.2 -d 50 --comp-pwm
  %(prog)s -p 20x20 --sweep 5,10,15,20,25,30,35,40
  %(prog)s --compare -v 16.8 -d 80
  %(prog)s --pcb-options -p 30x30 -i 30 -v 16.8 -d 80
  %(prog)s -p 20x20 -i 30 --airspeed 8 --no-wires
  %(prog)s -p 20x20 -i 20 -d 60 --airspeed 15 --calibrate 85
""")
    parser.add_argument("-p", "--profile", choices=["20x20", "30x30"], default="20x20",
                        help="ESC variant (default: 20x20)")
    parser.add_argument("-i", "--current", type=float, default=30.0)
    parser.add_argument("-v", "--voltage", type=float, default=16.8)
    parser.add_argument("-d", "--duty", type=float, default=80.0)
    parser.add_argument("-f", "--pwm-freq", type=float, default=24000)
    parser.add_argument("--dead-time", type=float, default=200e-9)
    parser.add_argument("--comp-pwm", action="store_true")
    parser.add_argument("-n", "--num-active", type=int, default=4)
    parser.add_argument("--sweep", type=str, default=None)
    parser.add_argument("--compare", action="store_true",
                        help="compare 20x20 vs 30x30 side by side")
    parser.add_argument("--pcb-options", action="store_true",
                        help="compare PCB stackup options")
    parser.add_argument("--airspeed", type=float, default=20.0,
                        help="airflow over the board in m/s (default 20)")
    parser.add_argument("--ambient", type=float, default=25.0,
                        help="ambient air temperature in C (default 25)")
    parser.add_argument("--h-factor", type=float, default=None,
                        help=f"prop-wash multiplier on the correlation h "
                             f"(default {H_FACTOR_DEFAULT}, an assumption; fit with --calibrate)")
    parser.add_argument("--no-wires", action="store_true",
                        help="ignore heat conducted out through battery and motor wires")
    parser.add_argument("--bat-awg", type=float, default=None, help="battery lead AWG")
    parser.add_argument("--bat-len", type=float, default=None, help="battery lead length, mm")
    parser.add_argument("--motor-awg", type=float, default=None, help="motor wire AWG")
    parser.add_argument("--motor-len", type=float, default=None, help="motor wire length, mm")
    parser.add_argument("--calibrate", type=float, default=None, metavar="T_MEAS",
                        help="measured steady MOSFET case temperature (C) at -i/-v/-d and "
                             "--airspeed: fit and print the h factor")

    args = parser.parse_args()
    duty = args.duty / 100.0
    prof = PROFILES[args.profile]
    tc = {
        "airspeed": args.airspeed,
        "ambient": args.ambient,
        "h_factor": args.h_factor if args.h_factor is not None else H_FACTOR_DEFAULT,
        "calibrated": args.h_factor is not None,
        "wires": not args.no_wires,
        "bat_awg": args.bat_awg if args.bat_awg is not None else prof["bat_awg"],
        "bat_len": args.bat_len if args.bat_len is not None else prof["bat_len"],
        "motor_awg": args.motor_awg if args.motor_awg is not None else prof["motor_awg"],
        "motor_len": args.motor_len if args.motor_len is not None else prof["motor_len"],
    }

    if args.calibrate is not None:
        calibrate(args.profile, args.current, args.voltage, duty, args.pwm_freq,
                  args.comp_pwm, args.dead_time, args.num_active, tc, args.calibrate)
        return

    if args.compare:
        compare_boards(args.voltage, duty, args.pwm_freq, args.comp_pwm,
                       args.dead_time, args.num_active, tc)
    elif args.pcb_options:
        compare_pcb_options(args.profile, args.current, args.voltage, duty,
                            args.pwm_freq, args.comp_pwm, args.dead_time, args.num_active,
                            tc)
    elif args.sweep:
        currents = [float(x) for x in args.sweep.split(",")]
        sweep(args.profile, currents, args.voltage, duty, args.pwm_freq,
              args.comp_pwm, args.dead_time, args.num_active, tc)
    else:
        print_full_report(args.profile, args.current, args.voltage, duty,
                          args.pwm_freq, args.comp_pwm, args.dead_time, args.num_active,
                          tc)


if __name__ == "__main__":
    main()
