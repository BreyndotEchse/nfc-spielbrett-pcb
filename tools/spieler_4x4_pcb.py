"""Platine des Spielerbretts aus der 4x4-Platine erzeugen.

Mit KiCads eigenem Python ausfuehren, waehrend beide Platinen NICHT im PCB-Editor offen sind:
  "C:/Program Files/KiCad/10.0/bin/python.exe" tools/spieler_4x4_pcb.py
Danach die neuen Verbindungen mit Freerouting:
  "C:/Program Files/KiCad/10.0/bin/python.exe" tools/autoroute.py spieler_4x4.kicad_pcb

ACHTUNG: startet immer von spielbrett_4x4.kicad_pcb (nur gelesen) und verwirft das Routing der neuen Teile.

Was passiert (Koordinaten in KiCad-Ansicht von F.Cu; der Spieler sieht die Platine von B.Cu, links und
rechts sind fuer ihn vertauscht):
  * Spulen, Kanalschalter, CLRC663 und das vorhandene Routing bleiben und werden gesperrt (Freerouting
    laesst sie liegen). Footprints, Leiterbahnen und Vias der entfernten Teile/Netze werden geloescht
    (STM32, RS485, Pogo, SWD, VBUS; +5V wird neu verlegt, weil U4 jetzt an VSW haengt).
  * Umriss: links 14 mm (Manaleiste, Spielersicht rechts), oben 14 mm (Lebensleiste), rechts 22 mm
    Elektronikstreifen (Spielersicht links: USB-C, ESP32-C3 in der Ecke, Antenne ragt ueber die Kante, Versorgung, Taster,
    Akkupads). Unten unveraendert.
  * LEDs (SK6812MINI-E rueckwaerts bestueckt, Ausschnitt im Footprint), Kette D101-D136:
    D101-D110 Lebensleiste (KiCad rechts -> links = Spielersicht links -> rechts),
    D111-D120 Manaleiste (oben -> unten), D121-D136 Feld-LEDs in Schlangenlinie ab Feld unten links
    (KiCad), je Kachel 7 mm von der unteren und linken Kachelkante (KiCad) = Spielersicht unten rechts.
  * Addon-Anschluesse: J6 KiCad links (Spielersicht rechts), J7 oben, J8 unten; Lochreihe 3,9 mm von der Kante.
  * Kleinteile werden um ihre Zielposition herum an die erste freie Stelle gesetzt (keine Ueberlappung
    mit Bauteilen, Leiterbahnen, Vias, Ausschnitten).
"""
import math
import re
import subprocess
import sys
import uuid
from pathlib import Path

import pcbnew

PRJ = Path(__file__).resolve().parent.parent
KICAD = Path("C:/Program Files/KiCad/10.0")
QUELLE = PRJ / "spielbrett_4x4.kicad_pcb"
NAME = "spieler_4x4"
PCB = PRJ / f"{NAME}.kicad_pcb"
NET = PRJ / f"output/{NAME}.net"
SYS_FP = KICAD / "share/kicad/footprints"
PRJ_FP = {"spielbrett": PRJ / "lib/spielbrett.pretty"}

ALT = (30.25, 30.25, 226.75, 226.75)              # Umriss 4x4
X0, Y0, X1, Y1 = 16.25, 16.25, 243.35, 226.75     # neuer Umriss (rechts an der Antennengrenze von U19)
EDGE_TO_PIN = 3.9
LEISTE = 24.25                                     # LED-Mitte in den Leisten (8 mm von der Aussenkante)
TEILUNG = (ALT[2] - ALT[0]) / 10
ENTFERNEN = {"U2", "U3", "D1", "D2", "D3", "D4", "F1", "J2", "J4", "J5", "JP1", "R1", "R3", "C5", "C3", "C4", "C6"}
# vorhandene Teile, die einen neuen Platz bekommen (vom Nutzer gewaehlt): 3,3-V-Regler neben den CLRC663
VERSETZT = {"U4": (144.95, 130.55, -90), "C1": (142.65, 124.45, 90), "C2": (140.35, 133.3, 90)}
NEU_VERLEGEN = {"+5V"}
# U19 in der Ecke unten rechts (KiCad), Antennenbereich (lokal y -11 .. -5,6) ragt ueber die Kante X1 hinaus
UX, UY = X1 - 5.6, Y1 - 7.0

