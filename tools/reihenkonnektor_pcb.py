"""Platine des Reihenkonnektors aus dem Schaltplan erzeugen (Umriss, Platzierung, Saeule +VS, GND-Flaechen).

Mit KiCads eigenem Python ausfuehren, waehrend die Platine NICHT im PCB-Editor offen ist:
  "C:/Program Files/KiCad/10.0/bin/python.exe" tools/reihenkonnektor_pcb.py
Danach die restlichen Signale mit Freerouting:
  "C:/Program Files/KiCad/10.0/bin/python.exe" tools/autoroute.py reihenkonnektor.kicad_pcb

ACHTUNG: startet immer von der leeren Ausgangsplatine und verwirft vorhandene Leiterbahnen.

Geometrie (gleiches Koordinatensystem wie das 4x4, Ansicht von F.Cu):
  * Hoehe wie das 4x4: y 30,3 ... 226,7 (196,4 mm), Gehaeuseraster 200 mm, Wand 1,6 mm + 0,2 mm Spiel
  * Breite B: links x 30,3, rechts x 30,3 + B
  * J1 (Reihe, Federn nach rechts) wie J2 am 4x4: Lochreihe 3,85 mm vor der rechten Kante, Pin 1 auf
    y 125,19 -> Kontaktflaeche 1,8 mm ueber der Kante = Aussenseite des Gehaeuses
  * J3 (Saeule oben, Zielkontakte nach oben) und J2 (Saeule unten, Federn nach unten): Lochreihe
    3,85 mm vor der Kante, J2 um 5 x 2,54 mm nach rechts versetzt -> J2-Pin k liegt ueber J3-Pin 7-k
    des naechsten Reihenkonnektors (gleiche Regel wie zwischen den Modulen)
  * Saeule +VS (9 V aus USB-C PD): zwei 2,5-mm-Bahnen auf F.Cu (zusammen 5 mm) von J3-Pin 2/3 zu J2-Pin 5/4
  * J4 (USB-C) zeigt nach links aus dem Gehaeuse, Vorderkante 1,3 mm ueber der Platinenkante
    (Gehaeusewand braucht dort eine Aussparung); Gruppe "USB-PD-Einspeisung" mit allen Teilen der Einspeisung

Nach dem Routen die Gruppe anlegen:
  "C:/Program Files/KiCad/10.0/bin/python.exe" tools/reihenkonnektor_pcb.py --gruppe
"""
import re
import subprocess
from pathlib import Path

import pcbnew

PRJ = Path(__file__).resolve().parent.parent
KICAD = Path("C:/Program Files/KiCad/10.0")
NAME = "reihenkonnektor"
PCB = PRJ / f"{NAME}.kicad_pcb"
NET = PRJ / f"output/{NAME}.net"
SYS_FP = KICAD / "share/kicad/footprints"
PRJ_FP = {"spielbrett": PRJ / "lib/spielbrett.pretty"}

X0, Y0, B, H = 30.3, 30.3, 36.0, 196.4
X1, Y1 = X0 + B, Y0 + H
EDGE_TO_PIN = 3.85
XS = X0 + 14.5                    # J3-Pin 1 (Saeule oben)
P = 2.54

