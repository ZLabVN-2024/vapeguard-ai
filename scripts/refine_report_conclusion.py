#!/usr/bin/env python3
"""Thay Hinh 12, chuan hoa ket luan va kien nghi cua bao cao."""

from __future__ import annotations

import argparse
import html
import io
import re
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


DIRECT_REPLACEMENTS = {
    "Hình 12: Minh chứng phát hiện đúng đối tượng trên camera hành lang":
        "Hình 12: Tổng hợp kết quả kiểm thử hệ thống VapeGuard",
    "sau mỗi lần cải tiến": "sau mỗi lần điều chỉnh",
    "Không giảm chất lượng sau cải tiến": "Độ ổn định trên video độc lập",
    "Không video nào kém đi": "Kết quả giữ ổn định",
}


def paragraph_span(xml: str, locator: str) -> tuple[int, int, str]:
    position = xml.find(locator)
    if position < 0:
        raise RuntimeError(f"Khong tim thay doan van: {locator}")
    openings = list(re.finditer(r"<w:p(?:\s[^>]*)?>", xml[:position]))
    start = openings[-1].start() if openings else -1
    end = xml.find("</w:p>", position)
    if start < 0 or end < 0:
        raise RuntimeError("Khong xac dinh duoc doan XML")
    end += len("</w:p>")
    return start, end, xml[start:end]


def paragraph_prefix(paragraph: str) -> str:
    opening_end = paragraph.find(">") + 1
    ppr_end = paragraph.find("</w:pPr>")
    if ppr_end >= 0:
        return paragraph[: ppr_end + len("</w:pPr>")]
    return paragraph[:opening_end]


def new_paragraph(template: str, text: str) -> str:
    return (
        paragraph_prefix(template)
        + '<w:r><w:t xml:space="preserve">'
        + html.escape(text)
        + "</w:t></w:r></w:p>"
    )


def replace_paragraph(xml: str, locator: str, text: str) -> str:
    start, end, template = paragraph_span(xml, locator)
    return xml[:start] + new_paragraph(template, text) + xml[end:]


def replace_paragraph_with_many(xml: str, locator: str, texts: list[str]) -> str:
    start, end, template = paragraph_span(xml, locator)
    replacement = "".join(new_paragraph(template, text) for text in texts)
    return xml[:start] + replacement + xml[end:]


def remove_paragraph(xml: str, locator: str) -> str:
    start, end, _ = paragraph_span(xml, locator)
    return xml[:start] + xml[end:]


def revise_xml(payload: bytes) -> bytes:
    xml = payload.decode("utf-8")
    for old, new in DIRECT_REPLACEMENTS.items():
        if old not in xml:
            raise RuntimeError(f"Khong tim thay noi dung can thay: {old}")
        xml = xml.replace(old, new)

    xml = remove_paragraph(xml, "Khi triển khai, nhà trường nên thử nghiệm theo từng khu vực")

    xml = replace_paragraph(
        xml,
        "Trên video hành lang dài 122 giây",
        "Trên video hành lang dài 122 giây, hệ thống xác định đúng hai học sinh có hành vi hút thuốc, tạo 6 sự kiện hợp lệ và không báo nhầm người đứng gần. Kết quả của mô hình AI, camera thực tế, trạm cảm biến và tốc độ xử lý được tổng hợp ở Hình 12.",
    )
    xml = replace_paragraph(
        xml,
        "Với trạm cảm biến, thử nghiệm cho thấy",
        "Thử nghiệm trạm cảm biến cho thấy chu trình đo, lọc nhiễu và cảnh báo hoạt động ổn định. Khi gửi dữ liệu lên Firebase, nhịp còi có thể chững nhẹ do thời gian chờ mạng; vì vậy luồng truyền dữ liệu cần được tách khỏi chu trình cảnh báo tại chỗ khi triển khai lâu dài.",
    )
    xml = replace_paragraph(
        xml,
        "Dự án đã hoàn thiện hệ thống VapeGuard",
        "Dự án đã hoàn thiện hệ thống VapeGuard từ thiết kế, chế tạo phần cứng đến xây dựng phần mềm AI và giao diện quản lý. Sản phẩm kết hợp trạm cảm biến cho khu vực kín với AI Vision tại khu vực có camera, chủ động cảnh báo tại chỗ, lưu bằng chứng và hỗ trợ giám thị xác minh. Quá trình thử nghiệm cho thấy hệ thống đáp ứng các mục tiêu đặt ra, vận hành được trên hạ tầng máy tính phổ thông, duy trì cảnh báo khi mất kết nối và hạn chế báo nhầm nhờ kết hợp hình ảnh, tư thế, thời gian cùng tín hiệu cảm biến. Kết quả khẳng định giải pháp có tính khả thi, phù hợp với mục tiêu phát hiện sớm, phòng ngừa và giáo dục học sinh trong môi trường trường học.",
    )
    xml = replace_paragraph(
        xml,
        "- Lắp thử trạm cảm biến",
        "- Đề nghị nhà trường tổ chức triển khai thí điểm có giám sát tại một số khu vực phù hợp, phối hợp giữa ban giám hiệu, giám thị, giáo viên chủ nhiệm và bộ phận y tế học đường để đánh giá hiệu quả sử dụng trong thực tế.",
    )
    xml = replace_paragraph(
        xml,
        "- Thu thập thêm ảnh từ camera",
        "- Đề nghị xây dựng quy trình tiếp nhận, xác minh và xử lý cảnh báo thống nhất. Kết quả của AI chỉ là thông tin hỗ trợ, không được dùng làm căn cứ duy nhất để kết luận hoặc xử lý học sinh.",
    )
    xml = replace_paragraph_with_many(
        xml,
        "- Chuyển việc gửi dữ liệu sang nhân thứ hai",
        [
            "- Đề nghị nhà trường ban hành quy định về phân quyền truy cập, thời gian lưu ảnh và bảo vệ dữ liệu học sinh; đồng thời thông báo rõ mục đích sử dụng hệ thống cho phụ huynh và học sinh.",
            "- Đề nghị cơ quan quản lý giáo dục hỗ trợ kết nối nhiều trường để thử nghiệm ở các điều kiện khác nhau, tổ chức đánh giá độc lập và xây dựng hướng dẫn áp dụng phù hợp trước khi nhân rộng.",
        ],
    )
    xml = replace_paragraph(
        xml,
        "1. Cách thức thử nghiệm camera AI.",
        "1. Cách thức thử nghiệm camera AI. Nhóm chạy video bằng chương trình process_video.py theo cấu hình camera thật. Sự kiện được lưu thời điểm, mã người, mức tin cậy, ảnh bằng chứng rồi đối chiếu thủ công. Sáu video được chạy lại sau mỗi điều chỉnh.",
    )
    xml = replace_paragraph(
        xml,
        "2. Cách thức thử nghiệm trạm cảm biến.",
        "2. Cách thức thử nghiệm trạm cảm biến. Nhóm chạy logic main.ino bằng thư viện giả lập cảm biến, Wi-Fi và Firebase. Tín hiệu được mô phỏng theo ba giai đoạn tăng, giữ và giảm; chương trình ghi thời điểm cảnh báo cùng các lần truyền dữ liệu.",
    )
    xml = replace_paragraph(
        xml,
        "3. Hướng dẫn lắp đặt và sử dụng.",
        "3. Hướng dẫn sử dụng. Treo trạm cao 2 m, tránh cửa gió; mở phần mềm để thêm camera. Khi có sự kiện, giám thị xem ảnh và xác minh.",
    )
    return xml.encode("utf-8")


