"""把 assets_icon.png 转成多尺寸 Windows 图标 app.ico"""
import os

from PIL import Image

BASE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(BASE, "assets_icon.png")
OUT = os.path.join(BASE, "app.ico")

img = Image.open(SRC).convert("RGBA")
side = min(img.size)
img = img.crop(((img.width - side) // 2, (img.height - side) // 2,
                (img.width + side) // 2, (img.height + side) // 2))
img.save(OUT, format="ICO", sizes=[(256, 256), (128, 128), (96, 96), (64, 64), (48, 48), (32, 32), (16, 16)])
print("ico:", OUT, os.path.getsize(OUT), "bytes")
