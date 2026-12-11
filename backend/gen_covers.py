"""为尚无封面的书籍生成设计稿封面，并回填 book.cover_url。

幂等：只处理 cover_url 为空的书，已上传过封面的书不会被覆盖。
封面为本地 Pillow 排版生成（书名 / 作者 / 分类配色），中文清晰、无版权与乱码问题。
运行：.venv/Scripts/python gen_covers.py
"""
import os

from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import text

from app import create_app
from app.extensions import db
from app.models import Book

BASE = os.path.dirname(os.path.abspath(__file__))
UPLOAD_DIR = os.path.join(BASE, "static", "uploads")
W, H = 600, 800

FONT_CANDIDATES = [
    ("C:/Windows/Fonts/msyhbd.ttc", "C:/Windows/Fonts/msyh.ttc"),
    ("C:/Windows/Fonts/simhei.ttf", "C:/Windows/Fonts/simsun.ttc"),
]


def find_fonts():
    for bold, regular in FONT_CANDIDATES:
        if os.path.exists(bold) and os.path.exists(regular):
            return bold, regular
    return None, None


FONT_BOLD_PATH, FONT_REG_PATH = find_fonts()

PALETTE = {
    "计算机/编程": ((20, 45, 78), (100, 170, 255)),
    "教材课本": ((26, 68, 54), (130, 208, 162)),
    "文学小说": ((96, 42, 55), (240, 172, 126)),
    "外语学习": ((24, 84, 86), (128, 218, 210)),
    "考研考公": ((64, 50, 100), (190, 164, 238)),
}
FALLBACK = ((48, 58, 74), (168, 188, 212))


def mix(c1, c2, t):
    """线性混色，t=0 取 c1，t=1 取 c2。"""
    return tuple(int(a + (b - a) * t) for a, b in zip(c1, c2))


def font(path, size):
    if not path:
        return ImageFont.load_default()
    return ImageFont.truetype(path, size)


def wrap(draw, s, f, max_w):
    """按像素宽度逐字符折行，避免中文书名溢出。"""
    lines, cur = [], ""
    for ch in s:
        if ch == "\n":
            lines.append(cur)
            cur = ""
            continue
        if draw.textlength(cur + ch, font=f) <= max_w:
            cur += ch
        else:
            if cur:
                lines.append(cur)
            cur = ch
    if cur:
        lines.append(cur)
    return lines


def make_cover(path, title, author, category):
    base, accent = PALETTE.get(category or "", FALLBACK)
    img = Image.new("RGB", (W, H), base)
    d = ImageDraw.Draw(img)
    white = (255, 255, 255)

    # 书脊
    d.rectangle([0, 0, 20, H], fill=mix(base, (0, 0, 0), 0.3))
    d.line([(26, 0), (26, H)], fill=mix(base, white, 0.18), width=2)

    # 几何装饰
    soft = mix(base, white, 0.10)
    d.ellipse([W - 300, -160, W + 180, 320], outline=soft, width=3)
    d.ellipse([W - 230, -90, W + 110, 250], outline=soft, width=2)
    d.ellipse([W - 130, H - 190, W + 90, H + 30], fill=mix(base, accent, 0.24))
    for i in range(4):
        x = 56 + i * 16
        d.line([(x, 190), (x + 70, 250)], fill=mix(base, accent, 0.30), width=2)

    # 分类标签
    label = category or "二手闲置"
    f_label = font(FONT_BOLD_PATH, 20)
    lw = d.textlength(label, font=f_label)
    d.rounded_rectangle([56, 62, 56 + lw + 32, 104], radius=21, fill=accent)
    d.text((72, 83), label, font=f_label, fill=base, anchor="lm")

    # 右上品牌小字
    f_brand = font(FONT_REG_PATH, 15)
    d.text((W - 56, 76), "CAMPUS BOOK", font=f_brand,
           fill=mix(base, white, 0.55), anchor="ra")
    d.text((W - 56, 100), "二手书 · 校园循环", font=f_brand,
           fill=mix(base, white, 0.40), anchor="ra")

    # 书名：自动折行 + 过长自动缩小字号
    max_w = W - 56 - 56
    size = 48
    while True:
        f_title = font(FONT_BOLD_PATH, size)
        lines = wrap(d, title or "未命名书籍", f_title, max_w)
        if len(lines) <= 3 or size <= 30:
            break
        size -= 4
    line_h = int(size * 1.42)
    y = 300
    for ln in lines[:4]:
        d.text((56, y), ln, font=f_title, fill=white)
        y += line_h

    # 作者
    f_author = font(FONT_REG_PATH, 22)
    d.text((56, y + 26), (author or "佚名") + "  著", font=f_author,
           fill=mix(base, white, 0.72))

    # 底部
    d.line([(56, 690), (W - 56, 690)], fill=mix(base, white, 0.25), width=1)
    f_foot = font(FONT_REG_PATH, 16)
    d.text((56, 718), "校园二手书交易平台", font=f_foot,
           fill=mix(base, white, 0.60))
    d.text((W - 56, 718), "BOOK COVER", font=f_foot,
           fill=mix(base, white, 0.40), anchor="ra")

    img.save(path, "PNG", optimize=True)


def main():
    if not FONT_BOLD_PATH:
        print("警告：未找到中文字体，封面中文可能显示为方块")
    os.makedirs(UPLOAD_DIR, exist_ok=True)

    app = create_app()
    with app.app_context():
        rows = db.session.execute(text(
            "SELECT b.id, b.title, b.author, c.name "
            "FROM book b LEFT JOIN category c ON c.id = b.category_id "
            "WHERE b.cover_url IS NULL OR b.cover_url = '' ORDER BY b.id"
        )).fetchall()

        if not rows:
            print("所有书籍都已有封面，无需处理。")
            return

        for bid, title, author, cat in rows:
            fname = "cover_book_%d.png" % bid
            fpath = os.path.join(UPLOAD_DIR, fname)
            make_cover(fpath, title, author, cat)
            url = "/static/uploads/" + fname
            book = db.session.get(Book, bid)
            book.cover_url = url
            print("  #%d 《%s》 [%s] -> %s" % (bid, title, cat or "通用", url))

        db.session.commit()
        print("\n共生成 %d 张封面，已回填数据库。" % len(rows))

        left = db.session.execute(text(
            "SELECT COUNT(*) FROM book WHERE cover_url IS NULL OR cover_url = ''"
        )).scalar()
        print("仍无封面书籍数 =", left)


if __name__ == "__main__":
    main()
