"""Spielerbrett 4x4: Schaltplan und Projektdatei aus dem 4x4-Spielbrett erzeugen.

  python tools/spieler_4x4.py

Das Spielerbrett (RPG-Modus, Ausruestung auf den Feldern) ist eine Kopie des 4x4-Bretts
(spielbrett_4x4.kicad_sch). Uebernommen werden CLRC663, Quarz, Anpassnetzwerk, Antennenbus,
die 16 Spulen mit ihren Kanalschaltern und der 3,3-V-Regler U4. Entfernt werden STM32 (U2),
RS485 (U3, D3, D4, R3, JP1), die Pogo-Stecker J2/J4, SWD (J5), die alte Einspeisung (F1, D2),
NRST-Kondensator C5 und die Status-LED (D1, R1). Neu dazu kommen:

  * Versorgung nur ueber USB-C (J1, mit Daten fuer den USB-JTAG des C3) und/oder Akku (1S LiPo
    an Loetpads J9): U6 TP4056 laedt mit 500 mA (R17 2,4k), U7 DW01A + Q1 8205A schuetzen den Akku,
    D7/Q2 schalten zwischen USB und Akku um (VSYS), Q3 schaltet VSYS -> VSW (Taster SW1 mit
    Selbsthaltung ueber Q4/PWR_HOLD, Abfrage ueber D8 BTN_SENSE).
  * U4 (AP2114H) macht aus VSW 3,3 V, U8 (TPS61023) 5 V fuer LEDs und Addons (abschaltbar, BOOST_EN).
  * U19 ESP32-C3-MINI-1 statt STM32; Verbindung zum Master per Funk (ESP-NOW).
  * U10-U12 74HC595 am SPI des CLRC663 fuer ANT_SEL1-16 und Schaltausgaenge (RC_PDOWN, BOOST_EN,
    LED_EN, PORT1-3_EN). Beim Einschalten sind die Ausgaenge zufaellig, das ist harmlos: der
    CLRC663 sendet erst nach der Konfiguration, die Anschluesse sind strombegrenzt.
  * 36 SK6812MINI-E (D101-D136, rueckwaerts bestueckt, leuchten durch die Platine), eine Kette:
    16 Feld-LEDs, 10 Lebensleiste, 10 Manaleiste. U9 hebt die Daten auf 5 V.
  * Drei Addon-Anschluesse J6-J8 (HC-CX 5-polig, Zielkontakte): 1 GND, 2 SDA, 3 SCL, 4 INT,
    5 +5 V ueber U13-U15 (SY6280, 0,5 A Strombegrenzung, einzeln schaltbar), ESD U16-U18.

GPIO (U19): IO0 VBAT_ADC, IO1 BTN_SENSE, IO2 SPI_NSS, IO3 PWR_HOLD, IO4 I2C_SDA, IO5 RC_IRQ,
IO6 SPI_SCK, IO7 SPI_MOSI, IO8 I2C_SCL, IO9 ADDON_INT, IO10 SPI_MISO, IO18/19 USB D-/D+,
IO20 (RXD0) LED_DATA, IO21 (TXD0) SR_LATCH.

Schaltplan und Projekt muessen in KiCad geschlossen sein. Quelle spielbrett_4x4.kicad_sch wird nur gelesen.
"""
import json
import math
import re
import shutil
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reihenkonnektor as rk  # noqa: E402

PRJ = Path(__file__).resolve().parent.parent
SRC = PRJ / "spielbrett_4x4.kicad_sch"
SRC_PRO = PRJ / "spielbrett_4x4.kicad_pro"
NAME = "spieler_4x4"
SCH = PRJ / f"{NAME}.kicad_sch"
PRO = PRJ / f"{NAME}.kicad_pro"
TEILE_DIR = Path(__file__).resolve().parent / "teile"
LIBFP = PRJ / "lib/spielbrett.pretty"
PRJ_SYM = PRJ / "lib/spielbrett.kicad_sym"

