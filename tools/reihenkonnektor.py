"""Reihenkonnektor: Schaltplan, Projektdatei und USB-C-Footprint erzeugen.

  python tools/reihenkonnektor.py

Der Reihenkonnektor sitzt links neben jeder Modulreihe. Die Reihenkonnektoren stapeln sich zu
einer senkrechten Saeule (Master ganz unten). Jede Stufe
  * reicht die Saeulenspannung +VS (9 V aus USB-C PD, 4,5 ... 17 V zulaessig), GND und den RS485-Bus von unten (J2, Federn) nach oben (J3, Zielkontakte) weiter,
  * erzeugt mit U1 (TPS563200, 3 A) 5 V fuer ihre Reihe (VBUS an J1),
  * schickt den Bus von unten in die Reihe (RS485_A/B) und nimmt die Rueckleitung der Reihe
    (RS485_A_RET/B_RET) als Bus fuer die naechste Stufe nach oben,
  * kann optional ueber J4 (USB-C) einspeisen: U2 (CH224A) handelt per Power Delivery 9 V aus (R5 6,8k),
    Q1 (P-MOSFET) schaltet erst durch, wenn U2 ueber PG meldet, dass die 9 V anliegen (ein Netzteil ohne
    PD bleibt mit seinen 5 V von der Saeule getrennt). D1 (Schottky) entkoppelt die Buchse von der Saeule
    (Dioden-ODER, mehrere Netzteile arbeiten nie gegeneinander).
Leere Reihe: Endkappe direkt auf J1. Busabschluss oben: eigene Abschlusskappe auf J3.

Belegung der Saeule (Federseite J2, Pin k; Zielseite J3 Pin 7-k liegt auf gleicher Hoehe):
  1 GND, 2 RS485_A, 3 RS485_B, 4 +VS, 5 +VS, 6 GND
Die Lagen entsprechen J2 eines Moduls (1 VBUS, 2 A, 3 B, 4 B_RET, 5 A_RET, 6 GND): Setzt man
versehentlich ein Modul an einen Saeulenstecker, liegt GND auf seinem VBUS (Kurzschluss, PTC
bzw. Wandler begrenzen) und +VS nur auf den Rueckleitungen (SM712, 12 V Sperrspannung) --
nie +VS auf VBUS.

Schaltplan und Projekt muessen in KiCad geschlossen sein. Die Platine erzeugt danach
tools/reihenkonnektor_pcb.py (mit KiCads Python).
"""
import json
import re
import shutil
import uuid
from pathlib import Path

PRJ = Path(__file__).resolve().parent.parent
NAME = "reihenkonnektor"
SCH = PRJ / f"{NAME}.kicad_sch"
PRO = PRJ / f"{NAME}.kicad_pro"
SYMLIB = Path("C:/Program Files/KiCad/10.0/share/kicad/symbols")
LIBFP = PRJ / "lib/spielbrett.pretty"
USBC_SRC = Path(__file__).resolve().parent / "teile/TYPE-C-6P_C456012.kicad_mod"
USBC_STEP = Path(__file__).resolve().parent / "teile/TYPE-C-6P_C456012.step"

PH = ("spielbrett:HC-CX-PH254-1x6PW-4050B-E", "C56314391", "HC-CX-PH254-1x6PW-4050B-E")
FH = ("spielbrett:HC-CX-FH254-1x6PW-4040B-E", "C56314419", "HC-CX-FH254-1x6PW-4040B-E")
R0603, C0805, C0603 = "Resistor_SMD:R_0603_1608Metric", "Capacitor_SMD:C_0805_2012Metric", "Capacitor_SMD:C_0603_1608Metric"

