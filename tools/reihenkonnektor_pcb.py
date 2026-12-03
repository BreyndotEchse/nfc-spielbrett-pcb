"""Platine des Reihenkonnektors aus dem Schaltplan erzeugen (Umriss, Platzierung, 12-V-Saeule, GND-Flaechen).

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
  * 12-V-Saeule: zwei 2,5-mm-Bahnen auf F.Cu (zusammen 5 mm) von J3-Pin 2/3 zu J2-Pin 5/4
  * J4 (Hohlstecker) zeigt nach links aus dem Gehaeuse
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
    # Einspeisung links: Buchse buendig mit der Kante, Diode/TVS/Elko mit der Kathode zur Saeule
    "J4": (X0 + 10.8, 70.0, 0),
    "D1": (41.0, 82.0, 180),
    "D2": (40.5, 89.5, 180),
    "C8": (40.0, 96.5, 180),
    # Wandler rechts der Saeule. U1 um 270 deg: oben VIN | SW | GND, unten FB | EN | VBST
    "U1": (58.5, 100.5, 270),
    "C1": (52.1, 98.413, 90),      # Eingangskondensatoren: Pad 1 (12 V) auf der Zuleitung y 99,36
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
XV = XS + 2 * P                   # Mitte der rechten 12-V-Bahn
# Vorverlegte Leistungspfade (gesperrt): Netz, Breite, Lage, Punkte ((x, y) oder (Ref, Pad))
VORVERLEGT = [
    # Buchse -> D1 (Anode) rechts an Pad 3 der Buchse vorbei, D1/D2/C8 -> Saeule
    ("V12_JACK", 1.5, "F", [("J4", "1"), (44.7, 68.3), (44.7, 76.6), (37.6, 76.6), ("D1", "2")]),
    ("+12V", 2.0, "F", [("D1", "1"), (XV, 82.0)]),
    ("+12V", 1.0, "F", [("D2", "1"), (XV, 89.5)]),
    ("+12V", 1.0, "F", [("C8", "1"), (XV, 96.5)]),
    # Zuleitung Saeule -> C1/C2/C3 -> VIN
    ("+12V", 1.5, "F", [(XV, 99.363), ("C1", "1")]),
    ("+12V", 0.8, "F", [("C1", "1"), ("C2", "1"), ("C3", "1")]),
    ("+12V", 0.5, "F", [("C3", "1"), ("U1", "3")]),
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
VIAS = [(52.1, 96.1), (54.17, 96.1), (56.0, 102.4), (60.45, 99.0), (56.4, 86.3), (58.5, 86.3), (60.6, 86.3)]
STITCH = [(x, y) for x in (32.0, 64.8) for y in range(40, 215, 12)
          if not (x < 40 and 60 < y < 100) and not (x > 60 and 84 < y < 150)]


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
        if ref == "J4":                                # Bezeichner unter die Buchse (nicht auf den Umriss)
            fp.Reference().SetPosition(vec(x - 4, y + 6.3))

    ecken = [(X0, Y0), (X1, Y0), (X1, Y1), (X0, Y1)]
    for a, b in zip(ecken, ecken[1:] + ecken[:1]):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(vec(*a))
        s.SetEnd(vec(*b))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(mm(0.1))
        board.Add(s)

    # 12-V-Saeule: J3-Pin 2/3 (oben) -> J2-Pin 5/4 (unten), je 2,5 mm auf F.Cu
    v12 = net("+12V")
    ya, yb = POS["J3"][1], POS["J2"][1]
    for k in (1, 2):
        x = XS + k * P
        track(board, (x, ya), (x, yb), v12, 2.5)
    gnd = net("GND")
    for x, y in STITCH + VIAS:
        via(board, x, y, gnd)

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


if __name__ == "__main__":
    main()
