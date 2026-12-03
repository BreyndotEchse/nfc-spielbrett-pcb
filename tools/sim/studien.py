"""Studien zum Antennenpfad (spielbrett_4x4), aufbauend auf antenne_sim.py.

  python studien.py coss          FET-Kapazitaet Cjo 10..60 pF, Transient-Raster C18/C20
  python studien.py mc [N]        Monte-Carlo (Toleranzen), alte (330p/47p) vs. neue (220p/DNP) Abstimmung
  python studien.py tag [Cjo]     Tag auf eigenem Feld + Tag auf Nachbarfeld, induktiv gekoppelt
  python studien.py schalt        Umschalten Kanal 5 -> 6 bei aktivem Feld (Einschwingzeit)
  python studien.py kette         Spannungsabfall VBUS ueber die Modulkette (Rechnung, keine SPICE)

Laeuft parallel (ein ngspice-Prozess je Fall). Benoetigt numpy und ngspice_con.
Ergebnisse 2026-12-03 (Cjo = Body-Kapazitaet bei 0 V, Coss(0 V) ~ 1,4 x Cjo):
  - 330p/47p bricht ab Cjo ~40 pF ein; 220p/C20+C21 unbestueckt bleibt fuer Cjo 10..40 pF >= 180 mApp.
  - Monte-Carlo: alt 6/40 Laeufe < 150 mApp (min 94), neu 0/40 (min 189).
  - Tag: eigener Tag ~17 Vpp (5 kOhm Last), Nachbar-Tag 0,8..2 Vpp je nach Cjo (Uebersprechen
    v. a. ueber den Leckstrom der abgeschalteten Nachbarspule).
"""
import json
import os
import random
import re
import subprocess
import sys

import numpy as np

import antenne_sim as a

HIER = os.path.dirname(os.path.abspath(__file__))
I_TVDD_MAX = 0.15
C18_WERTE = (150, 220, 330, 470, 680)
C20_WERTE = (0, 22, 47, 68, 100)          # 0 = unbestueckt


def _parallel(jobs):
    """jobs: Liste von Argumentlisten fuer 'python studien.py _job ...'; liefert JSON-Ergebnisse."""
    procs = [subprocess.Popen([sys.executable, __file__, "_job"] + [str(x) for x in j],
                              stdout=subprocess.PIPE, text=True, cwd=HIER) for j in jobs]
    return [json.loads(p.communicate()[0].strip().splitlines()[-1]) for p in procs]


# ---------------------------------------------------------------- Einzeljobs
def _job_raster(cjo):
    a.OUT = os.path.join(a.OUT, f"coss_{cjo:g}")
    fet = a.fet_modell(cjo)
    res = []
    for c18 in C18_WERTE:
        for c20 in C20_WERTE:
            r5 = a.transient(5, fet, c18, c20, leise=True)
            r12 = a.transient(12, fet, c18, c20, leise=True)
            res.append((c18, c20, r5["ion"], r12["ion"], max(r5["itv"], r12["itv"])))
    return res


def _job_mc(variante, seed):
    random.seed(int(seed))
    a.OUT = os.path.join(a.OUT, f"mc_{variante}_{seed}")
    c18, c20 = {"alt": (330, 47), "neu": (220, 0)}[variante]
    g = lambda tol: 1 + random.uniform(-tol, tol)
    fak = {n: g(0.05) for n in ("C16", "C17", "C18", "C19", "C20", "C21")}   # C0G +-5 %
    f_l = g(0.05)                                                             # Spulen (PCB)
    cjo, vto = 25 * g(0.4), 1.2 + random.uniform(-0.3, 0.3)                    # FET-Streuung
    orig = a.netz

    def netz(*x, **k):
        out = []
        for zeile in orig(*x, **k):
            p = zeile.split()
            if p and p[0] in fak:
                p[-1] = f"{float(p[-1][:-1]) * fak[p[0]]:.2f}p"
            elif p and re.match(r"LC\d+$", p[0]):
                p[-1] = f"{a.L_SPULE * f_l:.4g}"
            out.append(" ".join(p))
        return out
    a.netz = netz
    fet = a.fet_modell(cjo).replace("Vto=1.2", f"Vto={vto:.2f}")
    r = {s: a.transient(s, fet, c18, c20, leise=True) for s in (5, 12)}
    return {"cjo": cjo, "vto": vto,
            "ion": min(r[5]["ion"], r[12]["ion"]), "itv": max(r[5]["itv"], r[12]["itv"]),
            "vgs": max(r[s][f"mvgs{i}"] for s in (5, 12) for i in (1, 6, 9, 16))}


