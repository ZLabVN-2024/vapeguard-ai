#!/usr/bin/env python3
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image, ImageChops, ImageOps


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "Bao_Cao_KHKT_Chi_Tuyen.docx"
OUTPUT = ROOT / "Bao_Cao_KHKT_Chi_Tuyen_chinh_sua_4.docx"
ASSETS = ROOT / "assets" / "report_components"


REPLACEMENTS = {
    "word/media/image3.png": (ASSETS / "esp32_devkit_photo.jpg", None),
    "word/media/image4.png": (ASSETS / "mp135.png", (235, 205, 815, 805)),
    "word/media/image5.png": (ASSETS / "mq135.jpg", (85, 85, 915, 915)),
    "word/media/image6.png": (ASSETS / "lcd20x4.webp", None),
    "word/media/image9.png": (ASSETS / "logitech_c270.png", None),
}


def flatten_to_white(image: Image.Image) -> Image.Image:
    rgba = image.convert("RGBA")
    background = Image.new("RGBA", rgba.size, "white")
    background.alpha_composite(rgba)
    return background.convert("RGB")


def trim_white(image: Image.Image, tolerance: int = 12) -> Image.Image:
    rgb = flatten_to_white(image)
    background = Image.new("RGB", rgb.size, "white")
    difference = ImageChops.difference(rgb, background).convert("L")
    mask = difference.point(lambda value: 255 if value > tolerance else 0)
    bbox = mask.getbbox()
    if not bbox:
        return rgb
    left, top, right, bottom = bbox
    padding = max(4, int(min(rgb.size) * 0.02))
    left = max(0, left - padding)
    top = max(0, top - padding)
    right = min(rgb.width, right + padding)
    bottom = min(rgb.height, bottom + padding)
    return rgb.crop((left, top, right, bottom))


def make_card(source: Path, crop=None, size=(520, 390)) -> bytes:
    with Image.open(source) as image:
        image.load()
        if crop:
            image = image.crop(crop)
        image = trim_white(image)
        canvas = Image.new("RGB", size, "white")
        fitted = ImageOps.contain(image, (size[0] - 20, size[1] - 20), Image.Resampling.LANCZOS)
        x = (size[0] - fitted.width) // 2
        y = (size[1] - fitted.height) // 2
        canvas.paste(fitted, (x, y))
        output = BytesIO()
        canvas.save(output, format="PNG", optimize=True)
        return output.getvalue()


def main() -> None:
    missing = [str(path) for path, _ in REPLACEMENTS.values() if not path.exists()]
    if missing:
        raise FileNotFoundError("Missing assets: " + ", ".join(missing))

    cards = {name: make_card(path, crop) for name, (path, crop) in REPLACEMENTS.items()}

    with ZipFile(SOURCE, "r") as source_zip, ZipFile(OUTPUT, "w", ZIP_DEFLATED) as output_zip:
        for item in source_zip.infolist():
            data = source_zip.read(item.filename)
            if item.filename in cards:
                data = cards[item.filename]
            elif item.filename == "word/document.xml":
                text = data.decode("utf-8")
                text = text.replace(
                    "Bảng 5: Danh mục các thiết bị",
                    "Bảng 5: Danh mục thiết bị và hình ảnh tham khảo",
                )
                data = text.encode("utf-8")
            output_zip.writestr(item, data)

    print(OUTPUT)


if __name__ == "__main__":
    main()