POS = {
    "J3": (XS, Y0 + EDGE_TO_PIN, 90),
    "J2": (XS + 5 * P, Y1 - EDGE_TO_PIN, 270),
    "J1": (X1 - EDGE_TO_PIN, 125.19, 0),
    # Einspeisung USB-C PD links (Gruppe "USB-PD-Einspeisung"). J4 um 270 deg: Oeffnung nach links,
    # Vorderkante x 29,0 (1,3 mm ueber die Platinenkante, 0,5 mm hinter der Gehaeuse-Aussenseite),
    # Pads bei x 35,66: y 62,3 GND | 63,5 VBUS | 64,5 CC1 | 65,5 CC2 | 66,5 VBUS | 67,7 GND
    "J4": (X0 - 1.3 + 4.63, 65.0, 270),
    "U2": (42.0, 65.0, 90),        # CH224A: oben PG | CFG1 | VBUS | CC1 | CC2 (x 40..44), unten VDD | NC...
    "R5": (41.0, 59.4, 90),        # 6,8k CFG1 -> GND: 9 V anfordern
    "C9": (41.0, 70.4, 0),         # 1 uF am VHV-Pin
    "C10": (36.2, 71.5, 180),      # 10 uF VBUS_USB (USB erlaubt hoechstens 10 uF vor dem Schalter)
    "Q1": (40.0, 77.0, 270),       # AO4407A: oben S S S G, unten D D D D
    "R6": (33.0, 74.0, 0),
    "C11": (33.0, 76.0, 0),
    "R7": (33.0, 78.0, 0),
    "D1": (41.0, 85.0, 180),       # Kathode rechts zur Saeule
    "D2": (40.5, 92.0, 180),
    "C8": (40.0, 98.0, 180),
    # Wandler rechts der Saeule. U1 um 270 deg: oben VIN | SW | GND, unten FB | EN | VBST
    "U1": (58.5, 100.5, 270),
    "C1": (52.1, 98.413, 90),      # Eingangskondensatoren: Pad 1 (+VS) auf der Zuleitung y 99,36
    "C2": (54.17, 98.413, 90),
    "C3": (56.0, 100.138, 270),    # 100 nF unter der Zuleitung, direkt am VIN-Pin
    "C4": (61.7, 99.8, 90),        # Bootstrap: Pad 1 VBST unten, Pad 2 SW oben
    "L1": (58.5, 93.5, 90),        # Sumida 0530CDMCCDS: Pad 1 (SW) unten y 95,55, Pad 2 (VBUS) oben y 91,45
    "C5": (56.4, 88.6, 90),       # Ausgangskondensatoren: Pad 1 (VBUS) unten an der Sammelschiene
    "C6": (58.5, 88.6, 90),
    "C7": (60.6, 88.6, 90),
    "D3": (62.85, 88.2, 90),
    "R1": (52.3, 103.8, 270),
    "R2": (54.1, 103.8, 270),
    "R3": (61.2, 103.8, 0),
    "D6": (61.4, 84.0, 0),
    "R4": (64.5, 84.0, 0),
    # ESD an den Saeulensteckern
    "D4": (61.0, 212.0, 0),
    "D5": (61.0, 45.0, 0),
}
XV = XS + 2 * P                   # Mitte der rechten Saeulenbahn
# Vorverlegte Leistungspfade (gesperrt): Netz, Breite, Lage, Punkte ((x, y) oder (Ref, Pad))
VORVERLEGT = [
    # USB-C: beide VBUS-Pads -> senkrechte Schiene x 38 -> Querschiene ueber den Source-Pads von Q1
    ("VBUS_USB", 0.7, "F", [("J4", "B9"), (38.0, 63.5)]),
    ("VBUS_USB", 0.7, "F", [("J4", "A9"), (38.0, 66.5)]),
    ("VBUS_USB", 1.0, "F", [(38.0, 63.5), (38.0, 72.6)]),
    ("VBUS_USB", 1.0, "F", [(37.5, 72.6), (42.4, 72.6)]),
    ("VBUS_USB", 0.6, "F", [(39.365, 72.6), ("Q1", "3")]),
    ("VBUS_USB", 0.6, "F", [(40.635, 72.6), ("Q1", "2")]),
    ("VBUS_USB", 0.6, "F", [(41.905, 72.6), ("Q1", "1")]),
    # CC1/CC2: kurz nach rechts, Via, auf B.Cu unter der VBUS-Schiene durch, Via vor U2
    ("CC1", 0.3, "F", [("J4", "A5"), (36.95, 64.5)]),
    ("CC2", 0.3, "F", [("J4", "B5"), (36.95, 65.5)]),
    ("CC1", 0.3, "B", [(36.95, 64.5), (43.0, 64.5), (43.0, 60.6)]),
    ("CC2", 0.3, "B", [(36.95, 65.5), (44.0, 65.5), (44.0, 60.6)]),
    ("CC1", 0.3, "F", [(43.0, 60.6), ("U2", "7")]),
    ("CC2", 0.3, "F", [(44.0, 60.6), ("U2", "6")]),
    # Drain von Q1 -> D1 (Anode); D1/D2/C8 -> Saeule
    ("V_PD", 0.6, "F", [("Q1", "5"), (38.095, 81.0)]),
    ("V_PD", 0.6, "F", [("Q1", "6"), (39.365, 81.0)]),
    ("V_PD", 0.6, "F", [("Q1", "7"), (40.635, 81.0)]),
    ("V_PD", 0.6, "F", [("Q1", "8"), (41.905, 81.0)]),
    ("V_PD", 1.2, "F", [(41.905, 81.0), (37.6, 81.0)]),
    ("V_PD", 2.0, "F", [(37.6, 81.0), ("D1", "2")]),
    ("+VS", 2.0, "F", [("D1", "1"), (XV, 85.0)]),
    ("+VS", 1.0, "F", [("D2", "1"), (XV, 92.0)]),
    ("+VS", 1.0, "F", [("C8", "1"), (XV, 98.0)]),
    # Zuleitung Saeule -> C1/C2/C3 -> VIN
    ("+VS", 1.5, "F", [(XV, 99.363), ("C1", "1")]),
    ("+VS", 0.8, "F", [("C1", "1"), ("C2", "1"), ("C3", "1")]),
    ("+VS", 0.5, "F", [("C3", "1"), ("U1", "3")]),
    ("GND", 0.6, "F", [("C1", "2"), ("C2", "2")]),
    ("GND", 0.6, "F", [("C1", "2"), (52.1, 96.1)]),
    ("GND", 0.6, "F", [("C2", "2"), (54.17, 96.1)]),
    ("GND", 0.6, "F", [("C3", "2"), (56.0, 102.4)]),
    ("GND", 0.6, "F", [("U1", "1"), (60.45, 99.0)]),
    # SW: U1 -> L1, Abzweig zum Bootstrap-Kondensator
    ("SW", 0.6, "F", [("U1", "2"), (58.5, 97.6)]),
    ("SW", 1.5, "F", [(58.5, 97.6), ("L1", "1")]),
    ("SW", 0.5, "F", [(59.4, 95.55), (61.7, 95.55), ("C4", "2")]),
    ("BST", 0.4, "F", [("U1", "6"), (61.7, 101.637), ("C4", "1")]),
    # Ausgang: L1 -> Sammelschiene C5..C7 -> D3 -> J1 Pin 1
    ("VBUS", 2.0, "F", [("L1", "2"), (58.5, 89.55)]),
    ("VBUS", 1.0, "F", [("C5", "1"), ("C6", "1"), ("C7", "1"), (62.85, 89.55), ("D3", "1")]),
    ("VBUS", 1.5, "F", [("D3", "1"), (63.9, 90.9), (63.9, 123.0), ("J1", "1")]),
    ("GND", 0.6, "F", [("C5", "2"), (56.4, 86.3)]),
    ("GND", 0.6, "F", [("C6", "2"), (58.5, 86.3)]),
    ("GND", 0.6, "F", [("C7", "2"), (60.6, 86.3)]),
]
VIAS_SIG = [("CC1", 36.95, 64.5), ("CC2", 36.95, 65.5), ("CC1", 43.0, 60.6), ("CC2", 44.0, 60.6)]
VIAS = [(52.1, 96.1), (54.17, 96.1), (56.0, 102.4), (60.45, 99.0), (56.4, 86.3), (58.5, 86.3), (60.6, 86.3)]
STITCH = [(x, y) for x in (32.0, 64.8) for y in range(40, 215, 12)
          if not (x < 40 and 55 < y < 105) and not (x > 60 and 84 < y < 150)]