# ---------------------------------------------------------------- Kopplung Spule/Tag
MU = 4e-7 * np.pi
SPULE_R = [14.8e-3, 14.0e-3, 13.2e-3, 12.4e-3]          # NFC_Coil_D30_N4_W0.4_S0.4, Mittellinien
TAG_R = [10.0e-3 - 0.6e-3 * i for i in range(6)]          # 25-mm-Tag, ~6 Windungen (Annahme)


def _ring(r, cx=0.0, z=0.0, n=360):
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    p = np.stack([cx + r * np.cos(t), r * np.sin(t), np.full(n, z)], 1)
    dl = np.roll(p, -1, 0) - p
    return p + dl / 2, dl


def _m(l1, l2, a_draht=1e-9):
    """Gegeninduktivitaet zweier Ringe (Neumann-Formel, numerisch)."""
    (p1, d1), (p2, d2) = l1, l2
    r = np.sqrt(np.linalg.norm(p1[:, None] - p2[None], axis=2) ** 2 + a_draht ** 2)
    return MU / (4 * np.pi) * np.sum((d1 @ d2.T) / r)


def _l_eigen(ringe, a_draht):
    return sum(_m(x, y, a_draht if i == j else 1e-9) for i, x in enumerate(ringe) for j, y in enumerate(ringe))


def _m_ges(ra, rb):
    return sum(_m(x, y) for x in ra for y in rb)


def tag(cjo=25.0):
    l_sp = _l_eigen([_ring(r) for r in SPULE_R], 0.15e-3)
    l_t = _l_eigen([_ring(r) for r in TAG_R], 0.05e-3)
    c_t = 1 / ((2 * np.pi * 15e6) ** 2 * l_t)                 # Tag-Resonanz 15 MHz (Annahme)
    print(f"L_Spule {l_sp*1e6:.2f} uH, L_Tag {l_t*1e6:.2f} uH, C_Tag {c_t*1e12:.0f} pF, Last 5 kOhm, Cjo {cjo:g} pF")
    fet = a.fet_modell(cjo)
    for z in (2e-3, 3e-3, 4e-3):
        k_eig = _m_ges([_ring(r) for r in SPULE_R], [_ring(r, 0, z) for r in TAG_R]) / np.sqrt(l_sp * l_t)
        k_nb = _m_ges([_ring(r) for r in SPULE_R], [_ring(r, 50e-3, z) for r in TAG_R]) / np.sqrt(l_sp * l_t)
        for c18, c20 in ((220, 0), (330, 47)):
            n = a.netz(5, "tran", fet, c18, c20)
            n += [f"LT1 t1 0 {l_t}", f"CT1 t1 0 {c_t:.3e}", "RT1 t1 0 5k", f"K1 LC5 LT1 {k_eig:.4f}",
                  f"LT2 t2 0 {l_t}", f"CT2 t2 0 {c_t:.3e}", "RT2 t2 0 5k",
                  f"K2 LC5 LT2 {k_nb:.5f}", f"K3 LC6 LT2 {k_eig:.4f}"]
            T, t0 = 60e-6, 57e-6
            st = ["option method=gear", f"tran 1n {T} 0 1n",
                  "let ptx=-(v(tx1i)*i(BTX1)+v(tx2i)*i(BTX2))/v(tvdd)",
                  f"meas tran itv avg ptx from={t0} to={T}", f"meas tran ion pp i(LC5) from={t0} to={T}",
                  f"meas tran ioff pp i(LC6) from={t0} to={T}",
                  f"meas tran vt1 pp v(t1) from={t0} to={T}", f"meas tran vt2 pp v(t2) from={t0} to={T}"]
            out = a.spice(n, st, f"tag_{z*1e3:.0f}_{c18}")
            r = {k.lower(): float(v) for k, v in re.findall(r"^(\w+)\s+=\s+([-\d.eE+]+)", out, re.M)}
            print(f"z={z*1e3:.0f} mm, {c18}p/{c20 or 'DNP'}: k={k_eig:.3f}, I_Spule {r['ion']*1e3:4.0f} mApp, "
                  f"I_TVDD {r['itv']*1e3:3.0f} mA | U_Tag eigen {r['vt1']:5.1f} Vpp, Nachbar {r['vt2']:4.2f} Vpp, "
                  f"Nachbarspule {r['ioff']*1e3:4.1f} mApp")


