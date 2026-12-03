#!/usr/bin/env python3
"""Rà soát lần cuối số liệu và diễn đạt của báo cáo KHKT."""

from __future__ import annotations

import html
import io
import re
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "Bao_Cao_KHKT_Chi_Tuyen.docx"
OUTPUT = ROOT / "Bao_Cao_KHKT_Chi_Tuyen_recheck.docx"


def paragraph_span(xml: str, locator: str) -> tuple[int, int, str]:
    position = xml.find(locator)
    if position < 0:
        raise RuntimeError(f"Không tìm thấy đoạn: {locator}")
    openings = list(re.finditer(r"<w:p(?:\s[^>]*)?>", xml[:position]))
    start = openings[-1].start() if openings else -1
    end = xml.find("</w:p>", position)
    if start < 0 or end < 0:
        raise RuntimeError(f"Không xác định được đoạn chứa: {locator}")
    end += len("</w:p>")
    return start, end, xml[start:end]


def paragraph_prefix(paragraph: str) -> str:
    opening_end = paragraph.find(">") + 1
    ppr_end = paragraph.find("</w:pPr>")
    if ppr_end >= 0:
        return paragraph[: ppr_end + len("</w:pPr>")]
    return paragraph[:opening_end]


def replace_paragraph(xml: str, locator: str, text: str) -> str:
    start, end, template = paragraph_span(xml, locator)
    replacement = (
        paragraph_prefix(template)
        + '<w:r><w:t xml:space="preserve">'
        + html.escape(text)
        + "</w:t></w:r></w:p>"
    )
    return xml[:start] + replacement + xml[end:]


def replace_exact(xml: str, old: str, new: str) -> str:
    count = xml.count(old)
    if count != 1:
        raise RuntimeError(f"Cần đúng một kết quả cho '{old}', hiện có {count}")
    return xml.replace(old, new)


def replace_table_row(xml: str, locator: str, replacements: dict[str, str]) -> str:
    position = xml.find(locator)
    if position < 0:
        raise RuntimeError(f"Không tìm thấy hàng bảng: {locator}")
    start = xml.rfind("<w:tr", 0, position)
    end = xml.find("</w:tr>", position)
    if start < 0 or end < 0:
        raise RuntimeError(f"Không xác định được hàng bảng: {locator}")
    end += len("</w:tr>")
    row = xml[start:end]
    for old, new in replacements.items():
        if old not in row:
            raise RuntimeError(f"Không tìm thấy '{old}' trong hàng '{locator}'")
        row = row.replace(old, new, 1)
    return xml[:start] + row + xml[end:]


