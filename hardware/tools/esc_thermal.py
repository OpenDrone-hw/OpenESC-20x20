#!/usr/bin/env python3
"""
4in1 ESC Power Loss & Thermal Calculator

Models AM32 trapezoidal 6-step commutation with steady-state and transient thermal.

MOSFET profiles:
  20x20: DOY180N03T (Doingter V1.0, hardware/KiCad-Library/datasheet/DOY180N03T.pdf),
         Q1-Q24, Rg=15R (R1, R2, ...), 6L 2 oz outer / 1 oz inner, 900 mm2 outline.
  30x30: SP40N01GHNK (Siliup Ver-1.1), Rg=15R, 6L 2 oz outer / 1 oz inner,
         1611 mm2 outline (OpenESC-30x30 hardware/4in1.kicad_pcb).
  Gate driver for both: NSG2065Q (NSIC V1.0).

Assumes equal phase currents, a regulated 10 V drive and a uniform board.
The model cannot establish junction temperature, current rating or safe run time.
"""

import argparse
import math
from contextlib import redirect_stdout
from io import StringIO

# ═══════════════════════════════════════════════════════════════
#  MOSFET data and board assumptions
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
        "board_area":   900.0,      # mm² gross outline area
        "max_pack":     25.2,       # V, 6S LiPo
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
        "qg_at_10v":    125e-9,     # C  approximate, p3 gate charge curve at 10 V, 85 A
        "qgd":          15.5e-9,    # C  p2 table at 20 V drive, 30 A, used as an estimate
        "vgs":          10.0,       # V
        "rg":           15.0,       # Ω  external gate resistor (15R, schematic)
        "v_plateau":    2.8,        # V  approximate, p3 gate charge curve at 85 A
        "vf_body_cold": 0.75,       # V  estimate
        "vf_body_hot":  0.60,       # V  estimate
        "trr":          29e-9,      # s  (p2)
        "qrr":          113e-9,     # C  (p2)
        "rth_jc":       0.96,       # °C/W (p2), better, larger package
        "pd_max":       130.0,      # W
        "tj_max":       150.0,      # °C
        # OpenESC-30x30/hardware/4in1.kicad_pcb
        "board_mm":     30.5,       # mm mounting pattern
        "board_area":   1611.0,     # mm² gross outline area
        "max_pack":     33.6,       # V, 8S LiPo
        "r_copper":     2.0e-3,     # Ω per phase, unmeasured estimate
        "r_shunt":      0.1e-3,     # Ω Rsense1 and Rsense2 in parallel
        "layers":       6,
        "oz_outer":     2,
        "oz_inner":     1,
    },
}

# ─── NSG2065Q gate driver (shared) ───
GATE_DRIVER = {
    "min_pulse":      1e-6,     # s  NSG2065Q input pulse, p5 §8.5 note 2
    "dead_time_typ":  200e-9,   # s  p6, 15 V and 1 nF test conditions
    "dead_time_min":  100e-9,
    "dead_time_max":  300e-9,
    "io_source":      1.2,      # A
    "io_sink":        1.5,      # A
}

# ─── Thermal scenarios ───
# h = convective heat transfer coefficient (W/m²·K)
# θ_board = 1 / (h × A_both_sides)
THERMAL_SCENARIOS = {
    "still":        {"h": 15,   "label": "Still air"},
    "light_flow":   {"h": 50,   "label": "Light flow"},
    "strong_flow":  {"h": 100,  "label": "Strong flow"},
    "direct_blast": {"h": 150,  "label": "Direct flow"},
}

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
        "label":    "6L 2oz/1oz (both boards)",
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


def board_theta(area_mm2: float, h: float) -> float:
    """Board-to-ambient thermal resistance (°C/W), both sides convecting."""
    area_m2 = area_mm2 * 2.0 * 1e-6
    return 1.0 / (h * area_m2)


