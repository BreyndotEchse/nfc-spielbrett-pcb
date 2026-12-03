"""ngspice-Simulation des Antennenpfads (spielbrett_4x4).

Modell: CLRC663-Treiber (Rechteck, TVDD, 2 Ohm) -> EMV-Filter L1/L2 + C16/C17
-> C18/C19 (seriell) / C20/C21 (parallel) -> R10/R11 -> ANT_P/ANT_N-Bus
-> 16 Kanaele (Busstueck + Spule 0,8 uH + 2x BSS138 back-to-back,
   C3xx 1 nF Gate-Source, R2xx 47k, R3xx 100k).

Benoetigt ngspice_con im PATH (z. B. choco install ngspice).
Ausgabedateien (.cir/.dat) landen in tools/sim/output/ (gitignored).

Aufrufe:
  python antenne_sim.py ant              Antennenseite (Kleinsignal), Spule 5/12
  python antenne_sim.py sweep            C18/C20-Raster je Konfiguration
  python antenne_sim.py tran [C18 C20]   Transient: Spulenstrom, SRC-Pumpen
Option --opt: optimistisches FET-Modell (Coss bei 0 V ~12 pF statt ~40 pF)
Option --tvdd5: TVDD 5 V (R5 statt R4), nur fuer tran
"""
import math
import os
import re
import subprocess
import sys

# Pfadlaenge Matching -> Spule in mm (aus spielbrett_4x4.kicad_pcb, Stand d9c5e58)
BUS = [124, 174, 224, 268, 74, 124, 140, 108, 94, 200, 252, 289, 142, 196, 242, 286]
L_PRO_MM = 0.4e-9      # Schleifeninduktivitaet ANT_P/ANT_N-Paar, geschaetzt
L_SPULE = 0.8e-6       # NFC_Coil_D30_N4
R_SPULE = 0.3
C_BUS = "34p"          # Paarkapazitaet ~0,04 pF/mm x ~860 mm

# BSS138 (R+O, LCSC C7420339) an LCSC-Werte angepasst: Ciss 60p, Coss 15p, Vth 1,2 V,
# RDS(on) 1,2 Ohm @ 4,5 V. Datenblatt nicht verifiziert.
FET_REAL = ("Vto=1.2 Kp=0.3 Rd=0.1 Rs=0.1 Rg=5 Lambda=0.01 Cgs=45p Cgdmax=15p "
            "Cgdmin=3p A=1 Cjo=40p Vj=0.7 M=0.5 Is=1e-11 N=1.05 Rb=0.1 BV=50")
FET_OPT = FET_REAL.replace("Cjo=40p", "Cjo=12p").replace("Cgdmax=15p", "Cgdmax=5p") \
                  .replace("Cgdmin=3p", "Cgdmin=1p")

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
E_C18 = [10, 15, 22, 33, 39, 47, 68, 100, 120, 150, 220, 330, 470]
E_C20 = [0.1, 10, 15, 22, 33, 39, 47, 68, 100, 120, 150, 220, 330, 470, 680, 1000]


