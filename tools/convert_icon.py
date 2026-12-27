"""Create the Windows icon asset from the canonical PNG artwork.

PyInstaller on Windows accepts .ico/.exe directly. Keeping this conversion
separate makes the committed build deterministic and avoids requiring Pillow
inside the Windows runtime environment.
"""

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "icon" / "blskull_heart_40px.png"
TARGET = ROOT / "icon" / "blskull_heart_40px.ico"

image = Image.open(SOURCE).convert("RGBA")
image.save(TARGET, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (40, 40), (48, 48), (64, 64), (128, 128), (256, 256)])
print(TARGET)