# ---------------------------------------------------------------- Umschalten
def schalt(a_kan=5, b_kan=6, ts=100e-6, T=400e-6):
    fet = a.fet_modell(25)
    n = []
    for z in a.netz(a_kan, "tran", fet, 220, 0):
        if z.startswith(f"VS{a_kan} "):
            z = f"VS{a_kan} sel{a_kan} 0 PWL(0 3.3 {ts} 3.3 {ts+20e-9} 0)"
        if z.startswith(f"VS{b_kan} "):
            z = f"VS{b_kan} sel{b_kan} 0 PWL(0 0 {ts} 0 {ts+20e-9} 3.3)"
        n.append(z)
    a.spice(n, ["option method=gear", f"tran 2n {T} 0 2n",
                f"wrdata schalt.dat i(LC{a_kan}) i(LC{b_kan}) v(g{a_kan})-v(s{a_kan}) v(g{b_kan})-v(s{b_kan})"],
            "schalt")
    d = np.loadtxt(os.path.join(a.OUT, "schalt.dat"))
    t, ia, ib, vga, vgb = d[:, 0], d[:, 1], d[:, 3], d[:, 5], d[:, 7]
    per = 1 / 13.56e6

    def huelle(x, t0):
        m = (t >= t0 - per) & (t < t0 + per)
        return (x[m].max() - x[m].min()) * 1e3
    end = huelle(ib, T - 2e-6)
    print(f"ANT_SEL{a_kan} -> 0, ANT_SEL{b_kan} -> 3,3 V bei t0; Endwert Spule {b_kan}: {end:.0f} mApp")
    for dt in (0, 10, 20, 30, 40, 50, 60, 80, 100, 200):
        t0 = ts + dt * 1e-6
        i = np.searchsorted(t, t0)
        print(f"t0+{dt:3d} us: I{a_kan} {huelle(ia, t0):4.0f}  I{b_kan} {huelle(ib, t0):4.0f} mApp "
              f"({huelle(ib, t0)/end*100:3.0f} %)  Vgs{a_kan} {vga[i]:4.2f} V  Vgs{b_kan} {vgb[i]:4.2f} V")


# ---------------------------------------------------------------- Modulkette
R_VBUS = 0.046   # Ohm, VBUS J4:6 -> J2:1, 4 mm Ring ~374 mm + 6 Vias (aus PCB, 35 um Cu)
R_VBUS_ALT = 0.237  # 0,8 mm Ring ~392 mm (bis 2026-12-03)
R_GND = 0.02     # Ohm, GND-Rueckweg ueber Flaechen (Schaetzung)
R_POGO = 0.04    # Ohm je Pogo-Kontakt (Annahme, Datenblatt pruefen)
R_PTC = 0.5      # Ohm, F1 (Annahme)