# feste Positionen (x, y, Drehung)
FEST = {
    "J1": (X1 - 3.65 + 1.3, 60.0, 90),            # Oeffnung nach +x, Vorderkante 1,3 mm ueber der Kante
    "U19": (UX, UY, -90),                          # Antenne nach +x
    "SW1": (X1 - 2.07, 152.0, -90),                # drueckt nach +x
    "J6": (X0 + EDGE_TO_PIN, 128.5 + 2 * 2.54, 180),
    "J7": (128.5 - 2 * 2.54, Y0 + EDGE_TO_PIN, 90),
    "J8": (110.5 + 2 * 2.54, Y1 - EDGE_TO_PIN, -90),
}
# Zielpositionen fuer die freie Platzierung (x, y, Drehung)
ZIEL = {
    "U9": (236, 26, 0), "C32": (240, 26, 90), "R40": (232, 24, 0), "Q5": (236, 33, 0), "R29": (240, 33, 90),
    "Q6": (236, 38, 0), "C31": (231, 30, 90),
    "U5": (236, 60, 0), "R14": (232, 56, 90), "R15": (232, 64, 90), "D5": (237, 67, 0), "C24": (232, 69, 90),
    "U6": (236, 79, 0), "R16": (231, 75, 90), "R17": (231, 79, 90), "R18": (231, 84, 90), "D6": (235, 86, 0),
    "C25": (241, 85, 90),
    "U7": (232, 92, 0), "R19": (236, 91, 90), "C26": (239, 91, 90), "R20": (242, 91, 90), "Q1": (238, 96, 0),
    "D7": (237, 101, 0), "Q2": (243, 102, 0), "R21": (231, 101, 90),
    "J9": (237, 108, 0), "J10": (237, 116, 0),
    # Umfeld U19 oberhalb des Moduls (3V3-Pin 3 liegt bei UX+2,4 / UY-5,9)
    "C33": (UX + 2.4, UY - 10.0, 0), "C34": (UX - 1.0, UY - 10.0, 0), "R31": (UX - 5.0, UY - 11.0, 90),
    "C35": (UX - 7.5, UY - 11.0, 90),
    "R32": (229, UY - 17, 90), "R33": (232, UY - 17, 90), "R34": (235, UY - 17, 90), "R35": (238, UY - 17, 90),
    "R36": (241, UY - 17, 90), "TP1": (230, UY - 22, 0), "TP2": (234, UY - 22, 0),
    "Q3": (237, 150, 0), "R22": (233, 151, 90), "D8": (237, 155, 0), "Q4": (233, 156, 0), "R23": (230, 156, 90),
    "R24": (241, 157, 90), "R25": (231, 162, 90), "R26": (234, 162, 90), "C27": (237, 162, 90),
    "U8": (236, 170, 0), "R27": (231, 167, 90), "R28": (231, 171, 90), "L3": (237.5, 179, 0),
    "C28": (231, 176, 90), "C29": (231, 181, 90), "C30": (231, 185, 90),
    # 74HC595 in den Luecken der Manaleiste, nahe den alten STM32-Stichleitungen
    "U12": (LEISTE, 167.8, 0), "U10": (LEISTE, 187.5, 0), "U11": (LEISTE, 207.2, 0),
    "C38": (18.6, 164.5, 90), "C36": (18.6, 184.2, 90), "C37": (18.6, 203.9, 90),
    "U16": (27, 128.5, 90), "U13": (27, 147, 90), "R37": (27, 151, 90), "C39": (27, 154, 90),
    "U17": (128.5, 27, 0), "U14": (147, 27, 0), "R38": (151, 27, 0), "C40": (154, 27, 0),
    "U18": (121.5, 214, 0), "U15": (127, 214, 0), "R39": (130, 209, 90), "C41": (124, 209, 90),
}


def mm(v):
    return pcbnew.FromMM(v)


def tomm(v):
    return pcbnew.ToMM(v)


def vec(x, y):
    return pcbnew.VECTOR2I(mm(x), mm(y))