# ref, lib_id, value, footprint, LCSC, MPN, (x, y) im Schaltplan, {Pin: Netz}
TEILE = [
    ("J1", "Connector_Generic:Conn_01x06", "Reihe_O_Feder", *PH, (60, 50),
     {"1": "VBUS", "2": "RS485_A", "3": "RS485_B", "4": "RS485_B_RET", "5": "RS485_A_RET", "6": "GND"}),
    ("J2", "Connector_Generic:Conn_01x06", "Saeule_U_Feder", *PH, (60, 90),
     {"1": "GND", "2": "RS485_A", "3": "RS485_B", "4": "+VS", "5": "+VS", "6": "GND"}),
    ("J3", "Connector_Generic:Conn_01x06", "Saeule_O_Ziel", *FH, (60, 130),
     {"1": "GND", "2": "+VS", "3": "+VS", "4": "RS485_B_RET", "5": "RS485_A_RET", "6": "GND"}),
    # Optionale Einspeisung USB-C PD (Gruppe "USB-PD-Einspeisung"): U2 handelt 9 V aus, Q1 schaltet erst
    # durch, wenn PG meldet, dass die 9 V anliegen; D1 entkoppelt von der Saeule (Dioden-ODER)
    ("J4", "Connector:USB_C_Receptacle_PowerOnly_6P", "USB-C_PD", "spielbrett:USB-C_6P_C456012", "C456012",
     "TYPE-C 6P", (60, 175), {"A9": "VBUS_USB", "B9": "VBUS_USB", "A12": "GND", "B12": "GND", "A5": "CC1",
                                 "B5": "CC2", "SH": "GND"}),
    ("U2", "Interface_USB:CH224K", "CH224A", "Package_SO:SSOP-10-1EP_3.9x4.9mm_P1mm_EP2.1x3.3mm", "C42459160",
     "CH224A", (110, 175), {"VDD": "VBUS_USB", "VBUS": "VBUS_USB", "CC1": "CC1", "CC2": "CC2", "CFG1": "CFG1",
                            "PG": "PG", "GND": "GND"}),
    ("R5", "Device:R", "6.8k", R0603, "C23212", "0603WAF6801T5E", (135, 185), {"1": "CFG1", "2": "GND"}),
    ("C9", "Device:C", "1uF_50V", C0603, "C15849", "CL10A105KB8NNNC", (90, 195), {"1": "VBUS_USB", "2": "GND"}),
    ("C10", "Device:C", "10uF_25V", C0805, "C15850", "CL21A106KAYNNNE", (100, 195), {"1": "VBUS_USB", "2": "GND"}),
    ("Q1", "Transistor_FET:FDS9435A", "AO4407A", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "C16072", "AO4407A",
     (175, 175), {"1": "VBUS_USB", "2": "VBUS_USB", "3": "VBUS_USB", "4": "PD_GATE",
                  "5": "V_PD", "6": "V_PD", "7": "V_PD", "8": "V_PD"}),
    ("R6", "Device:R", "100k", R0603, "C25803", "0603WAF1003T5E", (155, 195), {"1": "VBUS_USB", "2": "PD_GATE"}),
    ("C11", "Device:C", "10nF", C0603, "C57112", "0603B103K500NT", (145, 195), {"1": "VBUS_USB", "2": "PD_GATE"}),
    ("R7", "Device:R", "47k", R0603, "C25819", "0603WAF4702T5E", (165, 195), {"1": "PD_GATE", "2": "PG"}),
    ("D1", "Device:D_Schottky", "B540C", "Diode_SMD:D_SMC", "C72264", "B540C-13-F", (205, 175),
     {"1": "+VS", "2": "V_PD"}),
    ("D2", "Device:D_TVS", "SMAJ12A", "Diode_SMD:D_SMA", "C353488", "SMAJ12A", (235, 175),
     {"1": "+VS", "2": "GND"}),
    ("C8", "Device:C_Polarized", "47uF_25V", "Capacitor_SMD:CP_Elec_6.3x5.4", "C176679", "VES470M1ETR-0605",
     (255, 175), {"1": "+VS", "2": "GND"}),
    ("U1", "Regulator_Switching:TPS563200", "TPS563200", "Package_TO_SOT_SMD:SOT-23-6", "C97253",
     "TPS563200DDCR", (130, 60), {"VIN": "+VS", "GND": "GND", "SW": "SW", "VBST": "BST", "EN": "EN", "VFB": "FB"}),
    ("C1", "Device:C", "10uF_25V", C0805, "C15850", "CL21A106KAYNNNE", (100, 95), {"1": "+VS", "2": "GND"}),
    ("C2", "Device:C", "10uF_25V", C0805, "C15850", "CL21A106KAYNNNE", (112, 95), {"1": "+VS", "2": "GND"}),
    ("C3", "Device:C", "100nF", C0603, "C14663", "CC0603KRX7R9BB104", (124, 95), {"1": "+VS", "2": "GND"}),
    ("R3", "Device:R", "100k", R0603, "C25803", "0603WAF1003T5E", (136, 95), {"1": "+VS", "2": "EN"}),
    ("C4", "Device:C", "100nF", C0603, "C14663", "CC0603KRX7R9BB104", (170, 40), {"1": "BST", "2": "SW"}),
    ("L1", "Device:L", "3.3uH", "spielbrett:L_Sumida_0530CDMCCDS", "C2453587", "0530CDMCCDS-3R3MC",
     (185, 60), {"1": "SW", "2": "VBUS"}),
    ("R1", "Device:R", "56k", R0603, "C23206", "0603WAF5602T5E", (160, 95), {"1": "VBUS", "2": "FB"}),
    ("R2", "Device:R", "10k", R0603, "C25804", "0603WAF1002T5E", (172, 95), {"1": "FB", "2": "GND"}),
    ("C5", "Device:C", "22uF_25V", C0805, "C45783", "CL21A226MAQNNNE", (200, 95), {"1": "VBUS", "2": "GND"}),
    ("C6", "Device:C", "22uF_25V", C0805, "C45783", "CL21A226MAQNNNE", (212, 95), {"1": "VBUS", "2": "GND"}),
    ("C7", "Device:C", "22uF_25V", C0805, "C45783", "CL21A226MAQNNNE", (224, 95), {"1": "VBUS", "2": "GND"}),
    ("D3", "Device:D_TVS", "SMF5.0A", "Diode_SMD:D_SOD-123F", "C19077497", "SMF5.0A", (240, 95),
     {"1": "VBUS", "2": "GND"}),
    ("D6", "Device:LED", "LED_gruen", "LED_SMD:LED_0603_1608Metric", "C12624", "", (200, 130),
     {"1": "LED_K", "2": "VBUS"}),
    ("R4", "Device:R", "1k", R0603, "C21190", "0603WAF1001T5E", (220, 130), {"1": "LED_K", "2": "GND"}),
    ("D4", "Power_Protection:NUP2105L", "SM712", "Package_TO_SOT_SMD:SOT-23", "C521963", "SM712", (110, 130),
     {"1": "RS485_A", "2": "RS485_B", "3": "GND"}),
    ("D5", "Power_Protection:NUP2105L", "SM712", "Package_TO_SOT_SMD:SOT-23", "C521963", "SM712", (140, 130),
     {"1": "RS485_A_RET", "2": "RS485_B_RET", "3": "GND"}),
    ("#FLG01", "power:PWR_FLAG", "PWR_FLAG", "", "", "", (240, 135), {"1": "+VS"}),
    ("#FLG02", "power:PWR_FLAG", "PWR_FLAG", "", "", "", (260, 135), {"1": "GND"}),
    ("#FLG03", "power:PWR_FLAG", "PWR_FLAG", "", "", "", (80, 160), {"1": "VBUS_USB"}),
]