def netz(sel, modus, fet=FET_REAL, c18=39, c20=120, bestueckt=None, rgs_fix=False,
         tvdd=3.3, rtx=2.0):
    """Netzliste. modus: 'tran' (Rechtecktreiber), 'ac' (Grundwelle), 'ant' (Z an ANT_P/N)."""
    bestueckt = bestueckt or range(1, 17)
    n = ["* antennenpfad spielbrett_4x4", f".model BSS138 VDMOS({fet})"]
    if modus == "tran":
        w = "sin(2*3.14159265*13.56e6*time)>0"
        n += [f"VT tvdd 0 {tvdd}",
              f"BTX1 tx1i 0 V = v(tvdd)*({w} ? 1 : 0)",
              f"BTX2 tx2i 0 V = v(tvdd)*({w} ? 0 : 1)"]
    elif modus == "ac":  # Grundwelle des Rechtecks: 4/pi * TVDD/2 je Seite, gegenphasig
        a = 4 / math.pi * tvdd / 2
        n += [f"VA1 tx1i 0 DC {tvdd/2} AC {a:.3f} 0", f"VA2 tx2i 0 DC {tvdd/2} AC {a:.3f} 180"]
    elif modus == "ant":
        n += ["IAC antn antp DC 0 AC 1"]
    if modus in ("tran", "ac"):
        n += [f"RO1 tx1i tx1 {rtx}", f"RO2 tx2i tx2 {rtx}", "L1 tx1 emcp 470n", "L2 tx2 emcn 470n"]
    n += ["C16 emcp 0 220p", "C17 emcn 0 220p",
          "RRXP emcp 0 3.2k", "RRXN emcn 0 3.2k",          # RX-Teiler R6/R7 bzw. R8/R9
          f"C18 emcp matchp {c18}p", f"C19 emcn matchn {c18}p"]
    if c20:
        n += [f"C20 matchp 0 {c20}p", f"C21 matchn 0 {c20}p"]
    if modus != "ant":
        n += ["R10 matchp antp 1", "R11 matchn antn 1"]
    else:  # ohne R10/R11 haetten matchp/matchn keinen DC-Pfad -> Arbeitspunkt singulaer
        n += ["RDC1 matchp 0 1g", "RDC2 matchn 0 1g"]
    n += ["R12 antp 0 100k", "R13 antn 0 100k", f"CBUS antp antn {C_BUS}"]
    for i in bestueckt:
        lb = BUS[i - 1] * L_PRO_MM / 2
        n += [f"LBP{i} antp p{i} {lb}", f"LBN{i} antn n{i} {lb}",
              f"LC{i} p{i} c{i} {L_SPULE}", f"RC{i} c{i} sw{i} {R_SPULE}",
              f"MA{i} sw{i} g{i} s{i} BSS138", f"MB{i} n{i} g{i} s{i} BSS138",
              f"C3{i} g{i} s{i} 1n", f"R3{i} s{i} 0 100k"]
        if i == sel:
            n += [f"VS{i} sel{i} 0 3.3", f"R2{i} sel{i} g{i} 47k"]
        elif not rgs_fix:
            n += [f"VS{i} sel{i} 0 0", f"R2{i} sel{i} g{i} 47k"]
        if rgs_fix:  # Huckepack-R parallel C3xx, nicht gewaehlte ANT_SEL hochohmig
            n += [f"RGS{i} g{i} s{i} 1meg"]
    return n


def spice(netzliste, steuerung, name):
    os.makedirs(OUT, exist_ok=True)
    f = os.path.join(OUT, name + ".cir")
    with open(f, "w") as fh:
        fh.write("\n".join(netzliste + [".control"] + steuerung + ["quit", ".endc", ".end"]) + "\n")
    r = subprocess.run(["ngspice_con", "-b", f], capture_output=True, text=True, cwd=OUT)
    return r.stdout + r.stderr


def lies(datei):
    zeilen = []
    for z in open(os.path.join(OUT, datei)):
        try:
            zeilen.append([float(x) for x in z.split()])
        except ValueError:
            pass
    return zeilen


def antennenseite(fet):
    """Z zwischen ANT_P/ANT_N (R10/R11 entfernt) bei 13,56 MHz und Nulldurchgaenge von Im(Z)."""
    for sel in (5, 12):
        for art, best in (("alle 16", None), ("nur diese", [sel])):
            tag = f"ant_{sel}_{'alle' if best is None else 'nur'}"
            spice(netz(sel, "ant", fet, bestueckt=best),
                  ["ac lin 1 13.56meg 13.56meg", f"wrdata {tag}.dat v(antp)-v(antn)",
                   "ac dec 400 1meg 60meg", f"wrdata {tag}_sw.dat v(antp)-v(antn)"], tag)
            z = complex(*lies(tag + ".dat")[0][1:3])
            sw = lies(tag + "_sw.dat")
            nst = [round(b[0] / 1e6, 2) for a, b in zip(sw, sw[1:]) if (a[2] > 0) != (b[2] > 0)]
            print(f"Spule {sel:2d}, {art:9s}: Z = {z.real:6.1f} {z.imag:+7.1f}j Ohm, "
                  f"Im(Z)=0 bei {nst[:3]} MHz")


def raster(sel, bestueckt, fet, tag):
    """AC-Raster ueber C18/C19 und C20/C21: Spulenstrom (Spitze) und TVDD-Strom."""
    st = ["set noprint", "foreach a " + " ".join(f"{x}p" for x in E_C18),
          " foreach b " + " ".join(f"{x}p" for x in E_C20),
          "  alter C18 $a", "  alter C19 $a", "  alter C20 $b", "  alter C21 $b",
          "  ac lin 1 13.56meg 13.56meg", f"  let ic=mag(i(LC{sel}))",
          "  let p=real(v(tx1i)*conj(-i(VA1))+v(tx2i)*conj(-i(VA2)))/2",
          "  echo RES $a $b $&ic $&p", "  destroy all", " end", "end"]
    out = spice(netz(sel, "ac", fet, bestueckt=bestueckt), st, "raster_" + tag)
    return {(a, b): (float(ic), float(p) / 3.3)
            for a, b, ic, p in re.findall(r"RES (\S+) (\S+) (\S+) (\S+)", out)}


