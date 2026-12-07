"""Master: Schaltplan, Projektdatei und eigene Footprints erzeugen.

  python tools/master.py

Der Master sitzt ganz unten an der Saeule der Reihenkonnektoren. Er
  * speist ueber J4 (USB-C) die Saeule: U2 (CH224A) handelt per Power Delivery 9 V aus (R5 6,8k),
    Q1 (P-MOSFET) schaltet erst durch, wenn PG meldet, dass die 9 V anliegen, D1 (Schottky) fuehrt
    sie als +VS nach oben (Dioden-ODER mit weiteren Einspeisungen an den Reihenkonnektoren). PD ist Pflicht.
  * erzeugt mit U1 (TPS563200) 3,3 V fuer U5 (ESP32-S3-MINI-1) und U3 (SP3485 RS485),
  * ist ein Ende des RS485-Busses: R8 120 Ohm Abschluss, R9/R10 390 Ohm Ruhepegel (fail-safe; mit dem
    zweiten Abschluss oben an der Saeule bleiben 0,24 V > 0,2 V Schwelle),
  * hat seitlich an der unteren Kante (Gehaeusewand) die Taster SW1 Reset, SW2 Boot, SW3 Koppeln und die
    Side-View-LEDs D5 (Status, gruen) und D6 (RGB, gemeinsame Anode), alle an 3,3 V gegen den GPIO
    (low = an),
  * J5: Programmierschnittstelle (nicht bestueckt): 3V3, GND, EN, IO0, TXD0, RXD0, USB D-, USB D+.

Stecker J1 oben (Zielkontakte) passt auf J2 (Federn) des untersten Reihenkonnektors; Belegung wie J3
eines Reihenkonnektors: 1 GND, 2 +VS, 3 +VS, 4 RS485_B, 5 RS485_A, 6 GND.

GPIO-Belegung (U5): IO0 BOOT, IO4 PAIR, IO5 LED_STAT, IO6 LED_R, IO7 LED_G, IO15 LED_B,
IO16 RS485_DE (DE und /RE gemeinsam, R11 haelt beim Start auf Empfang), IO17 RS485_TX, IO18 RS485_RX.

Schaltplan und Projekt muessen in KiCad geschlossen sein. Die Platine erzeugt danach
tools/master_pcb.py (mit KiCads Python).
"""
import json
import re
import shutil
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reihenkonnektor as rk  # noqa: E402  (Schaltplan-Bausteine wiederverwenden)

PRJ = Path(__file__).resolve().parent.parent
NAME = "master"
SCH = PRJ / f"{NAME}.kicad_sch"
PRO = PRJ / f"{NAME}.kicad_pro"
TEILE_DIR = Path(__file__).resolve().parent / "teile"
LIBFP = PRJ / "lib/spielbrett.pretty"
SYS_FP = Path("C:/Program Files/KiCad/10.0/share/kicad/footprints")

FH = ("spielbrett:HC-CX-FH254-1x6PW-4040B-E", "C56314419", "HC-CX-FH254-1x6PW-4040B-E")
R0603, C0805, C0603 = rk.R0603, rk.C0805, rk.C0603
SW = ("spielbrett:SW_Side_TC-S3601", "C49101620", "TC-S3601-3.5-260G-F0.6")


def r(ref, val, lcsc, mpn, xy, a, b):
    return (ref, "Device:R", val, R0603, lcsc, mpn, xy, {"1": a, "2": b})


def c(ref, val, fp, lcsc, mpn, xy, a, b):
    return (ref, "Device:C", val, fp, lcsc, mpn, xy, {"1": a, "2": b})


C10U = (C0805, "C15850", "CL21A106KAYNNNE")
C22U = (C0805, "C45783", "CL21A226MAQNNNE")
C100N = (C0603, "C14663", "CC0603KRX7R9BB104")
C1U = (C0603, "C15849", "CL10A105KB8NNNC")