ENTFERNEN = {"U2", "U3", "D1", "D2", "D3", "D4", "F1", "J2", "J4", "J5", "JP1", "R1", "R3", "C5", "C3", "C4", "C6",
             "#PWR067"}                    # PWR_FLAG auf +5V: kuenftig treibt U8
LABELS_WEG = {"VBUS"}                         # Netze, die es nicht mehr gibt
# +5V-Symbole am Eingang von U4/C1: kuenftig VSW (geschaltete Akku-/USB-Spannung)
NACH_VSW = {"#PWR005", "#PWR006"}

R0603, C0805, C0603 = rk.R0603, rk.C0805, rk.C0603
C10U = (C0805, "C15850", "CL21A106KAYNNNE")
C22U = (C0805, "C45783", "CL21A226MAQNNNE")
C100N = (C0603, "C14663", "CC0603KRX7R9BB104")
C1U = (C0603, "C15849", "CL10A105KB8NNNC")
RES = {"0": ("C21189", "0603WAF0000T5E"), "33": ("C23140", "0603WAF330JT5E"), "100": ("C22775", "0603WAF1000T5E"),
       "1k": ("C21190", "0603WAF1001T5E"), "2.4k": ("C22940", "0603WAF2401T5E"), "4.7k": ("C23162", "0603WAF4701T5E"),
       "5.1k": ("C23186", "0603WAF5101T5E"), "10k": ("C25804", "0603WAF1002T5E"), "13k": ("C22797", "0603WAF1302T5E"),
       "100k": ("C25803", "0603WAF1003T5E"), "750k": ("C23240", "0603WAF7503T5E")}
SW = ("spielbrett:SW_Side_TC-S3601", "C49101620", "TC-S3601-3.5-260G-F0.6")
PORT = ("spielbrett:HC-CX-FH254-1x5PW-4040B-E", "C56314418", "HC-CX-FH254-1x5PW-4040B-E")
P_FET = ("Transistor_FET:AO3401A", "AO3401A", "Package_TO_SOT_SMD:SOT-23", "C15127", "AO3401A")
N_FET = ("Transistor_FET:2N7002", "2N7002", "Package_TO_SOT_SMD:SOT-23", "C8545", "2N7002")
FET_PINS = ("G", "S", "D")


def r(ref, val, xy, a, b):
    return (ref, "Device:R", val.replace("0", "0R") if val == "0" else val, R0603, *RES[val], xy, {"1": a, "2": b})


def c(ref, val, spec, xy, a, b):
    return (ref, "Device:C", val, *spec, xy, {"1": a, "2": b})


def fet(ref, art, xy, g, s, d):
    lib, val, fp, lcsc, mpn = art
    return (ref, lib, val, fp, lcsc, mpn, xy, {"1": g, "2": s, "3": d})