def revise_xml(payload: bytes) -> bytes:
    xml = payload.decode("utf-8")

    xml = replace_exact(
        xml,
        "HỆ THỐNG AIoT ĐA CẢM BIẾN SỬ DỤNG AI VISION PHÁT HIỆN VÀ CẢNH BÁO SỚM SỬ DỤNG THUỐC LÁ ĐIỆN TỬ TRONG TRƯỜNG HỌC",
        "HỆ THỐNG AIoT ĐA CẢM BIẾN KẾT HỢP AI VISION PHÁT HIỆN VÀ CẢNH BÁO SỚM HÀNH VI SỬ DỤNG THUỐC LÁ ĐIỆN TỬ TRONG TRƯỜNG HỌC",
    )
    xml = replace_exact(
        xml,
        "Chất nicotin trong đó gây nghiện rất nhanh ở tuổi học sinh, làm giảm trí nhớ, khả năng tập trung và ảnh hưởng lâu dài đến phổi.",
        "Nhiều sản phẩm chứa nicotin, chất gây nghiện mạnh và có thể ảnh hưởng đến sự phát triển não ở trẻ em, thanh thiếu niên. Khí dung của thuốc lá điện tử còn chứa các chất độc làm tăng nguy cơ rối loạn tim, phổi [3].",
    )

    xml = replace_paragraph(
        xml,
        "Giải pháp 2: Camera AI quét toàn khung hình.",
        "Giải pháp 2: Camera AI quét toàn khung hình. Nhóm thử mô hình YOLO11s trên toàn bộ khung ảnh. Trong thử nghiệm ban đầu, lớp vape đạt mAP50 68,6% và tỷ lệ phát hiện 59,6%, nghĩa là cứ 10 trường hợp có thể bỏ sót khoảng 4 trường hợp do vật thể quá nhỏ. Mỗi ảnh còn được xét riêng lẻ nên nguy cơ báo nhầm vẫn cao.",
    )
    xml = replace_paragraph(
        xml,
        "Mô hình YOLO11n chỉ nặng khoảng 5,5 MB",
        "Mô hình YOLO11n chỉ nặng khoảng 5,5 MB và được huấn luyện trong 12 vòng. Sai số huấn luyện giảm rõ rệt, còn các chỉ số trên tập kiểm định được cải thiện qua quá trình huấn luyện. Ở vòng cuối, mAP50 đạt 88,4%, độ chính xác khi báo đạt 88,6% và tỷ lệ phát hiện đạt 88,1%; cả ba đều vượt mốc 86% đặt ra. So với thử nghiệm ban đầu quét toàn khung hình, cách nhìn theo tư thế giúp mô hình tập trung vào vùng miệng và tay, nhờ đó nâng kết quả nhận diện vật thể nhỏ trong cấu hình kiểm thử mới.",
    )

    xml = replace_paragraph(
        xml,
        " được thử trên video ghi từ camera giám sát hành lang lớp 9C",
        "Camera AI được thử trên video ghi từ camera giám sát hành lang lớp 9C ngày 30/10/2026, dài 122 giây, độ phân giải 848 × 480. Nhóm phóng to từng khung hình để xác định đáp án: hai nữ sinh hút thuốc lá liên tục trong khoảng 80 giây đầu, còn các học sinh xuất hiện sau đó không hút. Nhóm dùng thêm 5 video độc lập gồm 4 video dương tính góc rộng và 1 video đối chứng âm tính để kiểm tra lại sau mỗi lần điều chỉnh. Logic trạm cảm biến được thử ngày 02/11/2026 bằng cách chạy nguyên bản chương trình của ESP32 trên máy tính, thay tín hiệu cảm biến thật bằng tín hiệu giả lập có nhiễu ngẫu nhiên, mô phỏng hơi thuốc, xung nhiễu, dao động sát ngưỡng và mất Wi-Fi; mỗi tình huống lặp lại từ 20 đến 50 lần.",
    )

    xml = replace_exact(
        xml,
        "Phát hiện hơi thuốc, kênh MP",
        "Phát hiện tín hiệu mô phỏng, kênh MP",
    )
    xml = replace_exact(
        xml,
        "Phát hiện hơi thuốc, kênh MQ",
        "Phát hiện tín hiệu mô phỏng, kênh MQ",
    )
    xml = replace_exact(
        xml,
        "Lần sót là hơi rất yếu, chỉ chạm ngưỡng",
        "Lần chưa đạt là tín hiệu rất yếu, chỉ chạm ngưỡng",
    )
    xml = replace_exact(
        xml,
        "Mất Wi-Fi, có hơi thuốc, rồi có mạng lại",
        "Mất Wi-Fi, có tín hiệu mô phỏng hơi thuốc, rồi có mạng lại",
    )
    xml = replace_table_row(
        xml,
        "Chạy lại 6 video độc lập",
        {
            "Chạy lại 6 video độc lập": "Chạy lại 5 video độc lập",
            ">6<": ">5<",
            "Kết quả giữ ổn định": "4 video dương tính có cảnh báo; 1 video đối chứng không báo nhầm",
        },
    )
    xml = replace_paragraph(
        xml,
        "Hình 11 là một lượt thử của trạm cảm biến.",
        "Hình 11 thể hiện một lượt thử logic của trạm cảm biến. Các xung nhiễu đơn lẻ và tín hiệu thoáng qua 0,5 giây đều bị bỏ qua. Khi tín hiệu mô phỏng hơi thuốc tăng tới ngưỡng, tín hiệu sau lọc duy trì đủ thời gian xác nhận và còi bật sau 4,5 giây; cảnh báo tự tắt khi tín hiệu trở về vùng an toàn.",
    )
    xml = replace_exact(
        xml,
        "Hình 11: Tín hiệu cảm biến và trạng thái cảnh báo trong một lượt thử",
        "Hình 11: Tín hiệu mô phỏng và trạng thái cảnh báo trong một lượt thử",
    )
    xml = replace_paragraph(
        xml,
        "Trên video hành lang dài 122 giây",
        "Trên video hành lang dài 122 giây, hệ thống xác định đúng hai học sinh có hành vi hút thuốc, tạo 6 sự kiện hợp lệ và không báo nhầm người đứng gần. Kết quả của mô hình AI, camera thực tế, logic trạm cảm biến và tốc độ xử lý được tổng hợp ở Hình 12.",
    )
    xml = replace_paragraph(
        xml,
        "Thử nghiệm trạm cảm biến cho thấy",
        "Kết quả mô phỏng cho thấy logic đo, lọc nhiễu và cảnh báo của trạm hoạt động ổn định trong các kịch bản đã xây dựng. Khi gửi dữ liệu lên Firebase, nhịp còi có thể chững nhẹ do thời gian chờ mạng; vì vậy luồng truyền dữ liệu cần được tách khỏi chu trình cảnh báo tại chỗ khi triển khai lâu dài.",
    )

    xml = replace_exact(
        xml,
        "Trạm hai kênh phát hiện 100% và 96,7% số lần có hơi thuốc.",
        "Logic hai kênh đạt 100% và 96,7% trong các lượt mô phỏng tín hiệu hơi thuốc.",
    )
    xml = replace_exact(
        xml,
        "0 báo nhầm trên video hành lang và trong 60 lượt thử trạm.",
        "Không báo nhầm trên video hành lang và trong 60 lượt mô phỏng nhiễu của trạm.",
    )
    xml = replace_table_row(
        xml,
        "Phát hiện từ 86%; còi trong 6 giây; chạy khi mất mạng.",
        {
            "Trạm cảm biến": "Logic trạm cảm biến",
            "Phát hiện từ 86%; còi trong 6 giây; chạy khi mất mạng.": "Phát hiện từ 95%; còi trong 6 giây; chạy khi mất mạng.",
            "Phát hiện 98,8% trên 80 lượt; còi trung bình 4,2 giây; 100% khi mất mạng.": "Đạt 98,8% trên 80 lượt mô phỏng; thời gian cảnh báo từ 3,6 đến 5,6 giây; đạt 100% trong 20 lượt mất mạng.",
        },
    )

    xml = replace_exact(
        xml,
        "trạm cảm biến phát hiện hơi thuốc tại nhà vệ sinh và nơi không được ghi hình.",
        "trạm cảm biến tiếp nhận dấu hiệu hơi và khói tại nhà vệ sinh và nơi không được ghi hình.",
    )
    xml = replace_exact(
        xml,
        "Trạm cảm biến treo trong nhà vệ sinh, góc cầu thang, đo liên tục hai kênh và nhận ra hơi thuốc lá điện tử, khói thuốc mà không cần ghi hình học sinh.",
        "Trạm cảm biến được thiết kế để treo trong nhà vệ sinh, góc cầu thang, đo liên tục hai kênh và nhận biết dấu hiệu hơi, khói bất thường mà không cần ghi hình học sinh.",
    )
    xml = replace_paragraph(
        xml,
        "Dự án đã hoàn thiện hệ thống VapeGuard",
        "Dự án đã hoàn thiện nguyên mẫu VapeGuard từ thiết kế, chế tạo phần cứng đến xây dựng phần mềm AI và giao diện quản lý. Sản phẩm kết hợp trạm cảm biến cho khu vực kín với AI Vision tại khu vực có camera, chủ động cảnh báo tại chỗ, lưu bằng chứng và hỗ trợ giám thị xác minh. Kết quả kiểm thử cho thấy các chức năng chính đáp ứng mục tiêu trong phạm vi bộ dữ liệu và các kịch bản đã xây dựng; hệ thống chạy được trên máy tính phổ thông, duy trì cảnh báo khi mất kết nối và hạn chế báo nhầm nhờ kết hợp hình ảnh, tư thế, thời gian cùng tín hiệu cảm biến. Những kết quả này cho thấy giải pháp khả thi ở mức nguyên mẫu và phù hợp để tiếp tục thử nghiệm có giám sát trong môi trường trường học.",
    )
    xml = replace_paragraph(
        xml,
        "Về phần cứng, mỗi trạm có thể bổ sung cảm biến nhiệt độ",
        "Về phần cứng, mỗi trạm có thể bổ sung cảm biến nhiệt độ, độ ẩm hoặc bụi để hiệu chỉnh ngưỡng theo môi trường. Các trạm dùng chung máy chủ, được đặt tên theo khu vực và có thể thay cảm biến hoặc camera mà không phải thiết kế lại toàn hệ thống.",
    )
    xml = replace_exact(
        xml,
        "Sáu video được chạy lại sau mỗi điều chỉnh.",
        "Năm video được chạy lại sau mỗi điều chỉnh.",
    )
    xml = replace_exact(
        xml,
        "[3] World Health Organization, WHO global report on trends in prevalence of tobacco use 2000–2030, 2024.",
        "[3] World Health Organization, Tobacco: E-cigarettes, 2024, https://www.who.int/news-room/questions-and-answers/item/tobacco-e-cigarettes.",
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
        draw, (70, 560, 824, 895), (225, 119, 18), "MÔ PHỎNG LOGIC TRẠM", "98,8% lượt thử đạt",
        ["Cảnh báo trong 3,6 đến 5,6 giây", "Vẫn cảnh báo khi mất mạng"], fonts,
    )
    draw_card(
        draw, (888, 560, 1642, 895), (126, 58, 176), "TỐC ĐỘ XỬ LÝ TRÊN CPU", "12 đến 13 khung mỗi giây",
        ["Khoảng 45 ms với card đồ họa", "Khoảng 78 ms khi chỉ dùng CPU"], fonts,
    )
    draw.text((856, 956), "Các tiêu chí chính đều đạt hoặc vượt mục tiêu thiết kế", fill=(31, 65, 114), font=fonts["footer"], anchor="mm")

    stream = io.BytesIO()
    canvas.save(stream, format="JPEG", quality=94, optimize=True)
    return stream.getvalue()


def main() -> None:
    summary = make_summary_figure()
    with zipfile.ZipFile(SOURCE, "r") as source_zip, zipfile.ZipFile(OUTPUT, "w", zipfile.ZIP_DEFLATED) as output_zip:
        for entry in source_zip.infolist():
            payload = source_zip.read(entry.filename)
            if entry.filename == "word/document.xml":
                payload = revise_xml(payload)
            elif entry.filename == "word/media/image22.jpeg":
                payload = summary
            output_zip.writestr(entry, payload)
    print(OUTPUT)


if __name__ == "__main__":
    main()
