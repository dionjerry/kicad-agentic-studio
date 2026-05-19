"""Bundled 3D model catalog — verified paths that work without the GitHub API.

Each entry is (path, description) where path is relative to the repo root.
Download URLs are constructed as:
  https://cdn.jsdelivr.net/gh/{owner}/{repo}@{branch}/{path}

All paths have been verified against raw.githubusercontent.com or jsDelivr.
The AI still evaluates every candidate and decides which one to use.
"""

_KICAD_REPO = "KiCad/kicad-packages3D"
_KICAD_BRANCH = "master"

# Verified KiCad packages3D paths
KICAD_MODELS: list[tuple[str, str]] = [
    # ─── LEDs ──────────────────────────────────────────────────────────────────
    ("LED_THT.3dshapes/LED_D5.0mm.step", "LED 5mm through-hole round"),
    ("LED_THT.3dshapes/LED_D3.0mm.step", "LED 3mm through-hole round"),
    ("LED_SMD.3dshapes/LED_0805_2012Metric.step", "LED SMD 0805"),
    ("LED_SMD.3dshapes/LED_0603_1608Metric.step", "LED SMD 0603"),
    # ─── Resistors ─────────────────────────────────────────────────────────────
    ("Resistor_THT.3dshapes/R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal.step",
     "Resistor axial through-hole horizontal 1/4W"),
    ("Resistor_SMD.3dshapes/R_0805_2012Metric.step", "Resistor SMD 0805"),
    ("Resistor_SMD.3dshapes/R_0603_1608Metric.step", "Resistor SMD 0603"),
    ("Resistor_SMD.3dshapes/R_0402_1005Metric.step", "Resistor SMD 0402"),
    # ─── Capacitors ────────────────────────────────────────────────────────────
    ("Capacitor_THT.3dshapes/CP_Radial_D5.0mm_P2.50mm.step",
     "Electrolytic capacitor radial 5mm diameter 2.5mm pitch"),
    ("Capacitor_THT.3dshapes/CP_Radial_D8.0mm_P3.50mm.step",
     "Electrolytic capacitor radial 8mm diameter"),
    ("Capacitor_THT.3dshapes/C_Disc_D3.4mm_W2.1mm_P2.50mm.step",
     "Ceramic disc capacitor through-hole"),
    ("Capacitor_SMD.3dshapes/C_0805_2012Metric.step", "Capacitor SMD 0805"),
    ("Capacitor_SMD.3dshapes/C_0603_1608Metric.step", "Capacitor SMD 0603"),
    ("Capacitor_SMD.3dshapes/C_0402_1005Metric.step", "Capacitor SMD 0402"),
    # ─── Diodes ────────────────────────────────────────────────────────────────
    ("Diode_THT.3dshapes/D_A-405_P7.62mm_Horizontal.step",
     "Diode through-hole horizontal standard package"),
    ("Diode_SMD.3dshapes/D_SOD-123.step", "Diode SMD SOD-123"),
    ("Diode_SMD.3dshapes/D_SOD-323.step", "Diode SMD SOD-323"),
    # ─── Through-hole packages ─────────────────────────────────────────────────
    ("Package_DIP.3dshapes/DIP-8_W7.62mm.step", "DIP-8 IC package through-hole"),
    ("Package_DIP.3dshapes/DIP-14_W7.62mm.step", "DIP-14 IC package through-hole"),
    ("Package_DIP.3dshapes/DIP-16_W7.62mm.step", "DIP-16 IC package through-hole"),
    ("Package_DIP.3dshapes/DIP-28_W7.62mm.step",
     "DIP-28 IC package through-hole ATmega328P"),
    ("Package_DIP.3dshapes/DIP-40_W15.24mm.step",
     "DIP-40 IC package through-hole ATmega16 ATmega32"),
    ("Package_TO_SOT_THT.3dshapes/TO-92_Inline.step",
     "TO-92 transistor through-hole 2N2222 BC547 NPN PNP"),
    ("Package_TO_SOT_THT.3dshapes/TO-92_Inline_Wide.step",
     "TO-92 transistor wide pin spacing"),
    ("Package_TO_SOT_THT.3dshapes/TO-220-3_Vertical.step",
     "TO-220 power transistor voltage regulator 7805 LM317"),
    # ─── SMD packages ──────────────────────────────────────────────────────────
    ("Package_SO.3dshapes/SOIC-8_3.9x4.9mm_P1.27mm.step",
     "SOIC-8 SMD IC 8-pin opamp 555 timer"),
    ("Package_SO.3dshapes/SOIC-14_3.9x8.7mm_P1.27mm.step", "SOIC-14 SMD IC"),
    ("Package_SO.3dshapes/SOIC-16_3.9x9.9mm_P1.27mm.step", "SOIC-16 SMD IC"),
    ("Package_QFP.3dshapes/TQFP-32_7x7mm_P0.8mm.step",
     "TQFP-32 QFP package ATmega328P microcontroller SMD"),
    ("Package_TO_SOT_SMD.3dshapes/SOT-23.step",
     "SOT-23 SMD transistor MOSFET LDO regulator"),
    ("Package_TO_SOT_SMD.3dshapes/SOT-23-5.step", "SOT-23-5 SMD IC 5-pin"),
    # ─── RF / Wireless modules ─────────────────────────────────────────────────
    ("RF_Module.3dshapes/ESP32-WROOM-32.step",
     "ESP32-WROOM-32 WiFi Bluetooth module"),
    ("RF_Module.3dshapes/ESP-12E.step",
     "ESP-12E ESP8266 WiFi module"),
    # ─── Pin headers & connectors ──────────────────────────────────────────────
    ("Connector_PinHeader_2.54mm.3dshapes/PinHeader_1x01_P2.54mm_Vertical.step",
     "Pin header 1x1 2.54mm vertical"),
    ("Connector_PinHeader_2.54mm.3dshapes/PinHeader_1x02_P2.54mm_Vertical.step",
     "Pin header 1x2 2.54mm vertical"),
    ("Connector_PinHeader_2.54mm.3dshapes/PinHeader_1x03_P2.54mm_Vertical.step",
     "Pin header 1x3 2.54mm vertical"),
    ("Connector_PinHeader_2.54mm.3dshapes/PinHeader_1x04_P2.54mm_Vertical.step",
     "Pin header 1x4 2.54mm vertical"),
    ("Connector_PinHeader_2.54mm.3dshapes/PinHeader_1x06_P2.54mm_Vertical.step",
     "Pin header 1x6 2.54mm vertical"),
    ("Connector_PinHeader_2.54mm.3dshapes/PinHeader_1x08_P2.54mm_Vertical.step",
     "Pin header 1x8 2.54mm vertical"),
    ("Connector_PinHeader_2.54mm.3dshapes/PinHeader_1x10_P2.54mm_Vertical.step",
     "Pin header 1x10 2.54mm vertical"),
    ("Connector_PinHeader_2.54mm.3dshapes/PinHeader_2x03_P2.54mm_Vertical.step",
     "Pin header 2x3 2.54mm vertical"),
    ("Connector_PinHeader_2.54mm.3dshapes/PinHeader_2x05_P2.54mm_Vertical.step",
     "Pin header 2x5 2.54mm vertical ISP"),
    ("Connector_JST.3dshapes/JST_PH_B2B-PH-K_1x02_P2.00mm_Vertical.step",
     "JST PH 2-pin 2mm connector battery"),
    # ─── Crystal ───────────────────────────────────────────────────────────────
    ("Crystal.3dshapes/Crystal_HC49-4H_Vertical.step",
     "Crystal HC-49 vertical through-hole 16MHz 8MHz oscillator"),
    # ─── Battery holders ───────────────────────────────────────────────────────
    ("Battery.3dshapes/BatteryHolder_Keystone_3000_1x12mm.step",
     "Battery holder 12mm coin cell CR1225"),
]

