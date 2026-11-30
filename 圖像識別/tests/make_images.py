"""產生驗收用的真實題目圖片（白底黑字，模擬手機拍攝的講義）。

使用 Windows 內建微軟正黑體；若不存在，退回其他系統字型。
執行：python 圖像識別/tests/make_images.py
"""
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "images")

FONT_CANDIDATES = [
    r"C:\Windows\Fonts\msjh.ttc",
    r"C:\Windows\Fonts\msjhbd.ttc",
    r"C:\Windows\Fonts\mingliu.ttc",
    "/System/Library/Fonts/PingFang.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
]


def font(size):
    for path in FONT_CANDIDATES:
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def render(name, lines, width=1200, margin=70, size=42, bg="white", fg="black"):
    line_h = int(size * 1.75)
    height = margin * 2 + line_h * len(lines)
    img = Image.new("RGB", (width, height), bg)
    draw = ImageDraw.Draw(img)
    f = font(size)
    y = margin
    for line in lines:
        draw.text((margin, y), line, font=f, fill=fg)
        y += line_h
    path = os.path.join(OUT, name)
    img.save(path, "PNG")
    print("wrote", path)
    return path


def main():
    os.makedirs(OUT, exist_ok=True)

    # 1) 題庫內原題（seed_data 的方程式題）
    render("q1_linear.png", [
        "解一元一次方程式：2x + 3 = 11，求 x。",
    ])

    # 2) 題庫內原題（圓面積）
    render("q2_circle.png", [
        "圓的半徑 r = 3（π ≈ 3.14），求圓面積。",
    ])

    # 3) 一張圖兩道題
    render("q3_two_questions.png", [
        "1. 解一元一次方程式：2x + 3 = 11，求 x。",
        "",
        "2. 圓的半徑 r = 3（π ≈ 3.14），求圓面積。",
    ])

    # 4) 題庫外題目
    render("q4_offbank.png", [
        "計算 17 × 23 + 45 ÷ 9 的值，並四捨五入到小數第二位。",
    ])

    # 5) 題幹相近但數字不同（不可標為原題）
    render("q5_diff_number.png", [
        "解一元一次方程式：2x + 5 = 11，求 x。",
    ])

    # 6) 題幹相近但正負號不同（不可標為原題）
    render("q6_diff_sign.png", [
        "解一元一次方程式：2x - 3 = 11，求 x。",
    ])

    # 7) 選擇題（題庫外；用來測試選項差異）
    render("q7_choice.png", [
        "下列哪一個數是質數？",
        "A. 21",
        "B. 27",
        "C. 29",
        "D. 33",
    ], size=40)

    # 8) 模糊圖片（測試失敗／重試）
    p = render("q8_blurry.png", [
        "解一元一次方程式：2x + 3 = 11，求 x。",
    ], size=38)
    img = Image.open(p)
    img = img.resize((img.width // 4, img.height // 4)).filter(ImageFilter.GaussianBlur(3))
    img.save(os.path.join(OUT, "q8_blurry.png"))
    print("blurred", os.path.join(OUT, "q8_blurry.png"))

    # 9) 非圖片檔（測試格式錯誤）
    with open(os.path.join(OUT, "q9_not_image.png"), "wb") as fp:
        fp.write(b"this is not a real png")

    # 10) 實拍風格：紙張、陰影、些微旋轉的 JPEG（無相機硬體時的替代測試）
    make_photo_like("q10_photo_like.jpg", [
        "解一元一次方程式：2x + 3 = 11，求 x。",
    ])

    # 11) 橫拍／直拍方向：像素旋轉 + EXIF Orientation=6，伺服器與瀏覽器都應轉正
    make_rotated_jpeg("q11_rotated_orientation6.jpg", [
        "解一元一次方程式：2x + 3 = 11，求 x。",
    ])

    print("done")


def make_photo_like(name, lines, size=44):
    import random

    random.seed(7)
    width, height = 900, 1200
    paper = Image.new("RGB", (width, height), (250, 248, 240))
    draw = ImageDraw.Draw(paper)
    f = font(size)
    y = 150
    for line in lines:
        draw.text((90, y), line, font=f, fill=(25, 25, 30))
        y += int(size * 1.8)
    # 紙紋與輕微污點
    px = paper.load()
    for _ in range(3500):
        x = random.randint(0, width - 1)
        yy = random.randint(0, height - 1)
        r, g, b = px[x, yy]
        d = random.randint(-10, 10)
        px[x, yy] = (max(0, min(255, r + d)), max(0, min(255, g + d)), max(0, min(255, b + d)))
    # 些微旋轉，模擬手持拍攝
    paper = paper.rotate(-2.2, expand=True, resample=Image.BICUBIC, fillcolor=(245, 243, 235))
    shadow = Image.new("RGB", (paper.width + 60, paper.height + 60), (125, 125, 128))
    shadow.paste(paper, (30, 30))
    shadow = shadow.filter(ImageFilter.GaussianBlur(7))
    photo = Image.new("RGB", (shadow.width, shadow.height), (60, 60, 64))
    photo.paste(shadow, (0, 0))
    photo.paste(paper, (30, 30))
    path = os.path.join(OUT, name)
    photo.save(path, "JPEG", quality=84)
    print("wrote", path)
    return path


def make_rotated_jpeg(name, lines, size=44):
    width, height = 800, 1200
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)
    f = font(size)
    y = 140
    for line in lines:
        draw.text((70, y), line, font=f, fill="black")
        y += int(size * 1.8)
    # EXIF Orientation=6：顯示時順時針轉 90°；因此先逆時針旋轉像素
    stored = img.transpose(Image.ROTATE_90)
    exif = stored.getexif()
    exif[274] = 6
    path = os.path.join(OUT, name)
    stored.save(path, "JPEG", quality=88, exif=exif)
    print("wrote", path, "stored size", stored.size)
    return path


if __name__ == "__main__":
    main()
