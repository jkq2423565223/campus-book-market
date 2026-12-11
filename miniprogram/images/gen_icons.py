# -*- coding: utf-8 -*-
"""生成 tabBar 四个图标（书市/订单/消息/我的），各含普通态与选中态。
微信推荐尺寸 81x81，透明背景，线性描边风格。"""
import os
from PIL import Image, ImageDraw

SIZE = 81
GRAY = (134, 142, 150, 255)     # #868e96 未选中
BLUE = (76, 110, 245, 255)      # #4c6ef5 选中
W = 5                            # 描边宽度
HERE = os.path.dirname(os.path.abspath(__file__))


def canvas():
    img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img)


def draw_book(d, c):
    """打开的书：中缝 + 左右两页"""
    # 左页
    d.line([(40, 24), (24, 20), (14, 23), (14, 62), (24, 59), (40, 63)], fill=c, width=W, joint="curve")
    # 右页
    d.line([(40, 24), (56, 20), (66, 23), (66, 62), (56, 59), (40, 63)], fill=c, width=W, joint="curve")
    # 中缝
    d.line([(40, 24), (40, 63)], fill=c, width=W)
    # 页面横线
    d.line([(20, 33), (34, 35)], fill=c, width=3)
    d.line([(46, 35), (60, 33)], fill=c, width=3)


def draw_order(d, c):
    """订单：带夹子的清单"""
    d.rounded_rectangle([(18, 20), (63, 65)], radius=6, outline=c, width=W)
    # 顶部夹子
    d.rounded_rectangle([(33, 14), (48, 26)], radius=3, outline=c, width=W)
    # 三条横线
    d.line([(27, 37), (54, 37)], fill=c, width=4)
    d.line([(27, 47), (54, 47)], fill=c, width=4)
    d.line([(27, 57), (46, 57)], fill=c, width=4)


def draw_chat(d, c):
    """消息：对话气泡"""
    d.rounded_rectangle([(14, 20), (67, 56)], radius=10, outline=c, width=W)
    # 尾巴
    d.polygon([(26, 54), (26, 66), (39, 55)], outline=c)
    d.line([(26, 54), (26, 65), (39, 55)], fill=c, width=W, joint="curve")
    # 三点
    for x in (30, 40, 50):
        d.ellipse([(x - 2, 36 - 2), (x + 2, 36 + 2)], fill=c)


def draw_mine(d, c):
    """我的：头 + 肩"""
    d.ellipse([(30, 18), (51, 39)], outline=c, width=W)   # 头
    # 肩（弧线）
    d.arc([(20, 40), (61, 76)], start=180, end=360, fill=c, width=W)
    d.line([(20, 58), (20, 64)], fill=c, width=W)
    d.line([(61, 58), (61, 64)], fill=c, width=W)


ICONS = [
    ("books", draw_book),
    ("orders", draw_order),
    ("chat", draw_chat),
    ("mine", draw_mine),
]

for name, drawer in ICONS:
    for suffix, color in (("", GRAY), ("-on", BLUE)):
        img, d = canvas()
        drawer(d, color)
        path = os.path.join(HERE, "tab-%s%s.png" % (name, suffix))
        img.save(path)
        print("saved", os.path.basename(path))

# 拼一张预览图，方便肉眼检查
preview = Image.new("RGBA", (SIZE * 4, SIZE * 2), (255, 255, 255, 255))
for i, (name, drawer) in enumerate(ICONS):
    for row, (color) in enumerate((GRAY, BLUE)):
        img, d = canvas()
        drawer(d, color)
        preview.paste(img, (i * SIZE, row * SIZE), img)
preview.convert("RGB").save(os.path.join(HERE, "icons-preview.png"))
print("saved icons-preview.png")