def block(s, start):
    """Ausdruck ab s[start] == '(' bis zur passenden Klammer."""
    d = 0
    for k in range(start, len(s)):
        if s[k] == "(":
            d += 1
        elif s[k] == ")":
            d -= 1
            if d == 0:
                return s[start:k + 1]
    raise ValueError("Klammer offen")


def lib_symbol(lib_id):
    lib, name = lib_id.split(":")
    s = (SYMLIB / f"{lib}.kicad_sym").read_text(encoding="utf-8")
    m = re.search(r'\n\t\(symbol "%s"\n' % re.escape(name), s)
    b = block(s, m.start() + 2)
    ext = re.search(r'^\(symbol "[^"]+"\s*\(extends "([^"]+)"\)', b)
    if ext:                                        # abgeleitetes Symbol flach machen
        base = ext.group(1)
        mb = re.search(r'\n\t\(symbol "%s"\n' % re.escape(base), s)
        bb = block(s, mb.start() + 2)
        bb = bb.replace(f'(symbol "{base}_', f'(symbol "{name}_')
        props = dict(re.findall(r'\(property "(Value|Description|Datasheet|ki_keywords)" "([^"]*)"', b))
        for k, v in props.items():
            bb = re.sub(r'(\(property "%s" )"[^"]*"' % k, lambda mm: f'{mm.group(1)}"{v}"', bb, count=1)
        b = bb
    b = re.sub(r'^\(symbol "[^"]+"', f'(symbol "{lib_id}"', b, count=1)
    return b


