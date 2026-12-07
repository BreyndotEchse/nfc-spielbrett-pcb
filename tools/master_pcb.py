"""Platine des Masters aus dem Schaltplan erzeugen (Umriss, Platzierung, GND-Flaechen, Antennen-Sperrflaeche).

Mit KiCads eigenem Python ausfuehren, waehrend die Platine NICHT im PCB-Editor offen ist:
  "C:/Program Files/KiCad/10.0/bin/python.exe" tools/master_pcb.py
Danach die Signale mit Freerouting:
  "C:/Program Files/KiCad/10.0/bin/python.exe" tools/autoroute.py master.kicad_pcb

ACHTUNG: startet immer von der leeren Ausgangsplatine und verwirft vorhandene Leiterbahnen.

Geometrie (Koordinaten wie die Reihenkonnektor-Platine, Ansicht von F.Cu; der Master liegt direkt
unter dem untersten Reihenkonnektor, Gehaeuseraster: dessen Unterkante y 226,7 + 2 x 1,8 mm):
  * Umriss x 34,14 ... 100,14 (66 mm), y 230,3 ... 276,7 (46,4 mm -> Gehaeuse 50 mm hoch)
    linke Kante wie beim Reihenkonnektor, nach rechts breiter
  * J1 (Zielkontakte nach oben) an derselben Stelle wie J3 eines Reihenkonnektors: Lochreihe 3,85 mm
    unter der Oberkante, Pin 1 bei x 44,8 -> passt auf J2 (Federn) des Reihenkonnektors darueber
  * J4 (USB-C) zeigt nach links aus dem Gehaeuse wie beim Reihenkonnektor (Vorderkante 1,3 mm ueber der Kante)
  * U5 (ESP32-S3-MINI-1) mit der Antenne an der rechten Kante (0,55 mm innen); rechts davon Sperrflaeche
    ohne Kupfer ueber die ganze Hoehe (Espressif: kein Kupfer neben der Antenne)
  * Taster SW1-SW3 und Side-View-LEDs D5/D6 an der unteren Kante (Gehaeusewand braucht dort Durchbrueche
    bzw. Lichtfenster); Taster ragen 0,35 mm, LED-Linsen bis an die Kante
"""
import re
import subprocess
from pathlib import Path

import pcbnew

PRJ = Path(__file__).resolve().parent.parent
KICAD = Path("C:/Program Files/KiCad/10.0")
NAME = "master"
PCB = PRJ / f"{NAME}.kicad_pcb"
NET = PRJ / f"output/{NAME}.net"
SYS_FP = KICAD / "share/kicad/footprints"
PRJ_FP = {"spielbrett": PRJ / "lib/spielbrett.pretty"}

X0, Y0, B, H = 34.14, 230.3, 66.0, 46.4
X1, Y1 = X0 + B, Y0 + H
EDGE_TO_PIN = 3.85
UX, UY = X1 - 10.9, 253.5          # U5-Mitte: Modulende (Bestueckdruck y -10,35) 0,55 mm innerhalb der rechten Kante
ANT = X1 - (UX + 5.25)             # Antennenbereich des Moduls (lokal y -9,75 ... -5,25) bis zur Kante

POS = {
    "J1": (44.8, Y0 + EDGE_TO_PIN, 90),
    "J4": (X0 - 1.3 + 4.63, 263.0, 270),
    # Einspeisung: J4 -> U2 / Q1 -> D1 -> J1 (+VS nach oben in die Saeule)
    "C10": (44.0, 266.8, 0),
    "U2": (47.0, 256.0, 0),
    "R5": (52.6, 255.0, 90),
    "C9": (52.6, 258.2, 90),
    "Q1": (51.0, 247.0, 0),
    "R6": (44.5, 246.5, 90),
    "C11": (42.6, 246.5, 90),
    "R7": (46.4, 251.2, 0),
    "D1": (50.0, 239.6, 0),
    "C8": (39.6, 240.2, 0),
    "D2": (60.0, 240.0, 0),
    # Wandler 3,3 V
    "U1": (66.0, 253.0, 0),
    "C1": (61.5, 250.6, 90),
    "C2": (61.5, 254.6, 90),
    "C3": (63.6, 257.6, 0),
    "R3": (60.4, 259.4, 0),
    "C4": (69.4, 256.6, 90),
    "L1": (73.0, 252.0, 0),
    "R1": (65.0, 259.8, 0),
    "R2": (68.0, 259.8, 0),
    "C5": (77.2, 249.2, 90),
    "C6": (77.2, 253.4, 90),
    # RS485 rechts neben J1
    "D4": (67.4, 238.4, 90),
    "U3": (73.8, 240.4, 0),
    "R8": (78.9, 238.0, 90),
    "R9": (78.9, 241.6, 90),
    "R10": (67.6, 241.8, 0),
    "R11": (70.2, 245.2, 0),
    "C15": (74.6, 245.2, 0),
    # ESP32-S3
    "U5": (UX, UY, 270),
    "C12": (88.6, 243.6, 0),
    "C13": (92.0, 243.6, 0),
    "R12": (89.8, 263.6, 0),
    "C14": (93.0, 263.6, 0),
    "J5": (60.0, 267.0, 90),
    # untere Kante: Taster (druecken nach -y lokal -> um 180 deg nach unten), LEDs strahlen nach unten
    "SW3": (46.0, Y1 - 2.07, 180),
    "D5": (54.0, Y1 - 0.77, 180),
    "R13": (54.0, 272.4, 0),
    "D6": (60.6, Y1 - 1.45, 180),
    "R14": (58.4, 272.0, 90),
    "R15": (60.6, 272.0, 90),
    "R16": (62.8, 272.0, 90),
    "SW2": (72.0, Y1 - 2.07, 180),
    "SW1": (84.0, Y1 - 2.07, 180),
}
STITCH = [(36.0, 236.0), (36.0, 250.0), (64.0, 236.4), (81.6, 236.4), (79.0, 245.0), (58.0, 262.5),
          (79.0, 262.0), (70.6, 266.0), (79.0, 268.0), (40.0, 271.0), (66.0, 271.0), (93.5, 236.0)]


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
    for m in re.finditer(r'\(comp\s+\(ref "([^"]+)"\)\s+\(value "([^"]*)"\)\s+\(footprint "([^"]*)"\)(.*?)'
                         r'\(tstamps "([0-9a-f-]{36})"\)', s, re.S):
        ref, val, fp, body, ts = m.groups()
        fields = {k: v for k, v in re.findall(r'\(field\s+\(name "([^"]+)"\)\s*"([^"]*)"\)', body) if k not in std}
        dnp = bool(re.search(r'\(property\s+\(name "dnp"\)', body))
        comps[ref] = {"value": val, "footprint": fp, "uuid": ts, "fields": fields, "dnp": dnp}
    pins = {}
    sec = s[s.index("(nets"):]
    for m in re.finditer(r'\(net\s+\(code "\d+"\)\s+\(name "([^"]*)"\)(.*?)(?=\(net\s+\(code|\Z)', sec, re.S):
        for ref, pin in re.findall(r'\(ref "([^"]+)"\)\s*\(pin "([^"]+)"\)', m.group(2)):
            pins[(ref, pin)] = m.group(1)
    return comps, pins