def mm(v):
    return pcbnew.FromMM(v)


def vec(x, y):
    return pcbnew.VECTOR2I(mm(x), mm(y))


def export_netlist():
    NET.parent.mkdir(exist_ok=True)
    subprocess.run([str(KICAD / "bin/kicad-cli.exe"), "sch", "export", "netlist", "--format", "kicadsexpr",
                    "-o", str(NET), str(PRJ / f"{NAME}.kicad_sch")], check=True, capture_output=True)
    s = NET.read_text(encoding="utf-8")
    comps = {}
    std = {"Footprint", "Datasheet", "Description", "Reference", "Value"}
    for m in re.finditer(r'\(comp\s+\(ref "([^"]+)"\)\s+\(value "([^"]*)"\)\s+\(footprint "([^"]*)"\)(.*?)\(tstamps "([^"]+)"\)', s, re.S):
        ref, val, fp, body, ts = m.groups()
        fields = {k: v for k, v in re.findall(r'\(field\s+\(name "([^"]+)"\)\s*"([^"]*)"\)', body) if k not in std}
        comps[ref] = {"value": val, "footprint": fp, "uuid": ts, "fields": fields}
    pins = {}
    sec = s[s.index("(nets"):]
    for m in re.finditer(r'\(net\s+\(code "\d+"\)\s+\(name "([^"]*)"\)(.*?)(?=\(net\s+\(code|\Z)', sec, re.S):
        for ref, pin in re.findall(r'\(ref "([^"]+)"\)\s*\(pin "([^"]+)"\)', m.group(2)):
            pins[(ref, pin)] = m.group(1)
    return comps, pins