def pins(symtxt):
    out = {}
    for m in re.finditer(r"\(pin \w+ \w+", symtxt):
        p = block(symtxt, m.start())
        at = re.search(r"\(at ([\-\d.]+) ([\-\d.]+) (\d+)\)", p)
        name = re.search(r'\(name "([^"]*)"', p).group(1)
        num = re.search(r'\(number "([^"]*)"', p).group(1)
        out[num] = (float(at.group(1)), float(at.group(2)), int(at.group(3)), name)
    return out


def u():
    return str(uuid.uuid4())


def prop(name, val, x, y, hide=False):
    h = "\n\t\t\t(hide yes)" if hide else ""
    return (f'\t\t(property "{name}" "{val}"\n\t\t\t(at {x:g} {y:g} 0){h}\n\t\t\t(show_name no)\n'
            f'\t\t\t(do_not_autoplace no)\n\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size 1.27 1.27)\n'
            f'\t\t\t\t)\n\t\t\t)\n\t\t)\n')


def label(net, x, y, ang):
    """Globales Label am Pin-Ende (Netzname ohne Blattpfad, damit die Netzklassen-Muster greifen)."""
    just = {0: "left", 180: "right", 90: "left", 270: "right"}[ang]
    font = "\t\t\t(font\n\t\t\t\t(size 1.27 1.27)\n\t\t\t)\n"
    return (f'\t(global_label "{net}"\n\t\t(shape bidirectional)\n\t\t(at {x:g} {y:g} {ang})\n'
            f'\t\t(effects\n{font}\t\t\t(justify {just})\n\t\t)\n\t\t(uuid "{u()}")\n'
            f'\t\t(property "Intersheetrefs" "${{INTERSHEET_REFS}}"\n\t\t\t(at {x:g} {y:g} 0)\n\t\t\t(hide yes)\n'
            f'\t\t\t(show_name no)\n\t\t\t(do_not_autoplace no)\n\t\t\t(effects\n\t{font}\t\t\t)\n\t\t)\n\t)\n')