def board_thermal_mass(area_mm2: float, layers: int, oz_outer: float, oz_inner: float,
                       board_thickness_mm: float = 1.6) -> float:
    """Board thermal capacitance in J/K.

    Gross outline with solid copper layers. Ignores drilling and components.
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


def calc_losses(i: float, v_bus: float, duty: float, f_pwm: float,
                comp_pwm: bool, dead_time: float, p: dict, n_active: int,
                r_copper_override: float = None) -> dict:
    """One phase pair per active channel, with one shared input shunt."""
    if not all(math.isfinite(x) and x > 0 for x in (i, v_bus, f_pwm)):
        raise ValueError("current, voltage and PWM frequency must be finite and positive")
    if not 0 < duty < 1:
        raise ValueError("this switching model requires a duty between 0 and 100 percent, exclusive")
    # LMR54406 p7: 98% typical maximum switch duty. This ideal screen
    # cannot establish the actual dropout voltage of an assembled board.
    if v_bus * 0.98 < p["vgs"]:
        raise ValueError("the assumed 10 V drive exceeds the model's ideal 98% step-down output")
    if v_bus > p["max_pack"]:
        raise ValueError(f"{p['name'].split()[0]} profile covers packs up to {p['max_pack']:g} V")
    if not GATE_DRIVER["dead_time_min"] <= dead_time <= GATE_DRIVER["dead_time_max"]:
        raise ValueError("enter NSG2065Q dead time in seconds (100e-9 to 300e-9)")

    # Use the model's switching windows as proxies for logic pulses.
    # Firmware timing and measured HIN/LIN widths are unavailable here.
    off = 1.0 - duty
    dead = 2.0 * dead_time * f_pwm if comp_pwm else 0.0
    window = min(duty, off - dead)
    minimum = GATE_DRIVER["min_pulse"] * f_pwm
    if window < minimum and not math.isclose(window, minimum, rel_tol=1e-12):
        raise ValueError("model uses on and off windows as pulse estimates and needs at least 1 µs each")

    rds = p["rds_on"] * p["rds_tempco"]  # hot Rds(on)
    vf = p["vf_body_hot"]
    r_cu = p["r_copper"] if r_copper_override is None else r_copper_override

    # Conduction
    p_cond_hs = i**2 * rds * duty
    # Duty is the HS on-time fraction. In complementary mode the two
    # dead times occupy part of the LS on-time.
    p_cond_ls = i**2 * rds * (off - dead) if comp_pwm else 0.0
    p_body = 0.0 if comp_pwm else vf * i * off
    p_dead = vf * i * dead
    p_cond_low = i**2 * rds  # LOW-phase FET, 100% on

    # Miller plateau crossing, neglecting internal gate and driver resistance.
    tr = p["qgd"] * p["rg"] / (p["vgs"] - p["v_plateau"])
    tf = p["qgd"] * p["rg"] / p["v_plateau"]
    p_switch = 0.5 * v_bus * i * (tr + tf) * f_pwm

    # Reverse recovery (Qrr-based model)
    p_rr = p["qrr"] * v_bus * f_pwm

    # HS and optional synchronous LS switch at PWM, return FET at ~200 Hz.
    pwm_gates = 2 if comp_pwm else 1
    p_gate = p["qg_at_10v"] * p["vgs"] * (pwm_gates * f_pwm + 200)

    # Copper (both phase traces in the current path)
    p_copper = i**2 * r_cu * 2.0

    # Use the mean DC input current, a lower bound for RMS shunt loss.
    # PWM ripple and auxiliary loads are unknown.
    i_bus = n_active * i * duty
    p_shunt = i_bus**2 * p["r_shunt"]

    p_fet = p_cond_hs + p_cond_ls + p_body + p_cond_low + p_switch + p_dead + p_rr + p_gate
    p_channel = p_fet + p_copper
    p_board = n_active * p_channel + p_shunt
    if p_board >= v_bus * i_bus:
        raise ValueError(f"{p['name'].split()[0]} at {i:g} A and {r_cu*1e3:g} mΩ/phase: "
                         "loss reaches or exceeds input power in the motoring model")

    return {
        "p_cond_hs": p_cond_hs, "p_cond_ls": p_cond_ls, "p_body": p_body,
        "p_cond_low": p_cond_low, "p_switch": p_switch, "p_dead": p_dead,
        "p_rr": p_rr, "p_gate": p_gate, "p_copper": p_copper, "p_shunt": p_shunt,
        "tr": tr, "tf": tf, "i_bus": i_bus,
        "p_fet": p_fet, "p_channel": p_channel, "p_board": p_board,
    }


def board_time_to_temp(p_board: float, theta_ba: float, c_th: float,
                       target: float, t_ambient: float) -> float:
    """Time (seconds) from ambient to a uniform board temperature.

    Simple first-order RC model: ΔT(t) = ΔT_ss × (1 - e^(-t/τ))
    τ = C_th × θ_ba
    Returns infinity if the board never reaches the target.
    """
    dt_max = target - t_ambient
    dt_ss = p_board * theta_ba
    if dt_ss <= dt_max:
        return float('inf')
    tau = c_th * theta_ba
    return -tau * math.log(1.0 - dt_max / dt_ss)


def board_temp(degrees: float) -> str:
    """Avoid extrapolating fixed loss coefficients far beyond their range."""
    if 149.5 <= degrees < 150:
        return "<150°C"
    return ">150°C" if degrees > 150 else f"{degrees:.0f}°C"


def print_full_report(profile_key: str, i: float, v_bus: float, duty: float,
                      f_pwm: float, comp_pwm: bool, dead_time: float, n_active: int):
    p = PROFILES[profile_key]
    rds_hot = p["rds_on"] * p["rds_tempco"]
    losses = calc_losses(i, v_bus, duty, f_pwm, comp_pwm, dead_time, p, n_active)
    p_board = losses["p_board"]

    print("=" * 70)
    print(f"  4in1 ESC Power Loss Report  -  {p['name']}")
    print(f"  AM32 6-Step Trapezoidal  |  NSG2065Q gate driver")
    print("=" * 70)
    print(f"  Battery voltage:      {v_bus:.1f} V")
    print(f"  Phase current:        {i:.1f} A")
    print(f"  Duty cycle:           {duty*100:.1f}%")
    print(f"  PWM frequency:        {f_pwm/1e3:.0f} kHz")
    if comp_pwm:
        print(f"  Assumed dead time:    {dead_time*1e9:.0f} ns per edge")
    print(f"  Comp PWM:             {'ON' if comp_pwm else 'OFF'}")
    print(f"  Gate resistor:        {p['rg']:.0f}Ω  →  tr={losses['tr']*1e9:.1f}ns  tf={losses['tf']*1e9:.1f}ns")
    print(f"  Rds(on):              {p['rds_on']*1e3:.1f}mΩ cold → {rds_hot*1e3:.1f}mΩ hot (×{p['rds_tempco']})")
    print(f"  Active channels:      {n_active}")
    print("-" * 70)

    print(f"\n  Per phase pair (HS + LS MOSFET + copper):")
    print(f"    HS conduction:     {losses['p_cond_hs']:7.3f} W  (I²×Rds×D)")
    if comp_pwm:
        print(f"    LS sync rect:      {losses['p_cond_ls']:7.3f} W  (excludes dead time)")
        print(f"    Dead time:         {losses['p_dead']:7.3f} W")
    else:
        print(f"    Body diode:        {losses['p_body']:7.3f} W  (Vf×I×(1-D))")
    print(f"    LOW-phase FET:     {losses['p_cond_low']:7.3f} W  (I²×Rds, 100%)")
    print(f"    Switching:         {losses['p_switch']:7.3f} W")
    print(f"    Reverse recovery:  {losses['p_rr']:7.3f} W  (Qrr={p['qrr']*1e9:.0f}nC)")
    print(f"    Gate drive:        {losses['p_gate']:7.3f} W")
    print(f"    ────────────────────────────────────────")
    print(f"    FETs and drive:    {losses['p_fet']:7.3f} W")
    print(f"    Copper (×2):       {losses['p_copper']:7.3f} W  ({p['r_copper']*1e3:.1f}mΩ/phase)")
    print(f"    ────────────────────────────────────────")
    print(f"    Channel total:     {losses['p_channel']:7.3f} W")

    print(f"\n  Board totals ({n_active} channels):")
    print(f"    Mean bus current:  {losses['i_bus']:7.1f} A  (channels × I × duty)")
    print(f"    Shared shunt:      {losses['p_shunt']:7.3f} W  ({p['r_shunt']*1e3:.1f}mΩ, excludes ripple)")
    print(f"    Heat dissipation:  {p_board:7.2f} W")

    # ─── Steady-state thermal ───
    area = p["board_area"]
    c_th = board_thermal_mass(area, p["layers"], p["oz_outer"], p["oz_inner"])

    print(f"\n  Steady-state board temperatures ({area:.0f}mm², {p['layers']}L "
          f"{p['oz_outer']:.0f}oz/{p['oz_inner']}oz):")
    print(f"  {'Scenario':<18s} {'h (W/m²K)':>10s} {'θ':>7s}  {'@25°C':>7s}  {'@40°C':>7s}")
    print(f"  {'-'*62}")

    for key, sc in THERMAL_SCENARIOS.items():
        theta = board_theta(area, sc["h"])
        dt = p_board * theta
        print(f"  {sc['label']:<18s} {sc['h']:10g} {theta:5.1f}°/W "
              f"{board_temp(25+dt):>7s}  {board_temp(40+dt):>7s}")

    # ─── Transient thermal ───
    print("\n  Board temperature from 25°C ambient:")
    print(f"  Board thermal mass: {c_th:.2f} J/K")
    print(f"  {'Scenario':<28s} {'τ':>6s}  {'t to 150°C':>10s}")
    print(f"  {'-'*50}")

    for key, sc in THERMAL_SCENARIOS.items():
        theta = board_theta(area, sc["h"])
        tau = c_th * theta
        t_max = board_time_to_temp(p_board, theta, c_th, 150, 25)
        if t_max == float('inf'):
            t_str = "—"
        elif t_max < 1:
            t_str = f"{t_max*1000:.0f} ms"
        else:
            t_str = f"{t_max:.1f} s"
        print(f"  {sc['label']:<28s} {tau:5.1f}s   {t_str:>10s}")

    print("=" * 70)


def sweep(profile_key: str, currents: list, v_bus: float, duty: float,
          f_pwm: float, comp_pwm: bool, dead_time: float, n_active: int):
    p = PROFILES[profile_key]
    area = p["board_area"]
    c_th = board_thermal_mass(area, p["layers"], p["oz_outer"], p["oz_inner"])
    theta = board_theta(area, THERMAL_SCENARIOS["strong_flow"]["h"])

    print(f"\n  {p['name']}  @  {v_bus:g}V  {duty*100:g}%  {f_pwm/1e3:g}kHz  "
          f"comp_pwm={'ON' if comp_pwm else 'OFF'}  {n_active} channels")
    print(f"  Board: {area:.0f}mm²  θ={theta:.1f}°/W  C_th={c_th:.2f}J/K  "
          f"Rg={p['rg']:g}Ω  R_cu={p['r_copper']*1e3:.1f}mΩ/phase")
    print("  Board temperatures at 25°C ambient in strong airflow.")
    print(f"  {'I':>6s}  {'Channel':>7s}  {'Shunt':>7s}  {'Board':>7s}  "
          f"{'Temp':>7s}  {'t→150°C':>8s}")
    print(f"  {'-'*52}")

    for current in currents:
        losses = calc_losses(current, v_bus, duty, f_pwm, comp_pwm, dead_time, p, n_active)
        p_board = losses["p_board"]
        temp = 25 + p_board * theta
        t_max = board_time_to_temp(p_board, theta, c_th, 150, 25)
        t_str = "—" if math.isinf(t_max) else f"{t_max:.1f}s"
        print(f"  {current:5g}A  {losses['p_channel']:6.2f}W  {losses['p_shunt']:6.2f}W  "
              f"{p_board:6.2f}W  {board_temp(temp):>7s}  {t_str:>8s}")


def compare_pcb_options(profile_key: str, i: float, v_bus: float, duty: float,
                        f_pwm: float, comp_pwm: bool, dead_time: float, n_active: int):
    """Show impact of different PCB stackups on thermal performance."""
    p = PROFILES[profile_key]

    print()
    print(f"  PCB stackup comparison for {p['name']} @ {i:g}A {v_bus:g}V {duty*100:g}%")
    print(f"  {n_active} channels. Board temperatures at 25°C ambient in strong airflow.")
    print("=" * 78)
    print(f"  {'Option':<32s} {'R_cu (mΩ)':>9s} {'Board':>7s} {'Temp':>7s} "
          f"{'t→150°C':>8s} {'Notes'}")
    print(f"  {'-'*76}")

    for opt_key, opt in PCB_OPTIONS.items():
        r_cu = copper_resistance_scaled(p["r_copper"], p["oz_outer"], opt["oz_outer"])
        losses = calc_losses(i, v_bus, duty, f_pwm, comp_pwm, dead_time, p, n_active,
                             r_copper_override=r_cu)
        p_board = losses["p_board"]
        area = p["board_area"]
        c_th = board_thermal_mass(area, opt["layers"], opt["oz_outer"], opt["oz_inner"])
        theta = board_theta(area, THERMAL_SCENARIOS["strong_flow"]["h"])
        temp = 25 + p_board * theta
        t_max = board_time_to_temp(p_board, theta, c_th, 150, 25)
        t_str = "—" if math.isinf(t_max) else f"{t_max:.1f}s"

        print(f"  {opt['label']:<32s} {r_cu*1e3:9.1f} {p_board:6.2f}W {board_temp(temp):>7s} "
              f"{t_str:>8s} {opt['notes']}")

    print()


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
""")
    parser.add_argument("-p", "--profile", choices=["20x20", "30x30"], default="20x20",
                        help="ESC variant (default: 20x20)")
    parser.add_argument("-i", "--current", type=float, default=30.0)
    parser.add_argument("-v", "--voltage", type=float, default=16.8)
    parser.add_argument("-d", "--duty", type=float, default=80.0,
                        help="high-side on-time as a percentage (0 < duty < 100)")
    parser.add_argument("-f", "--pwm-freq", type=float, default=24000)
    parser.add_argument("--dead-time", type=float, default=GATE_DRIVER["dead_time_typ"],
                        help="seconds per edge, 100e-9 to 300e-9 (NSG2065Q at 15 V and 1 nF, default 200e-9)")
    parser.add_argument("--comp-pwm", action="store_true")
    parser.add_argument("-n", "--num-active", type=int, choices=range(1, 5), default=4,
                        help="number of equally loaded motor channels")
    parser.add_argument("--sweep", type=str, default=None)
    parser.add_argument("--compare", action="store_true",
                        help="compare 20x20 vs 30x30 side by side")
    parser.add_argument("--pcb-options", action="store_true",
                        help="compare PCB stackup options")

    args = parser.parse_args()
    duty = args.duty / 100.0

    if args.sweep is not None:
        try:
            args.sweep = [float(x) for x in args.sweep.split(",")]
        except ValueError:
            parser.error("sweep currents must be comma-separated numbers")

    try:
        # A late invalid row must not leave a partial table on stdout.
        with redirect_stdout(StringIO()) as output:
            report(args, duty)
    except ValueError as exc:
        parser.error(str(exc))
    except OverflowError:
        parser.error("input exceeds the numerical range of the model")
    print(output.getvalue(), end="")


def report(args, duty):
    print("Uniform board model with 10 V gate drive. Shunt loss excludes ripple.")
    print("These estimates cannot establish junction temperature or safe operating limits.")
    print("A dash means the board model never reaches 150°C at constant loss.")

    if args.compare:
        print("Diode inputs differ. 20x20 uses a 1.2 V cold maximum, 30x30 a 0.6 V estimate.")
        for key in PROFILES:
            sweep(key, [5, 10, 15, 20, 25, 30, 35, 40, 50], args.voltage, duty,
                  args.pwm_freq, args.comp_pwm, args.dead_time, args.num_active)
    elif args.pcb_options:
        compare_pcb_options(args.profile, args.current, args.voltage, duty,
                            args.pwm_freq, args.comp_pwm, args.dead_time, args.num_active)
    elif args.sweep is not None:
        sweep(args.profile, args.sweep, args.voltage, duty, args.pwm_freq,
              args.comp_pwm, args.dead_time, args.num_active)
    else:
        print_full_report(args.profile, args.current, args.voltage, duty,
                          args.pwm_freq, args.comp_pwm, args.dead_time, args.num_active)


if __name__ == "__main__":
    main()