def track(board, a, b, net, width, layer=pcbnew.F_Cu):
    t = pcbnew.PCB_TRACK(board)
    t.SetStart(vec(*a))
    t.SetEnd(vec(*b))
    t.SetLayer(layer)
    t.SetWidth(mm(width))
    t.SetNet(net)
    t.SetLocked(True)
    board.Add(t)


def via(board, x, y, net, d=0.8, drill=0.4):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(vec(x, y))
    v.SetWidth(mm(d))
    v.SetDrill(mm(drill))
    v.SetNet(net)
    v.SetLocked(True)
    board.Add(v)


def zone(board, layer, net, name):
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    z.SetNet(net)
    z.SetZoneName(name)
    z.SetLocalClearance(mm(0.3))
    z.SetMinThickness(mm(0.25))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THT_THERMAL)
    ol = z.Outline()
    ol.NewOutline()
    m = 0.4
    for x, y in [(X0 + m, Y0 + m), (X1 - m, Y0 + m), (X1 - m, Y1 - m), (X0 + m, Y1 - m)]:
        ol.Append(mm(x), mm(y))
    board.Add(z)


def main():
    for f in (PCB,):
        if f.with_name(f"~{f.name}.lck").exists():
            raise SystemExit(f"{f.name} ist in KiCad offen -- bitte schliessen")
    comps, pins = export_netlist()
    board = pcbnew.LoadBoard(str(Path(__file__).resolve().parent / "leere_platine.kicad_pcb"))
    nets = {}

    def net(name):
        if name not in nets:
            n = pcbnew.NETINFO_ITEM(board, name)
            board.Add(n)
            nets[name] = n
        return nets[name]

    fehlt = []
    for ref, c in sorted(comps.items()):
        nick, name = c["footprint"].split(":", 1)
        fp = pcbnew.FootprintLoad(str(PRJ_FP.get(nick, SYS_FP / f"{nick}.pretty")), name)
        if fp is None:
            fehlt.append(f"{ref}: {c['footprint']}")
            continue
        fp.SetFPID(pcbnew.LIB_ID(nick, name))
        fp.SetReference(ref)
        fp.SetValue(c["value"])
        fp.SetPath(pcbnew.KIID_PATH("/" + c["uuid"]))
        for k, v in c["fields"].items():
            fp.SetField(k, v)
            for fld in fp.GetFields():
                if fld.GetName() == k:
                    fld.SetVisible(False)
        if not ref.startswith("J"):
            fp.Value().SetVisible(False)
            fp.Reference().SetVisible(False)   # kleine Bauteile: nur ${REFERENCE} auf F.Fab
        board.Add(fp)
        for pad in fp.Pads():
            if (ref, pad.GetNumber()) in pins:
                pad.SetNet(net(pins[(ref, pad.GetNumber())]))
        x, y, rot = POS.get(ref, (X1 + 15, Y0 + 5 * len(fehlt), 0))
        if ref not in POS:
            fehlt.append(f"{ref}: keine Platzierung")
        fp.SetPosition(vec(x, y))
        fp.SetOrientationDegrees(rot)
        if ref == "J4":                                # Bezeichner ueber die Buchse (nicht auf den Umriss)
            fp.Reference().SetPosition(vec(33.4, 58.0))
            fp.Reference().SetTextAngleDegrees(0)

    ecken = [(X0, Y0), (X1, Y0), (X1, Y1), (X0, Y1)]
    for a, b in zip(ecken, ecken[1:] + ecken[:1]):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(vec(*a))
        s.SetEnd(vec(*b))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(mm(0.1))
        board.Add(s)

    # Saeule +VS: J3-Pin 2/3 (oben) -> J2-Pin 5/4 (unten), je 2,5 mm auf F.Cu
    v12 = net("+VS")
    ya, yb = POS["J3"][1], POS["J2"][1]
    for k in (1, 2):
        x = XS + k * P
        track(board, (x, ya), (x, yb), v12, 2.5)
    gnd = net("GND")
    for x, y in STITCH + VIAS:
        via(board, x, y, gnd)
    for n, x, y in VIAS_SIG:
        via(board, x, y, net(n), d=0.6, drill=0.3)

    def punkt(q):
        if isinstance(q[0], str):
            pad = next(pd for pd in board.FindFootprintByReference(q[0]).Pads() if pd.GetNumber() == q[1])
            return pcbnew.ToMM(pad.GetPosition().x), pcbnew.ToMM(pad.GetPosition().y)
        return q

    for name, w, lage, pts in VORVERLEGT:
        xy = [punkt(q) for q in pts]
        for a, b in zip(xy, xy[1:]):
            track(board, a, b, net(name), w, pcbnew.F_Cu if lage == "F" else pcbnew.B_Cu)
    zone(board, pcbnew.F_Cu, gnd, "GND_F")
    zone(board, pcbnew.B_Cu, gnd, "GND_B")

    board.BuildConnectivity()
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pro = PCB.with_suffix(".kicad_pro")
    bak = pro.read_bytes()
    pcbnew.SaveBoard(str(PCB), board)
    pro.write_bytes(bak)
    print(f"{PCB.name}: {len(board.GetFootprints())} Footprints, {len(nets)} Netze, {B:g} x {H:g} mm")
    for f in fehlt:
        print("WARNUNG", f)