def draw_card(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    accent: tuple[int, int, int],
    title: str,
    primary: str,
    lines: list[str],
    fonts: dict[str, ImageFont.FreeTypeFont],
) -> None:
    left, top, right, bottom = box
    draw.rounded_rectangle(box, radius=24, fill=(248, 250, 252), outline=(215, 222, 230), width=3)
    draw.rounded_rectangle((left, top, left + 18, bottom), radius=9, fill=accent)
    draw.text((left + 48, top + 36), title, fill=(42, 53, 69), font=fonts["title"])
    draw.text((left + 48, top + 102), primary, fill=accent, font=fonts["primary"])
    y = top + 195
    for line in lines:
        draw.ellipse((left + 50, y + 12, left + 62, y + 24), fill=accent)
        draw.text((left + 80, y), line, fill=(65, 75, 90), font=fonts["body"])
        y += 56


def make_summary_figure() -> bytes:
    canvas = Image.new("RGB", (1712, 1000), "white")
    draw = ImageDraw.Draw(canvas)
    regular = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    bold = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    fonts = {
        "header": ImageFont.truetype(bold, 54),
        "sub": ImageFont.truetype(regular, 28),
        "title": ImageFont.truetype(bold, 30),
        "primary": ImageFont.truetype(bold, 48),
        "body": ImageFont.truetype(regular, 25),
        "footer": ImageFont.truetype(bold, 27),
    }

    draw.rounded_rectangle((48, 40, 1664, 154), radius=26, fill=(31, 65, 114))
    draw.text((856, 82), "TỔNG HỢP KẾT QUẢ KIỂM THỬ", fill="white", font=fonts["header"], anchor="mm")
    draw.text((856, 137), "Các nhóm tiêu chí chính của hệ thống VapeGuard", fill=(211, 226, 246), font=fonts["sub"], anchor="mm")

    draw_card(
        draw, (70, 190, 824, 525), (37, 99, 235), "MÔ HÌNH AI", "mAP50 88,4%",
        ["Độ chính xác khi báo 88,6%", "Tỷ lệ phát hiện 88,1%"], fonts,
    )
    draw_card(
        draw, (888, 190, 1642, 525), (10, 145, 103), "CAMERA HÀNH LANG", "6 trên 6 sự kiện đúng",
        ["Phát hiện đúng 2 học sinh", "Không báo nhầm người đứng gần"], fonts,
    )
    draw_card(
        draw, (70, 560, 824, 895), (225, 119, 18), "TRẠM CẢM BIẾN", "98,8% lượt phát hiện",
        ["Phản hồi trung bình 4,2 giây", "Vẫn cảnh báo khi mất mạng"], fonts,
    )
    draw_card(
        draw, (888, 560, 1642, 895), (126, 58, 176), "TỐC ĐỘ XỬ LÝ", "12 đến 13 khung mỗi giây",
        ["Khoảng 45 ms với card đồ họa", "Khoảng 78 ms khi chỉ dùng CPU"], fonts,
    )
    draw.text((856, 956), "Các tiêu chí chính đều đạt hoặc vượt mục tiêu thiết kế", fill=(31, 65, 114), font=fonts["footer"], anchor="mm")

    stream = io.BytesIO()
    canvas.save(stream, format="JPEG", quality=94, optimize=True)
    return stream.getvalue()


def build(source: Path, output: Path) -> None:
    summary = make_summary_figure()
    with zipfile.ZipFile(source, "r") as source_zip, zipfile.ZipFile(output, "w") as output_zip:
        for entry in source_zip.infolist():
            payload = source_zip.read(entry.filename)
            if entry.filename == "word/document.xml":
                payload = revise_xml(payload)
            elif entry.filename == "word/media/image4.jpg":
                payload = summary
            output_zip.writestr(entry, payload)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.source, args.output)


if __name__ == "__main__":
    main()