def led_positionen():
    pos = {}
    for i in range(10):
        pos[f"D{101 + i}"] = (ALT[2] - TEILUNG / 2 - i * TEILUNG, LEISTE)           # Lebensleiste
        pos[f"D{111 + i}"] = (LEISTE, ALT[1] + TEILUNG / 2 + i * TEILUNG)           # Manaleiste
    k = 121
    for zeile, rueck in ((3, False), (2, True), (1, False), (0, True)):
        spalten = range(3, -1, -1) if rueck else range(4)
        for sp in spalten:
            cx, cy = 53.5 + 50 * sp, 53.5 + 50 * zeile
            pos[f"D{k}"] = (cx - 18, cy + 15)     # Spielersicht: 7 mm von rechts, 10 mm von unten
            k += 1
    return pos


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
        nobom = bool(re.search(r'\(property\s+\(name "exclude_from_bom"\)', body))
        comps[ref] = {"value": val, "footprint": fp, "uuid": ts, "fields": fields, "dnp": dnp, "nobom": nobom}
    pins = {}
    sec = s[s.index("(nets"):]
    for m in re.finditer(r'\(net\s+\(code "\d+"\)\s+\(name "([^"]*)"\)(.*?)(?=\(net\s+\(code|\Z)', sec, re.S):
        for ref, pin in re.findall(r'\(ref "([^"]+)"\)\s*\(pin "([^"]+)"\)', m.group(2)):
            pins[(ref, pin)] = m.group(1)
    return comps, pins


# ----------------------------------------------------------------------------- Geometrie fuer die Platzierung
def seg_rect_dist(ax, ay, bx, by, r):
    x0, y0, x1, y1 = r

    def inside(px, py):
        return x0 <= px <= x1 and y0 <= py <= y1

    if inside(ax, ay) or inside(bx, by):
        return 0.0

    def ps(px, py, qx, qy, sx, sy):
        dx, dy = sx - qx, sy - qy
        L = dx * dx + dy * dy
        t = 0 if L == 0 else max(0, min(1, ((px - qx) * dx + (py - qy) * dy) / L))
        return math.hypot(px - qx - t * dx, py - qy - t * dy)

    def cross(p1, p2, p3, p4):
        def o(a, b, c):
            return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        return (o(p1, p2, p3) * o(p1, p2, p4) < 0) and (o(p3, p4, p1) * o(p3, p4, p2) < 0)

    ecken = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    for e1, e2 in zip(ecken, ecken[1:] + ecken[:1]):
        if cross((ax, ay), (bx, by), e1, e2):
            return 0.0
    d = min(ps(cx, cy, ax, ay, bx, by) for cx, cy in ecken)
    d = min(d, ps(ax, ay, *e1, *e2) if False else d)
    for e1, e2 in zip(ecken, ecken[1:] + ecken[:1]):
        d = min(d, ps(ax, ay, *e1, *e2), ps(bx, by, *e1, *e2))
    return d


def rect_overlap(a, b, m=0.0):
    return not (a[2] + m <= b[0] or b[2] + m <= a[0] or a[3] + m <= b[1] or b[3] + m <= a[1])


def crt(fp):
    c = fp.GetCourtyard(pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd)
    bb = c.BBox() if c.OutlineCount() else fp.GetBoundingBox(False)
    return (tomm(bb.GetX()), tomm(bb.GetY()), tomm(bb.GetRight()), tomm(bb.GetBottom()))