GRUPPE = "USB-PD-Einspeisung"
GRUPPE_REFS = ("J4", "U2", "Q1", "R5", "R6", "R7", "C9", "C10", "C11", "D1")
GRUPPE_NETZE = ("VBUS_USB", "CC1", "CC2", "CFG1", "PG", "PD_GATE", "V_PD")


def gruppe():
    """Gruppe der optionalen USB-C-Einspeisung (Teile, ihre Leiterbahnen/Vias, Stichleitung D1 -> Saeule)."""
    if PCB.with_name(f"~{PCB.name}.lck").exists():
        raise SystemExit(f"{PCB.name} ist in KiCad offen -- bitte schliessen")
    board = pcbnew.LoadBoard(str(PCB))
    for g in list(board.Groups()):
        if g.GetName() in (GRUPPE, "DC-Einspeisung"):
            board.Remove(g)
    g = pcbnew.PCB_GROUP(board)
    g.SetName(GRUPPE)
    board.Add(g)
    for r in GRUPPE_REFS:
        g.AddItem(board.FindFootprintByReference(r))
    d1 = next(pd for pd in board.FindFootprintByReference("D1").Pads() if pd.GetNumber() == "1").GetPosition()
    n = 0
    for t in board.GetTracks():
        stich = t.GetNetname() == "+VS" and t.GetClass() == "PCB_TRACK" and d1 in (t.GetStart(), t.GetEnd())
        if t.GetNetname() in GRUPPE_NETZE or stich:
            g.AddItem(t)
            n += 1
    pro = PCB.with_suffix(".kicad_pro")
    bak = pro.read_bytes()
    pcbnew.SaveBoard(str(PCB), board)
    pro.write_bytes(bak)
    print(f"Gruppe {GRUPPE}: {len(GRUPPE_REFS)} Bauteile, {n} Leiterbahnen/Vias")


if __name__ == "__main__":
    import sys
    gruppe() if "--gruppe" in sys.argv else main()
