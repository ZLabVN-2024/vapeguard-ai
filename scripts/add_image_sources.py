#!/usr/bin/env python3
"""Bổ sung nguồn ảnh ngắn gọn vào chú thích hình của báo cáo."""

from __future__ import annotations

import html
import re
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "Bao_Cao_KHKT_Chi_Tuyen.docx"
OUTPUT = ROOT / "Bao_Cao_KHKT_Chi_Tuyen_bo_sung_nguon_anh.docx"


ANNOTATIONS = {
    "Hình 1: Sơ đồ khối chức năng và kiến trúc ba tầng của hệ thống VapeGuard":
        "Học sinh vẽ bằng phần mềm",
    "Hình 2: Sơ đồ kết nối mạch trạm cảm biến":
        "Học sinh vẽ bằng phần mềm",
    "Hình 3: Thiết kế và sản phẩm trạm cảm biến VapeGuard":
        "Học sinh tự thiết kế, tự chụp",
    "Hình 4: Quy trình chế tạo phần cứng và xây dựng phần mềm AI":
        "Học sinh vẽ bằng phần mềm",
    "Hình 5: Nguyên lý xử lý tín hiệu và cảnh báo của trạm cảm biến":
        "Học sinh vẽ bằng phần mềm",
    "Hình 6: Các bước xử lý của camera AI trên khung hình thật từ camera hành lang":
        "Học sinh xử lý từ video thử nghiệm",
    "Hình 7: Một số ảnh trong bộ dữ liệu đã gán nhãn vape, cigarette và smoke":
        "Dữ liệu Internet, học sinh huấn luyện",
    "Hình 8: Phân bố nhãn và quá trình huấn luyện mô hình qua 12 vòng":
        "Học sinh huấn luyện bằng phần mềm",
    "Hình 9: Giao diện giám sát và danh sách sự kiện vi phạm":
        "Học sinh tự chụp",
    "Hình 10: Một số chức năng trên giao diện quản lý":
        "Học sinh tự chụp",
    "Hình 11: Tín hiệu mô phỏng và trạng thái cảnh báo trong một lượt thử":
        "Học sinh mô phỏng bằng phần mềm",
    "Hình 12: Tổng hợp kết quả kiểm thử hệ thống VapeGuard":
        "Học sinh tổng hợp bằng phần mềm",
    "Bảng 5: Danh mục thiết bị và hình ảnh tham khảo":
        "Ảnh linh kiện tham khảo từ Internet",
}


def paragraph_span(xml: str, locator: str) -> tuple[int, int, str]:
    position = xml.find(locator)
    if position < 0:
        raise RuntimeError(f"Không tìm thấy chú thích: {locator}")
    openings = list(re.finditer(r"<w:p(?:\s[^>]*)?>", xml[:position]))
    start = openings[-1].start() if openings else -1
    end = xml.find("</w:p>", position)
    if start < 0 or end < 0:
        raise RuntimeError(f"Không xác định được đoạn chứa: {locator}")
    end += len("</w:p>")
    return start, end, xml[start:end]


def add_annotation(xml: str, locator: str, annotation: str) -> str:
    start, end, paragraph = paragraph_span(xml, locator)
    if annotation in paragraph:
        return xml
    run = (
        "<w:r><w:rPr><w:i/><w:iCs/><w:sz w:val=\"15\"/>"
        "<w:szCs w:val=\"15\"/></w:rPr>"
        '<w:t xml:space="preserve"> '
        + html.escape(f"({annotation})")
        + "</w:t></w:r>"
    )
    paragraph = paragraph[:-len("</w:p>")] + run + "</w:p>"
    return xml[:start] + paragraph + xml[end:]


def revise_xml(payload: bytes) -> bytes:
    xml = payload.decode("utf-8")
    for caption, annotation in ANNOTATIONS.items():
        xml = add_annotation(xml, caption, annotation)
    return xml.encode("utf-8")


def main() -> None:
    with zipfile.ZipFile(SOURCE, "r") as source_zip, zipfile.ZipFile(OUTPUT, "w", zipfile.ZIP_DEFLATED) as output_zip:
        for entry in source_zip.infolist():
            payload = source_zip.read(entry.filename)
            if entry.filename == "word/document.xml":
                payload = revise_xml(payload)
            output_zip.writestr(entry, payload)
    print(OUTPUT)


if __name__ == "__main__":
    main()