class Hindernisse:
    def __init__(self, board):
        self.segs = []      # (ax, ay, bx, by, halbe_breite, lagen)
        for t in board.GetTracks():
            if t.GetClass() == "PCB_VIA":
                p = t.GetPosition()
                self.segs.append((tomm(p.x), tomm(p.y), tomm(p.x), tomm(p.y), tomm(t.GetWidth(pcbnew.F_Cu)) / 2, "FB"))
            else:
                lay = "F" if t.GetLayer() == pcbnew.F_Cu else "B"
                self.segs.append((tomm(t.GetStart().x), tomm(t.GetStart().y), tomm(t.GetEnd().x), tomm(t.GetEnd().y),
                                  tomm(t.GetWidth()) / 2, lay))
        self.rects = []     # (rect, ref, lagen)
        for f in board.GetFootprints():
            if re.match(r"L1\d\d$", f.GetReference()):        # Leiterbahnspule, Aussenradius 15 mm:
                p = f.GetPosition()                            # keine neuen Teile ueber oder unter der Spule
                self.segs.append((tomm(p.x), tomm(p.y), tomm(p.x), tomm(p.y), 15.6, "FB"))
                continue
            self.rects.append((crt(f), f.GetReference(), "B" if f.IsFlipped() else "F"))
            for p in f.Pads():
                bb = p.GetBoundingBox()
                lay = "FB" if p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH) else (
                    "B" if f.IsFlipped() else "F")
                self.segs.append((tomm(bb.GetX()), tomm(bb.GetY()), tomm(bb.GetRight()), tomm(bb.GetBottom()), 0, "R" + lay))

    def frei(self, r, lagen, ref, abstand=0.25):
        if r[0] < X0 + 0.4 or r[1] < Y0 + 0.4 or r[2] > X1 - 0.4 or r[3] > Y1 - 0.4:
            return False
        for rr, other, lay in self.rects:
            if other != ref and rect_overlap(r, rr, 0.1):
                return False
        for ax, ay, bx, by, hw, lay in self.segs:
            if lay.startswith("R"):
                if not set(lagen) & set(lay[1:]):
                    continue
                if rect_overlap(r, (ax, ay, bx, by), abstand):
                    return False
                continue
            if not set(lagen) & set(lay):
                continue
            if min(ax, bx) - hw - 3 > r[2] or max(ax, bx) + hw + 3 < r[0] or min(ay, by) - hw - 3 > r[3] or max(ay, by) + hw + 3 < r[1]:
                continue
            if seg_rect_dist(ax, ay, bx, by, r) < hw + abstand:
                return False
        return True

    def belegen(self, fp):
        self.rects.append((crt(fp), fp.GetReference(), "F"))
        for p in fp.Pads():
            bb = p.GetBoundingBox()
            self.segs.append((tomm(bb.GetX()), tomm(bb.GetY()), tomm(bb.GetRight()), tomm(bb.GetBottom()), 0,
                              "RFB" if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH else "RF"))


def lagen_von(fp, ref):
    if ref.startswith("D1") and fp.GetFPID().GetLibItemName().wx_str().startswith("LED_SK6812"):
        return "FB"      # Ausschnitt durch alle Lagen
    if any(p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH) for p in fp.Pads()):
        return "FB"
    return "F"


def setze(fp, hin, x, y, rot, suchen=True, radius=12.0, schritt=0.5):
    ref = fp.GetReference()
    lag = lagen_von(fp, ref)
    kandidaten = [(0.0, 0.0)]
    if suchen:
        r = schritt
        while r <= radius:
            n = max(8, int(2 * math.pi * r / schritt))
            kandidaten += [(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n)) for i in range(n)]
            r += schritt
    for dx, dy in kandidaten:
        fp.SetOrientationDegrees(rot)
        fp.SetPosition(vec(x + dx, y + dy))
        if hin.frei(crt(fp), lag, ref):
            hin.belegen(fp)
            return math.hypot(dx, dy)
    fp.SetPosition(vec(x, y))
    hin.belegen(fp)
    return None