def _kette_nmax(r_hop, v0, v_min, alle=True, i_akt=0.175, i_ruhe=0.03):
    best = 0
    for n in range(1, 80):
        i = [i_akt] * n if alle else [i_ruhe] * (n - 1) + [i_akt]
        v = v0 - 2 * R_POGO * sum(i)                      # Einspeiseadapter
        for k in range(1, n):
            v -= r_hop * sum(i[k:])
        if v - R_PTC * i[-1] >= v_min:
            best = n
    return best


def kette():
    r_ist = R_VBUS + R_GND + 2 * R_POGO
    r_alt = R_VBUS_ALT + R_GND + 2 * R_POGO
    print(f"Widerstand je Modul (VBUS + GND + 2 Pogo): {r_ist:.2f} Ohm; Strom je Modul 175 mA aktiv / 30 mA Ruhe")
    print("max. Module bei 5,0 V Einspeisung an einem Ende (alle Felder an / nur eines an):")
    for v_min, reg in ((4.5, "AMS1117, Dropout ~1,2 V"), (3.55, "AP2114H (aktuell)")):
        for r, name in ((r_alt, "VBUS 0,8 mm (alt)"), (r_ist, "VBUS 4 mm (aktuell)")):
            print(f"  {reg:24s} {name:21s}: {_kette_nmax(r, 5.0, v_min):2d} / "
                  f"{_kette_nmax(r, 5.0, v_min, alle=False):2d}")


# ---------------------------------------------------------------- Auswertungen
def coss():
    cjos = (10, 20, 30, 40, 60)
    G = dict(zip(cjos, [{(x[0], x[1]): x for x in r} for r in _parallel([[ "raster", c] for c in cjos])]))
    print("Cjo  Coss(0V) | bestes C18/C20     I5  I12 mApp I_TVDD | 330p/47p: I5  I12")
    for c in cjos:
        ok = [x for x in G[c].values() if x[4] <= I_TVDD_MAX]
        b = max(ok, key=lambda x: min(x[2], x[3]))
        i = G[c][(330, 47)]
        print(f"{c:3d}p  {c*1.375:4.0f} pF  | {b[0]}p/{b[1] or 'DNP'}  {b[2]*1e3:7.0f} {b[3]*1e3:4.0f} {b[4]*1e3:6.0f} | "
              f"{i[2]*1e3:8.0f} {i[3]*1e3:4.0f}")
    robust = []
    for k in G[10]:
        v = [G[c][k] for c in cjos[:4]]
        if max(x[4] for x in v) <= I_TVDD_MAX:
            robust.append((min(min(x[2], x[3]) for x in v), k))
    print("robusteste Abstimmung fuer Cjo 10..40 pF:",
          ", ".join(f"{k[0]}p/{k[1] or 'DNP'} (min {m*1e3:.0f} mApp)" for m, k in sorted(robust, reverse=True)[:3]))


def mc(n=40):
    for v in ("alt", "neu"):
        R = _parallel([["mc", v, s] for s in range(1, n + 1)])
        i = sorted(r["ion"] * 1e3 for r in R)
        print(f"{v}: schwaechere Spule min/median/max {i[0]:.0f}/{i[len(i)//2]:.0f}/{i[-1]:.0f} mApp, "
              f"< 150 mApp: {sum(x < 150 for x in i)}/{n}, I_TVDD max {max(r['itv'] for r in R)*1e3:.0f} mA, "
              f"Vgs aus max {max(r['vgs'] for r in R):.2f} V")


if __name__ == "__main__":
    arg = sys.argv[1:]
    if arg and arg[0] == "_job":
        print(json.dumps(_job_raster(float(arg[2])) if arg[1] == "raster" else _job_mc(arg[2], arg[3])))
    elif arg and arg[0] == "coss":
        coss()
    elif arg and arg[0] == "mc":
        mc(int(arg[1]) if len(arg) > 1 else 40)
    elif arg and arg[0] == "schalt":
        schalt()
    elif arg and arg[0] == "kette":
        kette()
    elif arg and arg[0] == "tag":
        tag(float(arg[1]) if len(arg) > 1 else 25.0)
    else:
        print(__doc__)