# ref, lib_id, value, footprint, LCSC, MPN, (x, y) im Schaltplan, {Pin: Netz}
TEILE = [
    # Saeule
    ("J1", "Connector_Generic:Conn_01x06", "Saeule_O_Ziel", *FH, (40, 40),
     {"1": "GND", "2": "+VS", "3": "+VS", "4": "RS485_B", "5": "RS485_A", "6": "GND"}),
    # Einspeisung USB-C PD (wie Reihenkonnektor)
    ("J4", "Connector:USB_C_Receptacle_PowerOnly_6P", "USB-C_PD", "spielbrett:USB-C_6P_C456012", "C456012",
     "TYPE-C 6P", (40, 120), {"A9": "VBUS_USB", "B9": "VBUS_USB", "A12": "GND", "B12": "GND", "A5": "CC1",
                                 "B5": "CC2", "SH": "GND"}),
    ("U2", "Interface_USB:CH224K", "CH224A", "Package_SO:SSOP-10-1EP_3.9x4.9mm_P1mm_EP2.1x3.3mm", "C42459160",
     "CH224A", (95, 120), {"VDD": "VBUS_USB", "VBUS": "VBUS_USB", "CC1": "CC1", "CC2": "CC2", "CFG1": "CFG1",
                           "PG": "PG", "GND": "GND"}),
    r("R5", "6.8k", "C23212", "0603WAF6801T5E", (120, 130), "CFG1", "GND"),
    c("C9", "1uF_50V", *C1U, (75, 140), "VBUS_USB", "GND"),
    c("C10", "10uF_25V", *C10U, (85, 140), "VBUS_USB", "GND"),
    ("Q1", "Transistor_FET:FDS9435A", "AO4407A", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "C16072", "AO4407A",
     (160, 120), {"1": "VBUS_USB", "2": "VBUS_USB", "3": "VBUS_USB", "4": "PD_GATE",
                  "5": "V_PD", "6": "V_PD", "7": "V_PD", "8": "V_PD"}),
    r("R6", "100k", "C25803", "0603WAF1003T5E", (140, 140), "VBUS_USB", "PD_GATE"),
    c("C11", "10nF", C0603, "C1589", "CL10B103KB8NNNC", (130, 140), "VBUS_USB", "PD_GATE"),
    r("R7", "47k", "C25819", "0603WAF4702T5E", (150, 140), "PD_GATE", "PG"),
    ("D1", "Device:D_Schottky", "B540C", "Diode_SMD:D_SMC", "C72264", "B540C-13-F", (190, 120),
     {"1": "+VS", "2": "V_PD"}),
    ("D2", "Device:D_TVS", "SMAJ12A", "Diode_SMD:D_SMA", "C353488", "SMAJ12A", (215, 120),
     {"1": "+VS", "2": "GND"}),
    ("C8", "Device:C_Polarized", "47uF_25V", "Capacitor_SMD:CP_Elec_6.3x5.4", "C176679", "VES470M1ETR-0605",
     (235, 120), {"1": "+VS", "2": "GND"}),
    # Wandler +VS -> 3,3 V (VFB 0,768 V: 0,768 * (1 + 33k/10k) = 3,30 V)
    ("U1", "Regulator_Switching:TPS563200", "TPS563200", "Package_TO_SOT_SMD:SOT-23-6", "C97253",
     "TPS563200DDCR", (110, 195), {"VIN": "+VS", "GND": "GND", "SW": "SW", "VBST": "BST", "EN": "EN_BUCK",
                                    "VFB": "FB"}),
    c("C1", "10uF_25V", *C10U, (70, 225), "+VS", "GND"),
    c("C2", "10uF_25V", *C10U, (82, 225), "+VS", "GND"),
    c("C3", "100nF", *C100N, (94, 225), "+VS", "GND"),
    r("R3", "100k", "C25803", "0603WAF1003T5E", (75, 190), "+VS", "EN_BUCK"),
    c("C4", "100nF", *C100N, (150, 175), "BST", "SW"),
    ("L1", "Device:L", "3.3uH", "spielbrett:L_Sumida_0530CDMCCDS", "C2453587", "0530CDMCCDS-3R3MC",
     (165, 195), {"1": "SW", "2": "+3V3"}),
    r("R1", "33k", "C4216", "0603WAF3302T5E", (140, 225), "+3V3", "FB"),
    r("R2", "10k", "C25804", "0603WAF1002T5E", (152, 225), "FB", "GND"),
    c("C5", "22uF_25V", *C22U, (180, 225), "+3V3", "GND"),
    c("C6", "22uF_25V", *C22U, (192, 225), "+3V3", "GND"),
    # ESP32-S3
    ("U5", "RF_Module:ESP32-S3-MINI-1", "ESP32-S3-MINI-1-N8", "spielbrett:ESP32-S3-MINI-1", "C2913206",
     "ESP32-S3-MINI-1-N8", (300, 110),
     {"3": "+3V3", "45": "ESP_EN", "4": "BOOT", "8": "PAIR", "9": "LED_STAT", "10": "LED_R", "11": "LED_G",
      "19": "LED_B", "20": "RS485_DE", "21": "RS485_TX", "22": "RS485_RX", "23": "USB_DM", "24": "USB_DP",
      "39": "TXD0", "40": "RXD0",
      **{str(n): "GND" for n in (1, 2, 42, 43, *range(46, 66))}}),
    c("C12", "10uF_25V", *C10U, (250, 40), "+3V3", "GND"),
    c("C13", "100nF", *C100N, (262, 40), "+3V3", "GND"),
    r("R12", "10k", "C25804", "0603WAF1002T5E", (250, 190), "+3V3", "ESP_EN"),
    c("C14", "1uF", *C1U, (262, 190), "ESP_EN", "GND"),
    # RS485
    ("U3", "Interface_UART:SP3485EN", "SP3485EN", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "C8963",
     "SP3485EN-L/TR", (120, 45), {"1": "RS485_RX", "2": "RS485_DE", "3": "RS485_DE", "4": "RS485_TX",
                                  "5": "GND", "6": "RS485_A", "7": "RS485_B", "8": "+3V3"}),
    c("C15", "100nF", *C100N, (95, 75), "+3V3", "GND"),
    r("R11", "10k", "C25804", "0603WAF1002T5E", (85, 75), "RS485_DE", "GND"),
    r("R8", "120", "C22787", "0603WAF1200T5E", (165, 75), "RS485_A", "RS485_B"),
    r("R9", "390", "C23151", "0603WAF3900T5E", (175, 75), "+3V3", "RS485_A"),
    r("R10", "390", "C23151", "0603WAF3900T5E", (185, 75), "RS485_B", "GND"),
    ("D4", "Power_Protection:NUP2105L", "SM712", "Package_TO_SOT_SMD:SOT-23", "C521963", "SM712", (200, 45),
     {"1": "RS485_A", "2": "RS485_B", "3": "GND"}),
    # Bedienung und Anzeige (seitlich an der unteren Kante)
    ("SW1", "Switch:SW_Push", "Reset", *SW, (220, 250), {"1": "ESP_EN", "2": "GND"}),
    ("SW2", "Switch:SW_Push", "Boot", *SW, (245, 250), {"1": "BOOT", "2": "GND"}),
    ("SW3", "Switch:SW_Push", "Koppeln", *SW, (270, 250), {"1": "PAIR", "2": "GND"}),
    ("D5", "Device:LED", "Status_gruen", "spielbrett:LED_Side_TJ-S1706", "C273616", "TJ-S1706SW6TGLC2G-A5",
     (300, 210), {"1": "LED_STAT_K", "2": "+3V3"}),
    r("R13", "100", "C22775", "0603WAF1000T5E", (300, 230), "LED_STAT_K", "LED_STAT"),
    ("D6", "Device:LED_RAGB", "RGB_gem_Anode", "spielbrett:LED_RGB_Side_ZSRGB-3210C", "C7497249",
     "ZSRGB-3210C-15-C3", (345, 205), {"1": "LED_R_K", "2": "+3V3", "3": "LED_G_K", "4": "LED_B_K"}),
    r("R14", "220", "C22962", "0603WAF2200T5E", (335, 240), "LED_R_K", "LED_R"),
    r("R15", "100", "C22775", "0603WAF1000T5E", (347, 240), "LED_G_K", "LED_G"),
    r("R16", "100", "C22775", "0603WAF1000T5E", (359, 240), "LED_B_K", "LED_B"),
    # Programmierschnittstelle (nicht bestueckt)
    ("J5", "Connector_Generic:Conn_01x08", "Prog", "Connector_PinHeader_1.27mm:PinHeader_1x08_P1.27mm_Vertical",
     "", "", (390, 110), {"1": "+3V3", "2": "GND", "3": "ESP_EN", "4": "BOOT", "5": "TXD0", "6": "RXD0",
                          "7": "USB_DM", "8": "USB_DP"}),
    ("#FLG01", "power:PWR_FLAG", "PWR_FLAG", "", "", "", (240, 150), {"1": "+VS"}),
    ("#FLG02", "power:PWR_FLAG", "PWR_FLAG", "", "", "", (260, 150), {"1": "GND"}),
    ("#FLG03", "power:PWR_FLAG", "PWR_FLAG", "", "", "", (60, 160), {"1": "VBUS_USB"}),
    ("#FLG04", "power:PWR_FLAG", "PWR_FLAG", "", "", "", (210, 205), {"1": "+3V3"}),
]
DNP = {"J5"}