def tote_enden_entfernen(board):
    """Stichleitungen mit offenem Ende (z. B. zum entfernten STM32) iterativ abbauen.
    Vias von Netzen mit Kupferflaeche (GND) bleiben stehen (Stitching), ihre Bahnen werden mit geprueft."""
    flaechen_netze = {z.GetNetname() for z in board.Zones() if not z.GetIsRuleArea()}   # deren Vias bleiben (Stitching)
    pads = {}
    for f in board.GetFootprints():
        for pd in f.Pads():
            pads.setdefault(pd.GetNetname(), []).append(pd)
    geloescht = {}
    while True:
        nach_netz = {}
        for t in board.GetTracks():
            if t.GetNetname():
                nach_netz.setdefault(t.GetNetname(), []).append(t)
        weg = []
        for n, items in nach_netz.items():
            vias = [t for t in items if t.GetClass() == "PCB_VIA"]
            bahnen = [t for t in items if t.GetClass() != "PCB_VIA"]

            def auf_bahn(pt, lay, ausser=None):
                for b in bahnen:
                    if b is ausser or b.GetLayer() != lay:
                        continue
                    if ausser is not None and {(b.GetStart().x, b.GetStart().y), (b.GetEnd().x, b.GetEnd().y)} == \
                            {(ausser.GetStart().x, ausser.GetStart().y), (ausser.GetEnd().x, ausser.GetEnd().y)}:
                        continue         # doppeltes Segment haelt sich nicht selbst am Leben
                    if ausser is not None:
                        anderes = ausser.GetEnd() if abstand(pt, ausser.GetStart()) < 10 else ausser.GetStart()
                        if min(abstand(anderes, b.GetStart()), abstand(anderes, b.GetEnd())) <= b.GetWidth() / 2 \
                                and abstand(pt, anderes) <= b.GetWidth():
                            continue     # Nachbar am anderen Ende: Mini-Segment haelt sich nicht selbst
                    d = seg_punkt(pt, b)
                    if d <= b.GetWidth() / 2 + 1000:
                        return True
                return False

            def angebunden(pt, lay, ausser):
                if any(pd.IsOnLayer(lay) and pd.HitTest(pt) for pd in pads.get(n, [])):
                    return True
                if any(abstand(pt, v.GetPosition()) <= v.GetWidth(pcbnew.F_Cu) / 2 for v in vias):
                    return True
                return auf_bahn(pt, lay, ausser)

            for b in bahnen:
                if any(abstand(b.GetStart(), v.GetPosition()) <= v.GetWidth(pcbnew.F_Cu) / 2
                       and abstand(b.GetEnd(), v.GetPosition()) <= v.GetWidth(pcbnew.F_Cu) / 2 for v in vias):
                    weg.append(b)            # Stummel komplett im Via (Ausfaecherung eines entfernten Pads)
                    continue
                laenge = abstand(b.GetStart(), b.GetEnd())
                if any(o is not b and o.GetLayer() == b.GetLayer() and abstand(o.GetStart(), o.GetEnd()) > laenge
                       and seg_punkt(b.GetStart(), o) <= o.GetWidth() / 2 and seg_punkt(b.GetEnd(), o) <= o.GetWidth() / 2
                       for o in bahnen):
                    weg.append(b)            # liegt komplett auf einem laengeren Segment: ueberfluessig
                    continue
                if not (angebunden(b.GetStart(), b.GetLayer(), b) and angebunden(b.GetEnd(), b.GetLayer(), b)):
                    weg.append(b)
            for v in vias:
                if n in flaechen_netze:
                    continue
                if any(pd.HitTest(v.GetPosition()) for pd in pads.get(n, [])):
                    continue
                r = v.GetWidth(pcbnew.F_Cu) / 2
                lagen = {b.GetLayer() for b in bahnen if seg_punkt(v.GetPosition(), b) <= r + b.GetWidth() / 2}
                if len(lagen) <= 1:      # nur eine Lage: Via verbindet nichts (Bahnen enden direkt aneinander)
                    weg.append(v)
        if not weg:
            return geloescht
        for t in weg:
            geloescht[t.GetNetname()] = geloescht.get(t.GetNetname(), 0) + 1
            board.Delete(t)


def abstand(a, b):
    return math.hypot(a.x - b.x, a.y - b.y)


def seg_punkt(p, b):
    a, e = b.GetStart(), b.GetEnd()
    dx, dy = e.x - a.x, e.y - a.y
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0.0, min(1.0, ((p.x - a.x) * dx + (p.y - a.y) * dy) / L))
    return math.hypot(p.x - a.x - t * dx, p.y - a.y - t * dy)


# ----------------------------------------------------------------------------- Aufbau
DRU = """(version 1)
(rule "SK6812MINI-E: Pads am eigenen Ausschnitt (JLC gefraeste Kante >= 0,2 mm)"
  (condition "A.memberOfFootprint('D1??')")
  (constraint edge_clearance (min 0.24mm)))
(rule "SOT-563 U8: Pad-Abstand 0,15 mm (JLC >= 0,1 mm)"
  (condition "A.memberOfFootprint('U8') && B.memberOfFootprint('U8')")
  (constraint clearance (min 0.15mm)))
"""


def thermovias(board, gnd):
    """2 x 3 GND-Vias 0,3/0,6 mm im Exposed Pad des TP4056 (Bibliotheks-ThermalVias haben 0,2 mm Bohrung)."""
    fp = board.FindFootprintByReference("U6")
    ep = next(p for p in fp.Pads() if p.GetNumber() == "9")
    c = ep.GetPosition()
    w = math.radians(fp.GetOrientationDegrees())
    for lx in (-0.6, 0.6):
        for ly in (-1.1, 0.0, 1.1):
            x = lx * math.cos(w) + ly * math.sin(w)
            y = -lx * math.sin(w) + ly * math.cos(w)
            v = pcbnew.PCB_VIA(board)
            v.SetPosition(pcbnew.VECTOR2I(c.x + mm(x), c.y + mm(y)))
            v.SetDrill(mm(0.3))
            v.SetWidth(pcbnew.F_Cu, mm(0.6))
            v.SetWidth(pcbnew.B_Cu, mm(0.6))
            v.SetNet(gnd)
            v.SetLocked(True)
            board.Add(v)