_G200KG_REPO = "g200kg/kicad-lib-arduino"
_G200KG_BRANCH = "master"

# Complete g200kg Arduino library (verified via jsDelivr listing)
G200KG_MODELS: list[tuple[str, str]] = [
    ("Arduino.3dshapes/arduino_nano.x3d", "Arduino Nano board 3D model"),
    ("Arduino.3dshapes/arduino_micro.x3d", "Arduino Micro board 3D model"),
    ("Arduino.3dshapes/arduino_nano_every.x3d", "Arduino Nano Every board 3D model"),
    ("Arduino.3dshapes/arduino_pro_mini.x3d",
     "Arduino Pro Mini board 3D model 3.3V 5V"),
    ("Arduino.3dshapes/sparkfun_pro_micro.x3d",
     "SparkFun Pro Micro board 3D model Leonardo"),
]

_SPARKFUN_REPO = "sparkfun/SparkFun-KiCad-Libraries"
_SPARKFUN_BRANCH = "main"

# Verified SparkFun 3D models
SPARKFUN_MODELS: list[tuple[str, str]] = [
    ("3dmodels/Board.3dshapes/SparkFun Arduino Pro Mini.step",
     "SparkFun Arduino Pro Mini board STEP model"),
]


def _cdn_url(owner_repo: str, branch: str, path: str) -> str:
    """Construct a jsDelivr CDN URL for a GitHub file path."""
    return f"https://cdn.jsdelivr.net/gh/{owner_repo}@{branch}/{path}"


def get_kicad_catalog() -> list[dict]:
    return [
        {
            "path": path,
            "description": desc,
            "url": _cdn_url(_KICAD_REPO, _KICAD_BRANCH, path),
            "source": "KiCad Official Library",
            "manufacturer": "KiCad",
            "confidence": "High — official KiCad model, verified path",
        }
        for path, desc in KICAD_MODELS
    ]


def get_g200kg_catalog() -> list[dict]:
    return [
        {
            "path": path,
            "description": desc,
            "url": _cdn_url(_G200KG_REPO, _G200KG_BRANCH, path),
            "source": "g200kg Arduino KiCad Library",
            "manufacturer": "Arduino",
            "confidence": "High — dedicated Arduino library, X3D format supported by KiCad",
        }
        for path, desc in G200KG_MODELS
    ]


def get_sparkfun_catalog() -> list[dict]:
    return [
        {
            "path": path,
            "description": desc,
            "url": _cdn_url(_SPARKFUN_REPO, _SPARKFUN_BRANCH, path),
            "source": "SparkFun KiCad Libraries",
            "manufacturer": "SparkFun",
            "confidence": "High — SparkFun-maintained library, verified path",
        }
        for path, desc in SPARKFUN_MODELS
    ]