def footprints():
    """Seitliche Taster und Side-View-LEDs (EasyEDA-Vorlagen aus tools/teile) in die Projektbibliothek.

    Alle drei strahlen bzw. druecken nach -y (Ausrichtung des Footprints)."""
    teile = [
        ("SW-SMD_TC-S3601_C49101620", "SW_Side_TC-S3601", "SW-SMD_TC-S3601-3.5-260G-F0.6",
         [(-4.45, -2.5, 4.45, 2.2)]),
        ("LED-RGB_ZSRGB-3210C_C7497249", "LED_RGB_Side_ZSRGB-3210C", "LED-SMD_4P-L3.2-W1.5_ZSRGB-3210C-15-C3",
         None),
        ("LED-Side_TJ-S1706_C273616", "LED_Side_TJ-S1706", "LED-SMD_L1.7-W0.6-RD", None),
    ]
    for quelle, name, ee_name, crt in teile:
        s = (TEILE_DIR / f"{quelle}.kicad_mod").read_text(encoding="utf-8")
        s = s.replace(f"easyeda2kicad:{ee_name}", name).replace(f"value {ee_name}", f"value {name}")
        s = re.sub(r'\(model "[^"]*"', f'(model "${{KIPRJMOD}}/lib/3d/{name}.step"', s)
        s = "".join(z for z in s.splitlines(keepends=True) if "F.SilkS" not in z or "fp_text" in z)  # sitzen an der Kante
        if name.startswith("SW"):
            s = re.sub(r"\(pad [34] smd custom", '(pad "" smd custom', s)      # Halteboegel, ohne Netz
            s = s.replace('(pad "" thru_hole circle', '(pad "" np_thru_hole circle')   # Fixierstifte
        if crt:
            lines = "".join(f"\t(fp_line (start {a} {b}) (end {c_} {d}) (layer F.CrtYd) (width 0.05))\n"
                            for x0, y0, x1, y1 in crt
                            for a, b, c_, d in ((x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)))
            s = s.replace("\t(model", lines + "\t(model", 1)
        (LIBFP / f"{name}.kicad_mod").write_text(s, encoding="utf-8")
        shutil.copyfile(TEILE_DIR / f"{quelle}.step", PRJ / f"lib/3d/{name}.step")
    # ESP32-S3-MINI-1: KiCads Footprint (S2 und S3 sind pin- und massgleich) mit dem EasyEDA-3D-Modell;
    # dessen Ursprung liegt 2,55 mm weiter oben (Pin 1 bei y -5,95 statt -3,4)
    s = (SYS_FP / "RF_Module.pretty/ESP32-S2-MINI-1.kicad_mod").read_text(encoding="utf-8")
    s = s.replace('(footprint "ESP32-S2-MINI-1"', '(footprint "ESP32-S3-MINI-1"')
    s = re.sub(r'\(model "[^"]*"(.*?)\(offset\s*\(xyz [^)]*\)\s*\)',
               lambda m: f'(model "${{KIPRJMOD}}/lib/3d/ESP32-S3-MINI-1.step"{m.group(1)}(offset (xyz -0.02 -2.55 0))',
               s, count=1, flags=re.S)
    (LIBFP / "ESP32-S3-MINI-1.kicad_mod").write_text(s, encoding="utf-8")
    shutil.copyfile(TEILE_DIR / "ESP32-S3-MINI-1_C2913206.step", PRJ / "lib/3d/ESP32-S3-MINI-1.step")