def schaltplan(root):
    libs, body = {}, []
    for ref, lib_id, val, fp, lcsc, mpn, (sx, sy), netze in TEILE:
        sx, sy = round(round(sx / 1.27) * 1.27, 2), round(round(sy / 1.27) * 1.27, 2)   # 50-mil-Raster
        if lib_id not in libs:
            libs[lib_id] = lib_symbol(lib_id)
        pn = pins(libs[lib_id])
        byname = {v[3]: k for k, v in pn.items()}
        power = ref.startswith("#")
        t = (f'\t(symbol\n\t\t(lib_id "{lib_id}")\n\t\t(at {sx:g} {sy:g} 0)\n\t\t(unit 1)\n\t\t(body_style 1)\n'
             f'\t\t(exclude_from_sim no)\n\t\t(in_bom {"no" if power else "yes"})\n\t\t(on_board {"no" if power else "yes"})\n'
             f'\t\t(in_pos_files {"no" if power else "yes"})\n\t\t(dnp no)\n\t\t(uuid "{uuid.uuid5(uuid.UUID(root), ref)}")\n')
        t += prop("Reference", ref, sx, sy - 12, hide=power)
        t += prop("Value", val, sx, sy + 14, hide=power)
        t += prop("Footprint", fp, sx, sy, hide=True)
        t += prop("Datasheet", "", sx, sy, hide=True)
        t += prop("Description", "", sx, sy, hide=True)
        if lcsc:
            t += prop("LCSC", lcsc, sx, sy, hide=True)
        if mpn:
            t += prop("MPN", mpn, sx, sy, hide=True)
        for num in pn:
            t += f'\t\t(pin "{num}"\n\t\t\t(uuid "{u()}")\n\t\t)\n'
        t += (f'\t\t(instances\n\t\t\t(project "{NAME}"\n\t\t\t\t(path "/{root}"\n\t\t\t\t\t(reference "{ref}")\n'
              f'\t\t\t\t\t(unit 1)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n\t)\n')
        body.append(t)
        belegt = set()
        for key, net in netze.items():
            num = key if key in pn else byname[key]
            belegt.add(num)
            px, py, ang, _ = pn[num]
            x, y = round(sx + px, 2), round(sy - py, 2)
            body.append(label(net, x, y, {0: 180, 180: 0, 90: 270, 270: 90}[ang]))
        for num, (px, py, ang, _) in pn.items():
            if num not in belegt:
                body.append(f'\t(no_connect\n\t\t(at {round(sx + px, 2):g} {round(sy - py, 2):g})\n\t\t(uuid "{u()}")\n\t)\n')
    head = (f'(kicad_sch\n\t(version 20260306)\n\t(generator "eeschema")\n\t(generator_version "10.0")\n'
            f'\t(uuid "{root}")\n\t(paper "A3")\n\t(title_block\n\t\t(title "Reihenkonnektor")\n'
            f'\t\t(date "2026-12-03")\n\t\t(rev "v0.1")\n'
            f'\t\t(comment 1 "Saeule +VS 9 V (J2 unten Federn, J3 oben Ziel), Buck auf 5 V 3 A fuer die Reihe (J1)")\n'
            f'\t\t(comment 2 "Optionale Einspeisung J4 USB-C PD 9 V (U2 CH224A, Q1 per PG) ueber D1 auf die Saeule")\n'
            f'\t\t(comment 3 "Erzeugt von tools/reihenkonnektor.py")\n\t)\n\t(lib_symbols\n')
    lib_txt = "".join("\t\t" + b.replace("\n", "\n\t\t") + "\n" for b in libs.values())
    tail = '\t(sheet_instances\n\t\t(path "/"\n\t\t\t(page "1")\n\t\t)\n\t)\n\t(embedded_fonts no)\n)\n'
    return head + lib_txt + "\t)\n" + "".join(body) + tail