def raster(n, x0=40, y0=410, dx=44, dy=42, spalten=16):
    return (x0 + (n % spalten) * dx, y0 + (n // spalten) * dy)


TEILE = []


def neu(*t):
    TEILE.append(t)


def teile():
    k = iter(range(200))
    p = lambda: raster(next(k))  # noqa: E731
    # USB-C mit Daten, ESD, Laden, Akkuschutz
    neu("J1", "Connector:USB_C_Receptacle_USB2.0_16P", "USB-C", "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12",
        "C165948", "TYPE-C-31-M-12", p(),
        {**{n: "VUSB" for n in ("A4", "A9", "B4", "B9")}, **{n: "GND" for n in ("A1", "A12", "B1", "B12", "SH")},
         "A5": "CC1", "B5": "CC2", "A6": "USB_DP", "B6": "USB_DP", "A7": "USB_DN", "B7": "USB_DN"})
    neu(*r("R14", "5.1k", p(), "CC1", "GND"))
    neu(*r("R15", "5.1k", p(), "CC2", "GND"))
    neu("U5", "Power_Protection:USBLC6-2SC6", "USBLC6-2SC6", "Package_TO_SOT_SMD:SOT-23-6", "C7519", "USBLC6-2SC6",
        p(), {"1": "USB_DP", "6": "USB_DP", "3": "USB_DN", "4": "USB_DN", "2": "GND", "5": "VUSB"})
    neu("D5", "Device:D_TVS", "SMF5.0A", "Diode_SMD:D_SOD-123F", "C19077497", "SMF5.0A", p(), {"1": "VUSB", "2": "GND"})
    neu(*c("C24", "10uF", C10U, p(), "VUSB", "GND"))
    neu("U6", "Battery_Management:TP4056-42-ESOP8", "TP4056", "Package_SO:SOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.41x3.3mm",
        "C16581", "TP4056-42-ESOP8", p(),
        {"1": "TEMP", "2": "PROG", "3": "GND", "4": "VUSB", "5": "VBAT", "7": "CHRG_LED", "8": "VUSB", "9": "GND"})
    neu(*r("R16", "0", p(), "TEMP", "GND"))                 # NTC-Funktion aus (statt R16 ggf. NTC-Teiler)
    neu(*r("R17", "2.4k", p(), "PROG", "GND"))              # 1200 V / 2,4k = 500 mA Ladestrom
    neu("D6", "Device:LED", "LED_rot", "LED_SMD:LED_0603_1608Metric", "C2286", "KT-0603R", p(),
        {"1": "CHRG_LED", "2": "CHRG_A"})
    neu(*r("R18", "1k", p(), "VUSB", "CHRG_A"))
    neu(*c("C25", "10uF", C10U, p(), "VBAT", "GND"))
    neu("U7", "Battery_Management:DW01A", "DW01A", "Package_TO_SOT_SMD:SOT-23-6", "C351410", "DW01A", p(),
        {"1": "PROT_OD", "2": "PROT_CS", "3": "PROT_OC", "5": "PROT_VCC", "6": "BATN"})
    neu(*r("R19", "100", p(), "VBAT", "PROT_VCC"))
    neu(*c("C26", "100nF", C100N, p(), "PROT_VCC", "BATN"))
    neu(*r("R20", "1k", p(), "PROT_CS", "GND"))
    neu("Q1", "spielbrett:TPM8205A", "8205A", "Package_TO_SOT_SMD:SOT-23-6", "C5123968", "TPM8205ATS6-1", p(),
        {"1": "BATN", "6": "PROT_OD", "2": "PROT_D", "5": "PROT_D", "3": "GND", "4": "PROT_OC"})
    neu("J9", "Connector_Generic:Conn_01x02", "Akku", "Connector_Wire:SolderWire-0.5sqmm_1x02_P4.8mm_D0.9mm_OD2.3mm_Relief",
        "", "", p(), {"1": "VBAT", "2": "BATN"})
    neu("J10", "Connector_Generic:Conn_01x02", "Akku_JST_PH", "Connector_JST:JST_PH_S2B-PH-K_1x02_P2.00mm_Horizontal",
        "", "", p(), {"1": "VBAT", "2": "BATN"})
    # Umschaltung USB/Akku, Ein/Aus mit Selbsthaltung
    neu("D7", "Device:D_Schottky", "SS34", "Diode_SMD:D_SMA", "C8678", "SS34", p(), {"1": "VSYS", "2": "VUSB"})
    neu(*fet("Q2", P_FET, p(), "VUSB", "VSYS", "VBAT"))
    neu(*r("R21", "100k", p(), "VUSB", "GND"))
    neu(*fet("Q3", P_FET, p(), "PWR_G", "VSYS", "VSW"))
    neu(*r("R22", "100k", p(), "VSYS", "PWR_G"))
    neu("D8", "Diode:BAT54C", "BAT54C", "Package_TO_SOT_SMD:SOT-23", "C916424", "BAT54C", p(),
        {"1": "PWR_G", "2": "BTN_SENSE", "3": "BTN"})
    neu("SW1", "Switch:SW_Push", "Ein_Aus", *SW, p(), {"1": "BTN", "2": "GND"})
    neu(*fet("Q4", N_FET, p(), "PWR_HOLD", "GND", "PWR_G"))
    neu(*r("R23", "100k", p(), "PWR_HOLD", "GND"))
    neu(*r("R24", "100k", p(), "+3V3", "BTN_SENSE"))
    neu(*r("R25", "100k", p(), "VSW", "VBAT_ADC"))
    neu(*r("R26", "100k", p(), "VBAT_ADC", "GND"))
    neu(*c("C27", "100nF", C100N, p(), "VBAT_ADC", "GND"))
    # 5 V Aufwaertswandler: 0,595 V * (1 + 750k/100k) = 5,06 V
    neu("U8", "spielbrett:TPS61023", "TPS61023", "Package_TO_SOT_SMD:SOT-563", "C919459", "TPS61023DRLR", p(),
        {"1": "BOOST_FB", "2": "BOOST_EN", "3": "VSW", "4": "GND", "5": "BOOST_SW", "6": "+5V"})
    neu("L3", "Device:L", "1uH", "spielbrett:L_BMRA0006063", "C2838328", "BMRA000606301R0MA1", p(),
        {"1": "VSW", "2": "BOOST_SW"})
    neu(*r("R27", "750k", p(), "+5V", "BOOST_FB"))
    neu(*r("R28", "100k", p(), "BOOST_FB", "GND"))
    neu(*c("C28", "10uF", C10U, p(), "VSW", "GND"))
    neu(*c("C29", "22uF", C22U, p(), "+5V", "GND"))
    neu(*c("C30", "22uF", C22U, p(), "+5V", "GND"))
    # LED-Versorgung abschaltbar, Pegelwandler
    neu(*fet("Q5", P_FET, p(), "LED_PG", "+5V", "+5V_LED"))
    neu(*r("R29", "100k", p(), "+5V", "LED_PG"))
    neu(*fet("Q6", N_FET, p(), "LED_EN", "GND", "LED_PG"))
    neu(*c("C31", "22uF", C22U, p(), "+5V_LED", "GND"))
    neu("U9", "74xGxx:74AHCT1G125", "74AHCT1G125", "Package_TO_SOT_SMD:SOT-23-5", "C20617903", "SN74AHCT1G125DBVR",
        p(), {"1": "GND", "2": "LED_DATA", "3": "GND", "4": "LED_DO", "5": "+5V"})
    neu(*c("C32", "100nF", C100N, p(), "+5V", "GND"))
    neu(*r("R40", "33", p(), "LED_DO", "LED_D1"))
    # ESP32-C3
    neu("U19", "spielbrett:ESP32-C3-MINI-1", "ESP32-C3-MINI-1-N4", "spielbrett:ESP32-C3-MINI-1", "C2838502",
        "ESP32-C3-MINI-1-N4", (775, 470),
        {"3": "+3V3", "8": "ESP_EN", "12": "VBAT_ADC", "13": "BTN_SENSE", "5": "SPI_NSS", "6": "PWR_HOLD",
         "18": "I2C_SDA", "19": "RC_IRQ", "20": "SPI_SCK", "21": "SPI_MOSI", "22": "I2C_SCL", "23": "ADDON_INT",
         "16": "SPI_MISO", "26": "USB_DN", "27": "USB_DP", "30": "LED_DATA", "31": "SR_LATCH",
         **{str(n): "GND" for n in (1, 2, 11, 14, *range(36, 54))}})
    neu(*c("C33", "10uF", C10U, p(), "+3V3", "GND"))
    neu(*c("C34", "100nF", C100N, p(), "+3V3", "GND"))
    neu(*r("R31", "10k", p(), "+3V3", "ESP_EN"))
    neu(*c("C35", "1uF", C1U, p(), "ESP_EN", "GND"))
    neu(*r("R32", "10k", p(), "+3V3", "SPI_NSS"))
    neu(*r("R33", "4.7k", p(), "+3V3", "I2C_SDA"))
    neu(*r("R34", "4.7k", p(), "+3V3", "I2C_SCL"))
    neu(*r("R35", "10k", p(), "+3V3", "ADDON_INT"))
    neu(*r("R36", "10k", p(), "+3V3", "SR_LATCH"))
    neu("TP1", "Connector:TestPoint", "IO9_BOOT", "TestPoint:TestPoint_Pad_D1.0mm", "", "", p(), {"1": "ADDON_INT"})
    neu("TP2", "Connector:TestPoint", "EN", "TestPoint:TestPoint_Pad_D1.0mm", "", "", p(), {"1": "ESP_EN"})
    # Schieberegister (Kette U10 -> U11 -> U12)
    sr = [("U10", "SPI_MOSI", "SR_Q1", [f"ANT_SEL{i}" for i in range(1, 9)]),
          ("U11", "SR_Q1", "SR_Q2", [f"ANT_SEL{i}" for i in range(9, 17)]),
          ("U12", "SR_Q2", None, ["RC_PDOWN", "BOOST_EN", "LED_EN", "PORT1_EN", "PORT2_EN", "PORT3_EN", None, None])]
    for ref, ser, qh2, outs in sr:
        pins = {"8": "GND", "16": "+3V3", "10": "+3V3", "13": "GND", "11": "SPI_SCK", "12": "SR_LATCH", "14": ser}
        if qh2:
            pins["9"] = qh2
        for num, net in zip(("15", "1", "2", "3", "4", "5", "6", "7"), outs):
            if net:
                pins[num] = net
        neu(ref, "74xx:74HC595", "74HC595", "Package_SO:SOIC-16_3.9x9.9mm_P1.27mm", "C5947", "74HC595D,118", p(), pins)
    neu(*c("C36", "100nF", C100N, p(), "+3V3", "GND"))
    neu(*c("C37", "100nF", C100N, p(), "+3V3", "GND"))
    neu(*c("C38", "100nF", C100N, p(), "+3V3", "GND"))
    # Addon-Anschluesse
    for i, (j, u, e, rs, cc) in enumerate((("J6", "U13", "U16", "R37", "C39"), ("J7", "U14", "U17", "R38", "C40"),
                                           ("J8", "U15", "U18", "R39", "C41")), 1):
        v = f"PORT{i}_5V"
        neu(j, "Connector_Generic:Conn_01x05", f"Addon{i}", *PORT, p(),
            {"1": "GND", "2": "I2C_SDA", "3": "I2C_SCL", "4": "ADDON_INT", "5": v})
        neu(u, "spielbrett:SY6280AAC", "SY6280AAC", "Package_TO_SOT_SMD:SOT-23-5", "C55136", "SY6280AAC", p(),
            {"1": v, "2": "GND", "3": f"PORT{i}_ISET", "4": f"PORT{i}_EN", "5": "+5V"})
        neu(*r(rs, "13k", p(), f"PORT{i}_ISET", "GND"))  # 6800 / 13k = 0,52 A
        neu(*c(cc, "1uF", C1U, p(), v, "GND"))
        neu(e, "Power_Protection:SRV05-4", "SRV05-4", "Package_TO_SOT_SMD:SOT-23-6", "C5180248", "SRV05-4-ES", p(),
            {"1": "I2C_SDA", "3": "I2C_SCL", "4": "ADDON_INT", "2": "GND", "5": v})
    # Netzmarken
    for n, net in enumerate(("VUSB", "BATN", "VSYS", "VSW", "+5V_LED", "PROT_VCC")):
        neu(f"#FLG{n + 1:02d}", "power:PWR_FLAG", "PWR_FLAG", "", "", "", raster(n, x0=40, y0=670, dx=30, spalten=10),
            {"1": net})
    # LED-Kette: 16 Feld-LEDs (Spulenreihenfolge), 10 Lebensleiste, 10 Manaleiste
    for k in range(1, 37):
        x, y = 40 + ((k - 1) % 18) * 50, 710 + ((k - 1) // 18) * 40
        neu(f"D{100 + k}", "LED:SK6812MINI-E", "SK6812MINI-E", "LED_SMD:LED_SK6812MINI-E_3.2x2.8mm_P1.5mm_ReverseMount",
            "C5149201", "SK6812MINI-E", (x, y),
            {"1": "GND", "2": f"LED_D{k}", "3": "+5V_LED", **({"4": f"LED_D{k + 1}"} if k < 36 else {})})
        neu(*c(f"C{400 + k}", "100nF", C100N, (x + 22, y), "+5V_LED", "GND"))


DNP = {"J10"}


# ----------------------------------------------------------------------------- Bibliothekssymbole
_SYS_LIB_SYMBOL = rk.lib_symbol


def lib_symbol(lib_id):
    lib, name = lib_id.split(":")
    if lib != "spielbrett":
        return _SYS_LIB_SYMBOL(lib_id)
    s = PRJ_SYM.read_text(encoding="utf-8").replace("\r\n", "\n")
    m = re.search(r'\n\t\(symbol "%s"\n' % re.escape(name), s)
    b = rk.block(s, m.start() + 2)
    return re.sub(r'^\(symbol "[^"]+"', f'(symbol "{lib_id}"', b, count=1)


rk.lib_symbol = lib_symbol


# ----------------------------------------------------------------------------- Kopie bereinigen
def top_blocks(s):
    """Top-Level-Elemente (Einrueckung ein Tab) als Liste (start, ende, typ)."""
    out = []
    for m in re.finditer(r"^\t\((\w+)", s, re.M):
        a = m.start()
        b = rk.block(s, a + 1)
        out.append((a, a + 1 + len(b), m.group(1)))
    return out


def pin_punkte(blk, libsyms):
    lib_id = re.search(r'\(lib_id "([^"]+)"\)', blk).group(1)
    sx, sy, rot = re.search(r"\(at ([\-\d.]+) ([\-\d.]+) (\d+)\)", blk).groups()
    sx, sy, rot = float(sx), float(sy), int(rot)
    if "(mirror" in blk:
        raise SystemExit("gespiegelte Symbole werden nicht unterstuetzt")
    co, si = round(math.cos(math.radians(rot))), round(math.sin(math.radians(rot)))
    pts = []
    for px, py, _, _ in rk.pins(libsyms[lib_id]).values():
        x, y = px * co - py * si, px * si + py * co
        pts.append((round(sx + x, 2), round(sy - y, 2)))
    return pts


def lib_symbols_der_datei(s):
    a = s.index("\t(lib_symbols")
    ls = rk.block(s, a + 1)
    out = {}
    for m in re.finditer(r'^\t\t\(symbol "([^"]+)"', ls, re.M):
        if re.search(r"_\d+_\d+$", m.group(1)):
            continue
        out[m.group(1)] = rk.block(ls, m.start() + 2)
    return out


def bereinigen(s):
    libsyms = lib_symbols_der_datei(s)
    bl = top_blocks(s)
    items = []
    for a, b, typ in bl:
        t = s[a:b]
        if typ == "symbol":
            ref = re.search(r'\(property "Reference" "([^"]+)"', t).group(1)
            if ref in ENTFERNEN:
                continue
            items.append({"typ": typ, "a": a, "b": b, "ref": ref, "pts": pin_punkte(t, libsyms),
                          "power": ref.startswith("#")})
        elif typ == "wire":
            xy = re.search(r"\(pts\s*\(xy ([\-\d.]+) ([\-\d.]+)\)\s*\(xy ([\-\d.]+) ([\-\d.]+)\)", t).groups()
            p1, p2 = (round(float(xy[0]), 2), round(float(xy[1]), 2)), (round(float(xy[2]), 2), round(float(xy[3]), 2))
            items.append({"typ": typ, "a": a, "b": b, "p": (p1, p2)})
        elif typ in ("global_label", "no_connect", "label", "junction"):
            if typ == "global_label" and re.search(r'\(global_label "([^"]+)"', t).group(1) in LABELS_WEG:
                continue
            x, y = re.search(r"\(at ([\-\d.]+) ([\-\d.]+)", t).groups()
            items.append({"typ": typ, "a": a, "b": b, "pt": (round(float(x), 2), round(float(y), 2))})

    def auf_draht(pt, w):
        (x1, y1), (x2, y2) = w["p"]
        if (x1 - x2) and (y1 - y2):
            return pt in w["p"]
        return (min(x1, x2) - 1e-3 <= pt[0] <= max(x1, x2) + 1e-3 and min(y1, y2) - 1e-3 <= pt[1] <= max(y1, y2) + 1e-3)

    while True:
        pins = {}
        for it in items:
            if it["typ"] == "symbol":
                for p in it["pts"]:
                    pins.setdefault(p, []).append(id(it))
        labels = {it["pt"] for it in items if it["typ"] in ("global_label", "label")}
        wires = [it for it in items if it["typ"] == "wire"]
        weg = []
        for w in wires:
            for p in w["p"]:
                andere = any(o is not w and auf_draht(p, o) for o in wires)
                if p not in pins and p not in labels and not andere:
                    weg.append(w)
                    break
        for it in items:
            if it["typ"] in ("global_label", "label", "no_connect"):
                p = it["pt"]
                if p not in pins and not any(auf_draht(p, w) for w in wires):
                    weg.append(it)
            elif it["typ"] == "symbol" and it["power"]:
                p = it["pts"][0]
                if len(pins.get(p, [])) < 2 and p not in labels and not any(auf_draht(p, w) for w in wires):
                    weg.append(it)
        if not weg:
            break
        ids = {id(x) for x in weg}
        items = [it for it in items if id(it) not in ids]
    behalten = {(it["a"], it["b"]) for it in items}
    out, pos = [], 0
    for a, b, typ in bl:
        if typ in ("symbol", "wire", "global_label", "no_connect", "label", "junction") and (a, b) not in behalten:
            out.append(s[pos:a])
            pos = b + 1 if s[b:b + 1] == "\n" else b
    out.append(s[pos:])
    s2 = "".join(out)
    print(f"entfernt: {len(bl) - len(top_blocks(s2))} Elemente (Symbole {sorted(ENTFERNEN)} + angehaengte Drähte/Labels)")
    return s2


def nach_vsw(s):
    """+5V-Symbole an U4/C1 durch globale Labels VSW ersetzen."""
    for a, b, typ in reversed(top_blocks(s)):
        t = s[a:b]
        if typ != "symbol":
            continue
        ref = re.search(r'\(property "Reference" "([^"]+)"', t).group(1)
        if ref in NACH_VSW:
            x, y = re.search(r"\(at ([\-\d.]+) ([\-\d.]+)", t).groups()
            s = s[:a] + rk.label("VSW", float(x), float(y), 90).rstrip("\n") + s[b:]
    return s


# ----------------------------------------------------------------------------- Neue Teile anhaengen
def neue_teile(root, vorhandene_libs):
    rk.NAME, rk.TEILE = NAME, TEILE
    voll = rk.schaltplan(root)
    a = voll.index("\t(lib_symbols")
    ls = rk.block(voll, a + 1)
    neue_libs = []
    for m in re.finditer(r'^\t\t\(symbol "([^"]+)"', ls, re.M):
        if re.search(r"_\d+_\d+$", m.group(1)) or m.group(1) in vorhandene_libs:
            continue
        neue_libs.append("\t\t" + rk.block(ls, m.start() + 2))
    body = voll[a + 1 + len(ls) + 1:]
    body = body[:body.index("\t(sheet_instances")]
    for ref in DNP:
        u_ = str(uuid.uuid5(uuid.UUID(root), ref))
        body = body.replace(f'(dnp no)\n\t\t(uuid "{u_}")', f'(dnp yes)\n\t\t(uuid "{u_}")')
    return neue_libs, body


def footprints():
    """ESP32-C3-MINI-1 und Spule L3 (EasyEDA-Vorlagen aus tools/teile) in die Projektbibliothek."""
    for quelle, name, ee_name in (("ESP32-C3-MINI-1_C2838502", "ESP32-C3-MINI-1", "WIFIM-SMD_ESP32-C3-MINI-1"),
                                  ("IND-SMD_BMRA0006063_C2838328", "L_BMRA0006063", "IND-SMD_L7.3-W6.6")):
        s = (TEILE_DIR / f"{quelle}.kicad_mod").read_text(encoding="utf-8")
        s = s.replace(f"easyeda2kicad:{ee_name}", name).replace(f"value {ee_name}", f"value {name}")
        s = re.sub(r'\(model "[^"]*"', f'(model "${{KIPRJMOD}}/lib/3d/{name}.step"', s)
        (LIBFP / f"{name}.kicad_mod").write_text(s, encoding="utf-8")
        shutil.copyfile(TEILE_DIR / f"{quelle}.step", PRJ / f"lib/3d/{name}.step")


def projekt():
    p = json.loads(SRC_PRO.read_text(encoding="utf-8"))
    root = p["schematic"]["top_level_sheets"][0]["uuid"]
    p["meta"]["filename"] = f"{NAME}.kicad_pro"
    p["schematic"]["top_level_sheets"] = [{"filename": f"{NAME}.kicad_sch", "name": NAME, "uuid": root}]
    p.pop("boards", None)
    ns = p["net_settings"]
    pats = [x for x in ns.get("netclass_patterns", []) if not x["pattern"].startswith(("RS485", "VBUS"))]
    pats += [{"netclass": "Versorgung", "pattern": n}
             for n in ("VUSB", "VSYS", "VSW", "VBAT", "BATN", "PROT_D", "+5V", "+5V_LED", "BOOST_SW", "PORT*_5V")]
    ns["netclass_patterns"] = pats
    PRO.write_bytes((json.dumps(p, indent=2) + "\n").encode("utf-8"))
    return root


def main():
    for f in (SCH, PRO):
        if f.with_name(f"~{f.name}.lck").exists():
            raise SystemExit(f"{f.name} ist in KiCad offen -- bitte schliessen")
    teile()
    footprints()
    s = SRC.read_text(encoding="utf-8").replace("\r\n", "\n")
    root = re.search(r'\(uuid "([0-9a-f-]{36})"', s).group(1)
    s = bereinigen(s)
    s = nach_vsw(s)
    s = s.replace('(project "spielbrett_4x4"', f'(project "{NAME}"')
    s = s.replace('(paper "A1")', '(paper "A0")')
    s = s.replace('(title "Spielbrett-Modul 4x4")', '(title "Spielerbrett 4x4")')
    s = re.sub(r'(\(comment\s+1\s+)"[^"]*"', r'\1"CLRC663 + 16 Spulen, ESP32-C3 (ESP-NOW), 36 SK6812, 3 Addon-Ports (I2C)"', s, count=1)
    s = re.sub(r'(\(comment\s+4\s+)"[^"]*"', r'\1"Erzeugt von tools/spieler_4x4.py aus spielbrett_4x4.kicad_sch"', s, count=1)
    libs, body = neue_teile(root, set(lib_symbols_der_datei(s)))
    a = s.index("\t(lib_symbols")
    e = a + 1 + len(rk.block(s, a + 1))           # Position der schliessenden Klammer von lib_symbols
    s = s[:e - 1].rstrip("\t") + "".join(x + "\n" for x in libs) + "\t" + s[e - 1:]
    i = s.index("\t(sheet_instances")
    s = s[:i] + body + s[i:]
    SCH.write_bytes(s.replace("\n", "\r\n").encode("utf-8"))
    projekt()
    print(f"{SCH.name}, {PRO.name} geschrieben, {len(TEILE)} neue Symbole")


if __name__ == "__main__":
    main()