def sweep(fet, i_max=0.15):
    for sel, best, tag in ((5, None, "alle5"), (12, None, "alle12"), (5, [5], "nur5")):
        r = raster(sel, best, fet, tag)
        ist = r[("39p", "120p")]
        ok = {k: v for k, v in r.items() if v[1] <= i_max}
        k = max(ok, key=lambda x: ok[x][0])
        print(f"{tag:7s} Ist 39p/120p: I_Spule {ist[0]*1e3:4.0f} mA, I_TVDD {ist[1]*1e3:4.0f} mA | "
              f"bestes {k[0]}/{k[1]} (I_TVDD<={i_max*1e3:.0f} mA): "
              f"{ok[k][0]*1e3:4.0f} mA, {ok[k][1]*1e3:4.0f} mA")


def fet_modell(cjo):
    """BSS138-Modell mit Body-Kapazitaet Cjo (pF bei 0 V); Cgd skaliert mit."""
    return re.sub(r"Cjo=\S+", f"Cjo={cjo}p", FET_REAL)         .replace("Cgdmax=15p", f"Cgdmax={cjo*0.375:.2f}p").replace("Cgdmin=3p", f"Cgdmin={cjo*0.075:.2f}p")


def transient(sel, fet, c18, c20, tvdd=3.3, rgs_fix=False, T=60e-6, leise=False, **kw):
    """Eingeschwungener Zustand (Gate-RC ~47 us): Messung ueber die letzten 3 us."""
    t0 = T - 3e-6
    aus = [i for i in (1, 6, 9, 12, 16) if i != sel]
    st = ["option method=gear", f"tran 1n {T} 0 1n",
          "let vd=v(antp)-v(antn)",
          "let ptx=-(v(tx1i)*i(BTX1)+v(tx2i)*i(BTX2))/v(tvdd)",
          f"meas tran itv avg ptx from={t0} to={T}",
          f"meas tran vant pp vd from={t0} to={T}",
          f"meas tran ion pp i(LC{sel}) from={t0} to={T}"]
    for i in aus:
        st += [f"let vgs{i}=v(g{i})-v(s{i})",
               f"meas tran ioff{i} pp i(LC{i}) from={t0} to={T}",
               f"meas tran msrc{i} avg v(s{i}) from={t0} to={T}",
               f"meas tran mvgs{i} max vgs{i} from={t0} to={T}"]
    out = spice(netz(sel, "tran", fet, c18, c20, tvdd=tvdd, rgs_fix=rgs_fix, **kw), st, f"tran_{sel}")
    r = {k.lower(): float(v) for k, v in re.findall(r"^(\w+)\s+=\s+([-\d.eE+]+)", out, re.M)}
    if leise:
        return r
    print(f"Spule {sel}, C18/19={c18}p, C20/21={c20}p, TVDD={tvdd} V: I_TVDD {r['itv']*1e3:.0f} mA, "
          f"V(ANT_P-ANT_N) {r['vant']:.1f} Vpp, I_Spule {r['ion']*1e3:.0f} mApp")
    for i in aus:
        print(f"  aus Spule {i:2d}: I {r[f'ioff{i}']*1e3:5.1f} mApp, V(SRC) {r[f'msrc{i}']:+.2f} V, "
              f"Vgs max {r[f'mvgs{i}']:+.2f} V")


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    fet = FET_OPT if "--opt" in sys.argv else FET_REAL
    tvdd = 5.0 if "--tvdd5" in sys.argv else 3.3
    cmd = a[0] if a else "ant"
    if cmd == "ant":
        antennenseite(fet)
    elif cmd == "sweep":
        sweep(fet)
    elif cmd == "tran":
        c18, c20 = (float(a[1]), float(a[2])) if len(a) == 3 else (39, 120)
        for s in (5, 12):
            transient(s, fet, c18, c20, tvdd=tvdd)
    else:
        print(__doc__)
