# -*- coding: utf-8 -*-
"""仿照 cover_book_1~8 的风格，生成 9~12 号封面（600x800）。
风格：深色纯色底 + 右上同心圆 + 左上斜线 + 圆角分类标签 + 白色大标题 + 右下圆 + 底部页脚。
"""
from PIL import Image, ImageDraw, ImageFont

W, H = 600, 800
FONT = "/c/Windows/Fonts/simhei.ttf"
FONT_L = "/c/Windows/Fonts/simhei.ttf"

def f(size):
    return ImageFont.truetype(FONT, size)

def hex2(t):
    return tuple(int(t[i:i+2], 16) for i in (1, 3, 5))

def make(bg, accent, tag, tag_color, title_lines, author, out):
    im = Image.new("RGB", (W, H), hex2(bg))
    d = ImageDraw.Draw(im, "RGBA")
    # 右上同心圆（细线）
    for r in (180, 260, 340):
        d.ellipse([W - 60 - r, 60 - r, W - 60 + r, 60 + r], outline=(255, 255, 255, 22), width=2)
    # 右下实心圆装饰
    d.ellipse([W - 150, H - 190, W + 90, H + 50], fill=hex2(accent))
    # 左上斜线装饰
    for i in range(5):
        x0 = 55 + i * 22
        d.line([(x0, 175), (x0 + 90, 265)], fill=(255, 255, 255, 26), width=2)
    # 左上分类标签
    tw = d.textbbox((0, 0), tag, font=f(24))[2]
    d.rounded_rectangle([52, 58, 52 + tw + 40, 58 + 46], radius=23, fill=hex2(tag_color))
    d.text((72, 64), tag, font=f(24), fill=(255, 255, 255))
    # 右上英文
    d.text((430, 72), "CAMPUS BOOK", font=f(18), fill=(255, 255, 255, 150))
    d.text((430, 100), "二手书 · 校园循环", font=f(16), fill=(255, 255, 255, 130))
    # 大标题（可多行，自动折行）
    title_font = f(52)
    y = 300
    for line in title_lines:
        # 按宽度折行
        while d.textbbox((0, 0), line, font=title_font)[2] > W - 110:
            # 找合适断点
            cut = len(line)
            while cut > 1 and d.textbbox((0, 0), line[:cut], font=title_font)[2] > W - 110:
                cut -= 1
            d.text((55, y), line[:cut], font=title_font, fill=(255, 255, 255))
            y += 68
            line = line[cut:]
        d.text((55, y), line, font=title_font, fill=(255, 255, 255))
        y += 68
    # 作者
    d.text((58, y + 24), author, font=f(26), fill=(255, 255, 255, 200))
    # 底部分隔线
    d.line([(55, H - 105), (W - 55, H - 105)], fill=(255, 255, 255, 45), width=2)
    # 页脚
    d.text((55, H - 80), "校园二手书交易平台", font=f(20), fill=(255, 255, 255, 170))
    d.text((W - 200, H - 80), "BOOK COVER", font=f(20), fill=(255, 255, 255, 170))
    im.save(out)
    print("saved", out)

# 9: 概率论与数理统计（教材课本-绿）
make("#1a4436", "#32654f", "教材课本", "#74c69d",
     ["概率论与数理统计"], "盛骤 等 著",
     "E:/dasandaima/智能系统设计与开发课程设计B/backend/static/uploads/cover_book_9.png")
# 10: 考研数学一复习全书（考研考公-紫）
make("#403264", "#5e4d85", "考研考公", "#b197fc",
     ["考研数学一", "复习全书"], "李永乐 王式安 著",
     "E:/dasandaima/智能系统设计与开发课程设计B/backend/static/uploads/cover_book_10.png")
# 11: Python编程 从入门到实践（计算机/编程-深蓝）
make("#142d4e", "#274b78", "计算机/编程", "#74c0fc",
     ["Python编程", "从入门到实践"], "Eric Matthes 著",
     "E:/dasandaima/智能系统设计与开发课程设计B/backend/static/uploads/cover_book_11.png")
# 12: 普通心理学（教材课本-绿）
make("#1a4436", "#32654f", "教材课本", "#74c69d",
     ["普通心理学"], "彭聃龄 著",
     "E:/dasandaima/智能系统设计与开发课程设计B/backend/static/uploads/cover_book_12.png")