def projekt(root):
    """Projektdatei: vorhandene behalten und nur Blatt/Netzklassen-Muster setzen (sonst Vorlage 4x4)."""
    vorhanden = PRO.exists()
    p = json.loads((PRO if vorhanden else PRJ / "spielbrett_4x4.kicad_pro").read_text(encoding="utf-8"))
    p["meta"]["filename"] = f"{NAME}.kicad_pro"
    p["schematic"]["top_level_sheets"] = [{"filename": f"{NAME}.kicad_sch", "name": NAME, "uuid": root}]
    p["sheets"] = [[root, "Root"]]
    ns = p["net_settings"]
    if not vorhanden:
        vers = next(c for c in ns["classes"] if c["name"] == "Versorgung")
        leistung = dict(vers, name="Leistung", track_width=1.5, priority=0)
        ns["classes"] = [c for c in ns["classes"] if c["name"] in ("Default", "RS485", "Versorgung")] + [leistung]
        p.pop("boards", None)
    ns["netclass_patterns"] = (
        [{"netclass": "Leistung", "pattern": n} for n in ("+VS", "V_PD", "VBUS", "SW")]
        + [{"netclass": "Versorgung", "pattern": "GND"}]
        + [{"netclass": "RS485", "pattern": n} for n in ("RS485_A", "RS485_B", "RS485_A_RET", "RS485_B_RET")])
    PRO.write_bytes((json.dumps(p, indent=2) + "\n").encode("utf-8"))    # LF wie KiCad


def usbc():
    """USB-C-Footprint (EasyEDA-Vorlage SHOU HAN TYPE-C 6P) mit Courtyard und 3D-Modell in die Projektbibliothek.

    Oeffnung zeigt nach +y (Vorderkante Koerper y 4,63), Pads hinten bei y -2,03."""
    s = USBC_SRC.read_text(encoding="utf-8")
    s = s.replace("easyeda2kicad:TYPE-C-SMD_TYPE-C-6P_1", "USB-C_6P_C456012")
    s = s.replace("value TYPE-C-SMD_TYPE-C-6P_1", "value USB-C_6P_C456012")
    s = s.replace("(pad 7 thru_hole", "(pad SH thru_hole")      # Schirm wie im Symbol (Pin SH)
    s = "".join(z for z in s.splitlines(keepends=True) if "F.SilkS" not in z or "fp_text" in z)   # Silk ragt sonst ueber die Kante
    s = re.sub(r'\(model "[^"]*"', '(model "${KIPRJMOD}/lib/3d/USB-C_6P_C456012.step"', s)
    # STEP-Koerper liegt 2 mm zu weit hinten: nach vorn schieben (per Rendering mit dem Umriss abgeglichen)
    s = s.replace("(offset (xyz 0.000 0.000 0.000))", "(offset (xyz 0 -2.0 0))")
    s = re.sub(r"\t\(fp_line [^\n]*F\.CrtYd[^\n]*\n", "", s)
    crt = "".join(f"\t(fp_line (start {a} {b}) (end {c} {d}) (layer F.CrtYd) (width 0.05))\n" for a, b, c, d in (
        (-4.95, -2.9, 4.95, -2.9), (4.95, -2.9, 4.95, 4.9), (4.95, 4.9, -4.95, 4.9), (-4.95, 4.9, -4.95, -2.9)))
    s = s.replace("\t(model", crt + "\t(model", 1)
    (LIBFP / "USB-C_6P_C456012.kicad_mod").write_text(s, encoding="utf-8")
    shutil.copyfile(USBC_STEP, PRJ / "lib/3d/USB-C_6P_C456012.step")


def main():
    for f in (SCH, PRO):
        lck = f.with_name(f"~{f.name}.lck")
        if lck.exists():
            raise SystemExit(f"{f.name} ist in KiCad offen ({lck.name}) -- bitte schliessen")
    root = re.search(r'\(uuid "([0-9a-f-]{36})"', SCH.read_text(encoding="utf-8")).group(1) if SCH.exists() else u()
    usbc()
    SCH.write_bytes(schaltplan(root).replace("\n", "\r\n").encode("utf-8"))
    projekt(root)
    print(f"{SCH.name}, {PRO.name}, lib/spielbrett.pretty/USB-C_6P_C456012.kicad_mod geschrieben")


if __name__ == "__main__":
    main()
