#!/usr/bin/env python3
"""Hoan thien bao cao Word ma khong lam thay doi cau truc dan trang."""

from __future__ import annotations

import argparse
import io
import zipfile
from pathlib import Path

from PIL import Image


TEXT_REPLACEMENTS = {
    "DỰ ÁN KĨ THUẬT": "DỰ ÁN KỸ THUẬT",
    "PHẦN V. KẾT LUẬN VÀ HƯỚNG PHÁT TRIỂN": "PHẦN V: KẾT LUẬN VÀ HƯỚNG PHÁT TRIỂN",
    "a. Thiết kế mô phỏng 3D": "a. Mặt trước và kích thước thiết kế",
    "b. Ảnh thực tế sản phẩm": "b. Cấu tạo lắp ráp và vị trí lắp đặt",
    **{f"Hình ảnh {number:02d}": f"Hình {number}" for number in range(1, 13)},
}


def replace_document_text(xml: bytes) -> bytes:
    text = xml.decode("utf-8")
    for old, new in TEXT_REPLACEMENTS.items():
        count = text.count(old)
        if count == 0:
            raise RuntimeError(f"Khong tim thay noi dung can chuan hoa: {old}")
        text = text.replace(old, new)
    return text.encode("utf-8")


def encode_png(image: Image.Image) -> bytes:
    output = io.BytesIO()
    image.save(output, format="PNG", optimize=True)
    return output.getvalue()


def fit_on_canvas(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    fitted = image.copy()
    fitted.thumbnail(size, Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", size, "white")
    canvas.paste(fitted, ((size[0] - fitted.width) // 2, (size[1] - fitted.height) // 2))
    return canvas


def prepare_product_images(path: Path) -> tuple[bytes, bytes]:
    with Image.open(path) as image:
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, "white")
        background.paste(rgba, mask=rgba.getchannel("A"))

        design_crop = background.crop((0, 0, 282, 150))
        design = fit_on_canvas(design_crop, (456, 309))

        assembly_crop = background.crop((0, 142, 332, 264))
        installed_crop = background.crop((324, 142, 456, 264))
        assembly = Image.new("RGB", (456, 309), "white")
        assembly_main = fit_on_canvas(assembly_crop, (430, 185))
        installed = fit_on_canvas(installed_crop, (170, 114))
        assembly.paste(assembly_main, (13, 4))
        assembly.paste(installed, (143, 192))
        return encode_png(design), encode_png(assembly)


def build_report(source: Path, output: Path, product_image: Path) -> None:
    design_png, assembly_png = prepare_product_images(product_image)
    output.parent.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(source, "r") as source_zip:
        entries = source_zip.infolist()
        with zipfile.ZipFile(output, "w") as output_zip:
            for entry in entries:
                payload = source_zip.read(entry.filename)
                if entry.filename == "word/document.xml":
                    payload = replace_document_text(payload)
                elif entry.filename == "word/media/image11.png":
                    payload = design_png
                elif entry.filename == "word/media/image12.png":
                    payload = assembly_png
                output_zip.writestr(entry, payload)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("product_image", type=Path)
    args = parser.parse_args()
    build_report(args.source, args.output, args.product_image)


if __name__ == "__main__":
    main()