def projekt(root):
    """Projektdatei: vorhandene behalten, sonst Vorlage Reihenkonnektor (Regeln, Netzklassen)."""
    vorhanden = PRO.exists()
    p = json.loads((PRO if vorhanden else PRJ / "reihenkonnektor.kicad_pro").read_text(encoding="utf-8"))
    p["meta"]["filename"] = f"{NAME}.kicad_pro"
    p["schematic"]["top_level_sheets"] = [{"filename": f"{NAME}.kicad_sch", "name": NAME, "uuid": root}]
    p["sheets"] = [[root, "Root"]]
    ns = p["net_settings"]
    if not vorhanden:
        for k in ("Leistung",):
            next(cl for cl in ns["classes"] if cl["name"] == k)["track_width"] = 0.8
        p.pop("boards", None)
    ns["netclass_patterns"] = (
        [{"netclass": "Leistung", "pattern": n} for n in ("+VS", "V_PD", "VBUS_USB")]
        + [{"netclass": "Versorgung", "pattern": n} for n in ("GND", "+3V3", "SW")]
        + [{"netclass": "RS485", "pattern": n} for n in ("RS485_A", "RS485_B")])
    PRO.write_bytes((json.dumps(p, indent=2) + "\n").encode("utf-8"))    # LF wie KiCad