def via(board, x, y, net, d=0.8, drill=0.4):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(vec(x, y))
    v.SetWidth(mm(d))
    v.SetDrill(mm(drill))
    v.SetNet(net)
    v.SetLocked(True)
    board.Add(v)


def rechteck(z, x0, y0, x1, y1):
    ol = z.Outline()
    ol.NewOutline()
    for x, y in [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]:
        ol.Append(mm(x), mm(y))


def zone(board, layer, net, name):
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    z.SetNet(net)
    z.SetZoneName(name)
    z.SetLocalClearance(mm(0.3))
    z.SetMinThickness(mm(0.25))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THT_THERMAL)
    m = 0.4
    rechteck(z, X0 + m, Y0 + m, X1 - m, Y1 - m)
    board.Add(z)


def sperrflaeche(board):
    """Kein Kupfer neben der Antenne: Streifen an der rechten Kante, beide Lagen."""
    z = pcbnew.ZONE(board)
    z.SetIsRuleArea(True)
    z.SetZoneName("Antenne_U5")
    ls = pcbnew.LSET()
    ls.AddLayer(pcbnew.F_Cu)
    ls.AddLayer(pcbnew.B_Cu)
    z.SetLayerSet(ls)
    z.SetDoNotAllowZoneFills(True)
    z.SetDoNotAllowTracks(True)
    z.SetDoNotAllowVias(True)
    z.SetDoNotAllowPads(False)
    z.SetDoNotAllowFootprints(False)
    rechteck(z, X1 - ANT, Y0, X1, Y1)
    board.Add(z)


def main():
    if PCB.with_name(f"~{PCB.name}.lck").exists():
        raise SystemExit(f"{PCB.name} ist in KiCad offen -- bitte schliessen")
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
        fp.SetDNP(c["dnp"])
        if c["dnp"]:
            fp.SetExcludedFromPosFiles(True)
        for k, v in c["fields"].items():
            fp.SetField(k, v)
            for fld in fp.GetFields():
                if fld.GetName() == k:
                    fld.SetVisible(False)
        if not ref.startswith(("J", "U5")):
            fp.Value().SetVisible(False)
            fp.Reference().SetVisible(False)   # kleine Bauteile: nur ${REFERENCE} auf F.Fab
        if ref in ("J1", "J5"):                         # GND-Pads sonst mit zu wenig Speichen
            fp.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
        board.Add(fp)
        for pad in fp.Pads():
            if (ref, pad.GetNumber()) in pins:
                pad.SetNet(net(pins[(ref, pad.GetNumber())]))
        x, y, rot = POS.get(ref, (X1 + 15, Y0 + 5 * len(fehlt), 0))
        if ref not in POS:
            fehlt.append(f"{ref}: keine Platzierung")
        fp.SetPosition(vec(x, y))
        fp.SetOrientationDegrees(rot)
        if ref == "J4":
            fp.Reference().SetPosition(vec(37.0, 256.5))
            fp.Reference().SetTextAngleDegrees(0)
        if ref in ("U5", "J1"):
            fp.Value().SetVisible(False)
            fp.Reference().SetVisible(False)

    ecken = [(X0, Y0), (X1, Y0), (X1, Y1), (X0, Y1)]
    for a, b in zip(ecken, ecken[1:] + ecken[:1]):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(vec(*a))
        s.SetEnd(vec(*b))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(mm(0.1))
        board.Add(s)

    gnd = net("GND")
    for x, y in STITCH:
        via(board, x, y, gnd)
    zone(board, pcbnew.F_Cu, gnd, "GND_F")
    zone(board, pcbnew.B_Cu, gnd, "GND_B")
    sperrflaeche(board)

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