def rechteck(ol, x0, y0, x1, y1):
    ol.RemoveAllContours()
    ol.NewOutline()
    for x, y in [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]:
        ol.Append(mm(x), mm(y))



def main():
    for f in (QUELLE, PCB):
        if f.with_name(f"~{f.name}.lck").exists():
            raise SystemExit(f"{f.name} ist in KiCad offen -- bitte schliessen")
    comps, pins = export_netlist()
    board = pcbnew.LoadBoard(str(QUELLE))
    neue_netze = set(pins.values())

    # 1) Entfernte Teile, Leiterbahnen entfernter Netze, alte Sperrflaechen und Umriss weg
    for ref in sorted(ENTFERNEN):              # (Remove aus einer Python-Liste zerstoert die Track-Liste)
        board.Delete(board.FindFootprintByReference(ref))
    weg_netze = set()
    for t in list(board.GetTracks()):
        n = t.GetNetname()
        if n not in neue_netze or n in NEU_VERLEGEN:
            weg_netze.add(n)
            board.Delete(t)
    for z in list(board.Zones()):
        if z.GetIsRuleArea() and z.GetZoneName().startswith("Keine_Bahnen"):
            board.Delete(z)
    for d in list(board.GetDrawings()):
        if d.GetLayer() == pcbnew.Edge_Cuts:
            board.Delete(d)
    for ref, (x, y, rot) in VERSETZT.items():   # vor dem Aufraeumen: alte Anschlussbahnen werden zu toten Enden
        f = board.FindFootprintByReference(ref)
        f.SetOrientationDegrees(rot)
        f.SetPosition(vec(x, y))
    tot = tote_enden_entfernen(board)
    print("tote Stichleitungen entfernt:", ", ".join(f"{n} {k}" for n, k in sorted(tot.items())))
    # vorhandenes Routing sperren (Freerouting laesst es liegen)
    for t in board.GetTracks():
        t.SetLocked(True)
    print("geloeschte Netze:", ", ".join(sorted(weg_netze)))

    # 2) Umriss und GND-Flaechen
    ecken = [(X0, Y0), (X1, Y0), (X1, Y1), (X0, Y1)]
    for a, b in zip(ecken, ecken[1:] + ecken[:1]):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(vec(*a))
        s.SetEnd(vec(*b))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(mm(0.1))
        board.Add(s)
    for z in board.Zones():
        if not z.GetIsRuleArea() and z.GetNetname() == "GND":
            rechteck(z.Outline(), X0 + 0.3, Y0 + 0.3, X1 - 0.3, Y1 - 0.3)

    # 3) Netze anlegen, bestehende Pads pruefen
    nets = {n.GetNetname(): n for n in board.GetNetsByName().values()}

    def net(name):
        if name not in nets:
            n = pcbnew.NETINFO_ITEM(board, name)
            board.Add(n)
            nets[name] = n
        return nets[name]

    vorhanden = {f.GetReference(): f for f in board.GetFootprints()}
    abweichung = []
    for ref, f in vorhanden.items():
        for p in f.Pads():
            soll = pins.get((ref, p.GetNumber()))
            if soll and p.GetNetname() != soll:
                abweichung.append(f"{ref}.{p.GetNumber()} {p.GetNetname()} -> {soll}")
                p.SetNet(net(soll))

    # 4) Neue Footprints
    hin = Hindernisse(board)
    pos_led = led_positionen()
    fehlt, verschoben, feld_leds = [], [], []
    reihenfolge = (sorted(FEST) + sorted(r for r in comps if r in pos_led)
                   + sorted(r for r in comps if r.startswith("C4") and len(r) == 4)
                   + [r for r in ZIEL])
    reihenfolge += sorted(r for r in comps if r not in vorhanden and r not in reihenfolge)
    for ref in reihenfolge:
        if ref in vorhanden or ref not in comps:
            continue
        c = comps[ref]
        nick, name = c["footprint"].split(":", 1)
        fp = pcbnew.FootprintLoad(str(PRJ_FP.get(nick, SYS_FP / f"{nick}.pretty")), name)
        if fp is None:
            fehlt.append(f"{ref}: Footprint {c['footprint']} fehlt")
            continue
        fp.SetFPID(pcbnew.LIB_ID(nick, name))
        fp.SetReference(ref)
        fp.SetValue(c["value"])
        fp.SetPath(pcbnew.KIID_PATH("/" + c["uuid"]))
        fp.SetDNP(c["dnp"])
        fp.SetExcludedFromBOM(c["nobom"])
        if c["dnp"]:
            fp.SetExcludedFromPosFiles(True)
        for k, v in c["fields"].items():
            fp.SetField(k, v)
            for fld in fp.GetFields():
                if fld.GetName() == k:
                    fld.SetVisible(False)
        fp.Value().SetVisible(False)
        if not ref.startswith("J"):
            fp.Reference().SetVisible(False)
        board.Add(fp)
        for pad in fp.Pads():
            if (ref, pad.GetNumber()) in pins:
                pad.SetNet(net(pins[(ref, pad.GetNumber())]))
        if ref in FEST:
            setze(fp, hin, *FEST[ref], suchen=False)
        elif ref in pos_led:
            n = int(ref[1:])
            if n >= 121:                        # Feld-LEDs exakt, kollidierende Bahnen werden neu verlegt
                setze(fp, hin, *pos_led[ref], 0, suchen=False)
                feld_leds.append(fp)
            else:
                d = setze(fp, hin, *pos_led[ref], 90 if n >= 111 else 0, radius=3.0, schritt=0.25)
                if d is None or d > 0:
                    verschoben.append(f"{ref} {'kein Platz' if d is None else f'{d:.2f} mm'}")
        elif ref.startswith("C4") and f"D1{ref[2:]}" in pos_led:
            led = board.FindFootprintByReference(f"D1{ref[2:]}")
            lx, ly = tomm(led.GetPosition().x), tomm(led.GetPosition().y)
            d = setze(fp, hin, lx + 4.0, ly, 90, radius=5.0, schritt=0.25)
            if d is None:
                verschoben.append(f"{ref} kein Platz")
        elif ref in ZIEL:
            d = setze(fp, hin, *ZIEL[ref])
            if d is None:
                verschoben.append(f"{ref} kein Platz")
            elif d > 3:
                verschoben.append(f"{ref} {d:.1f} mm vom Ziel")
        else:
            fehlt.append(f"{ref}: keine Platzierung")
            setze(fp, hin, X1 + 10, Y0 + 3 * len(fehlt), 0, suchen=False)

    # Bahnen/Vias unter den Feld-LEDs (Ausschnitt durch alle Lagen) entfernen -> Freerouting verlegt neu
    weg = []
    for t in list(board.GetTracks()):
        hw = tomm(t.GetWidth(pcbnew.F_Cu) if t.GetClass() == "PCB_VIA" else t.GetWidth()) / 2
        a, b = t.GetStart(), t.GetEnd()
        for led in feld_leds:
            if seg_rect_dist(tomm(a.x), tomm(a.y), tomm(b.x), tomm(b.y), crt(led)) < hw + 0.25:
                weg.append(f"{led.GetReference()}:{t.GetNetname()}")
                board.Delete(t)
                break
    thermovias(board, net("GND"))
    board.BuildConnectivity()
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    PCB.with_suffix(".kicad_dru").write_text(DRU, encoding="utf-8", newline="\n")
    pro = PCB.with_suffix(".kicad_pro")
    bak = pro.read_bytes()
    pcbnew.SaveBoard(str(PCB), board)
    pro.write_bytes(bak)
    print(f"{PCB.name}: {len(board.GetFootprints())} Footprints, Umriss {X1 - X0:g} x {Y1 - Y0:g} mm")
    for a in abweichung:
        print("NETZ GEAENDERT", a)
    for v in verschoben:
        print("PLATZ", v)
    for w in sorted(set(weg)):
        print("BAHN ENTFERNT", w)
    for f in fehlt:
        print("WARNUNG", f)


if __name__ == "__main__":
    main()