def main():
    for f in (SCH, PRO):
        if f.with_name(f"~{f.name}.lck").exists():
            raise SystemExit(f"{f.name} ist in KiCad offen -- bitte schliessen")
    root = re.search(r'\(uuid "([0-9a-f-]{36})"', SCH.read_text(encoding="utf-8")).group(1) if SCH.exists() else str(uuid.uuid4())
    footprints()
    rk.NAME, rk.TEILE = NAME, TEILE
    s = rk.schaltplan(root)
    s = s.replace('(title "Reihenkonnektor")', '(title "Master")')
    s = re.sub(r'\(comment 1 "[^"]*"\)', '(comment 1 "ESP32-S3 Bruecke RS485 <-> WLAN (WebSocket), Saeulenfuss mit Einspeisung")', s)
    s = re.sub(r'\(comment 2 "[^"]*"\)', '(comment 2 "J4 USB-C PD 9 V (Pflicht) -> +VS in die Saeule, U1 3,3 V, RS485-Busende mit Abschluss")', s)
    s = s.replace("tools/reihenkonnektor.py", "tools/master.py")
    for ref in DNP:                                   # nicht bestuecken
        u = str(uuid.uuid5(uuid.UUID(root), ref))
        s = s.replace(f'(dnp no)\n\t\t(uuid "{u}")', f'(dnp yes)\n\t\t(uuid "{u}")')
    SCH.write_bytes(s.replace("\n", "\r\n").encode("utf-8"))
    projekt(root)
    print(f"{SCH.name}, {PRO.name}, Footprints SW_Side_TC-S3601 / LED_RGB_Side_ZSRGB-3210C / LED_Side_TJ-S1706 geschrieben")


if __name__ == "__main__":
    main()
