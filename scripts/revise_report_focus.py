#!/usr/bin/env python3
"""Dieu chinh bao cao theo huong nhan manh che tao va ket qua thuc hien."""

from __future__ import annotations

import argparse
import html
import io
import re
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps


REPLACEMENTS = {
    "Hình 12: Kết quả trên video camera hành lang trước và sau cải tiến":
        "Hình 12: Minh chứng phát hiện đúng đối tượng trên camera hành lang",
    "Khi phân tích phiên bản đầu, nhóm tìm ra ba lý do camera AI bỏ sót. Thứ nhất, điếu thuốc trên camera chỉ rộng khoảng 2 × 10 điểm ảnh, mô hình nhìn thấy nhưng chưa đủ tự tin nên bị bộ lọc loại bỏ. Thứ hai, những chỗ mô hình tự tin nhất lại là cánh tay, cổ áo, mép cột. Thứ ba, khi đông người, điếu thuốc của một em bị tính cho cả em đứng phía sau. Nhóm đã điều chỉnh bốn điểm: cắt vùng miệng và tay theo chiều cao từng người; bù mức tin cậy cho người đứng xa; loại các vùng quá to so với bờ vai; mỗi vật thể chỉ tính cho một người. Nhóm cũng thử phóng to ảnh nhiều hơn nữa, cách này tốt với video hành lang nhưng làm kém đi ở video khác nên đã bị loại.":
        "Quá trình tối ưu tập trung vào ba khó khăn của camera trường học: vật thể chỉ rộng khoảng 2 × 10 điểm ảnh, góc nhìn từ trên cao và nhiều học sinh đứng gần nhau. Nhóm cắt vùng miệng và tay theo chiều cao từng người, phóng vùng cần quan sát, loại các vùng quá lớn so với bờ vai và chỉ gán mỗi vật thể cho một người. Sau mỗi điều chỉnh, toàn bộ video thử được chạy lại để kiểm tra độ ổn định, tránh cải thiện một tình huống nhưng làm giảm chất lượng ở tình huống khác.",
    "4.2. Khả năng áp dụng thực tế": "4.2. Khả năng áp dụng và mở rộng",
    "PHẦN IV: TÍNH SÁNG TẠO VÀ KHẢ NĂNG ÁP DỤNG": "PHẦN IV: TÍNH MỚI, SÁNG TẠO VÀ KHẢ NĂNG ÁP DỤNG",
    "Phiên bản cũ và mới cùng chạy trên 6 video để so sánh.":
        "Sau mỗi lần điều chỉnh, cả 6 video đều được chạy lại để kiểm tra độ ổn định.",
    "Khi triển khai, nhà trường nên bắt đầu ở một khu vực, thông báo rõ cho học sinh, phụ huynh và chỉ bật gợi ý tên khi có sự đồng ý.":
        "Khi triển khai, nhà trường nên thử nghiệm theo từng khu vực, thông báo rõ cho học sinh và phụ huynh. Camera không đặt trong nhà vệ sinh; dữ liệu chỉ dùng để xác minh và được phân quyền phù hợp.",
}


PROCESS_OLD = (
    "Chương trình ESP32 đã biên dịch và nạp thành công; mỗi giây trạm in ra số đo tức thời, số đo đã lọc, ngưỡng và trạng thái để nhóm theo dõi. "
    "Phần mềm AI và giao diện quản lý đã hoàn thiện, chạy ổn định trên máy thử nghiệm có card đồ họa RTX 5050 và trên máy chỉ dùng CPU. "
    "Hình 9 là giao diện quản lý chụp từ hệ thống đang chạy."
)

PROCESS_PARAGRAPHS = [
    "Từ bản vẽ kích thước, nhóm chia vỏ thành bốn mảnh để phù hợp bàn in, in thử từng mảnh, làm sạch bavia rồi ghép kiểm tra độ khít. Mạch được lắp trên bo thử trước khi hàn cố định; điện áp hai chân tín hiệu được đo lại để bảo vệ ESP32. Sau đó nhóm gắn LCD, đèn, còi, hai cảm biến, bó dây và cố định các đầu nối để thiết bị có thể treo tường, tháo lắp và bảo trì thuận tiện.",
    "Sau khi hoàn thiện phần cứng, nhóm nạp chương trình, theo dõi tín hiệu từng kênh và thử lần lượt các trạng thái an toàn, cảnh báo, mất mạng và khôi phục kết nối. Song song với đó, phần mềm AI được ghép với giao diện quản lý, camera thật và cơ sở dữ liệu sự kiện. Hệ thống hoàn chỉnh chạy ổn định trên máy có card đồ họa RTX 5050 và trên máy chỉ dùng CPU. Hình 9 là giao diện được chụp trực tiếp khi hệ thống đang hoạt động.",
]


APPLICATION_OLD = (
    "Sản phẩm có thể lắp ngay tại các trường THCS, THPT và ký túc xá: trạm cảm biến treo trong nhà vệ sinh, góc cầu thang; phần mềm AI dùng luôn camera giám sát và máy tính sẵn có của trường. "
    "Nhà trường phát hiện sớm, có bằng chứng để nhắc nhở đúng em, góp phần thực hiện quy định cấm thuốc lá điện tử [1], [2]. "
    "Linh kiện dễ mua, chi phí một trạm cảm biến chỉ khoảng 510 nghìn đến 740 nghìn đồng như Bảng 12; một máy chủ AI dùng chung cho nhiều camera nên rất dễ nhân rộng."
)

APPLICATION_PARAGRAPHS = [
    "Sản phẩm phù hợp với trường THCS, THPT, trung tâm giáo dục và khu nội trú. Trạm cảm biến được bố trí tại nhà vệ sinh, góc cầu thang hoặc phòng kín; AI Vision sử dụng camera sẵn có ở hành lang, cổng trường và khu sinh hoạt chung. Mỗi khu vực được chọn đúng công cụ phát hiện nên hệ thống vừa bao quát, vừa hạn chế ghi hình không cần thiết.",
    "Một máy chủ có thể nhận nhiều nguồn camera và nhiều trạm cảm biến. Giao diện tập trung cho phép xem trạng thái theo khu vực, nhận sự kiện, kiểm tra ảnh bằng chứng và ghi lại kết quả xác minh. Vì dùng camera và máy tính hiện có, nhà trường có thể triển khai từng khu vực rồi mở rộng dần mà không phải thay toàn bộ hạ tầng.",
    "Hệ thống có thể mở rộng thêm thông báo trên điện thoại, bản đồ vị trí cảnh báo, báo cáo theo tuần và thống kê khu vực có nguy cơ cao. Dữ liệu xác minh của giám thị cũng có thể được dùng để bổ sung các trường hợp khó, giúp mô hình thích nghi tốt hơn với đồng phục, ánh sáng và góc camera của từng trường.",
    "Về phần cứng, mỗi trạm có thể bổ sung cảm biến nhiệt độ, độ ẩm hoặc cảm biến bụi để hiệu chỉnh ngưỡng theo môi trường. Nhiều trạm có thể dùng chung máy chủ và được đặt tên theo phòng, tầng, khu nhà. Cấu trúc mô-đun giúp thay cảm biến, camera hoặc máy tính xử lý mà không phải thiết kế lại toàn hệ thống.",
]


CREATIVITY_PARAGRAPHS = [
    (
        "Kết hợp “mũi”",
        "- Kết hợp AI Vision và cảm biến khí trong cùng một hệ thống: camera AI quan sát hành vi ở hành lang, sân trường; trạm cảm biến phát hiện hơi thuốc tại nhà vệ sinh và nơi không được ghi hình. Hai cách phát hiện bổ trợ cho nhau, vừa mở rộng vùng giám sát vừa giữ quyền riêng tư cho học sinh.",
    ),
    (
        "AI nhìn theo tư thế",
        "- AI Vision nhận biết theo hành vi: hệ thống tìm người, xác định miệng và cổ tay, sau đó mới phóng vùng cần quan sát để tìm thuốc lá, thuốc lá điện tử và khói. Cách xử lý này giúp mô hình 5,5 MB vẫn nhận ra vật thể nhỏ và chạy được trên máy tính phổ thông.",
    ),
    (
        "Dùng được camera sẵn có",
        "- Tận dụng camera sẵn có của trường: vùng quan sát được điều chỉnh theo kích thước từng người nên học sinh đứng xa vẫn được phân tích rõ hơn. Trên video hành lang thật, hệ thống tạo 6 sự kiện đúng cho hai học sinh và không báo nhầm người đứng cạnh.",
    ),
    (
        "Xét theo thời gian",
        "- Kết hợp hình ảnh, tư thế và thời gian: một khung hình riêng lẻ chưa đủ tạo cảnh báo. Dấu hiệu phải xuất hiện gần miệng, đi cùng động tác tay và được lặp lại ít nhất 1,2 giây; mỗi vật thể chỉ được tính cho một người.",
    ),
    (
        "Trạm cảm biến ưu tiên",
        "- Thiết kế AIoT hoạt động độc lập và tập trung: trạm lọc nhiễu hai lớp, cảnh báo bằng đèn, còi và màn hình ngay tại chỗ; dữ liệu đồng thời được gửi về giao diện quản lý. Khi mất mạng, chức năng phát hiện và cảnh báo vẫn tiếp tục hoạt động.",
    ),
]


def paragraph_span(xml: str, text: str) -> tuple[int, int, str]:
    position = xml.find(text)
    if position < 0:
        raise RuntimeError(f"Khong tim thay doan van: {text[:80]}")
    openings = list(re.finditer(r"<w:p(?:\s[^>]*)?>", xml[:position]))
    start = openings[-1].start() if openings else -1
    end = xml.find("</w:p>", position)
    if start < 0 or end < 0:
        raise RuntimeError("Khong xac dinh duoc doan XML")
    end += len("</w:p>")
    return start, end, xml[start:end]


def replace_paragraph_with_many(xml: str, old_text: str, new_texts: list[str]) -> str:
    start, end, template = paragraph_span(xml, old_text)
    paragraphs = [template.replace(old_text, text) for text in new_texts]
    return xml[:start] + "".join(paragraphs) + xml[end:]


def replace_paragraph_text(xml: str, locator: str, new_text: str) -> str:
    start, end, paragraph = paragraph_span(xml, locator)
    opening_end = paragraph.find(">") + 1
    ppr_end = paragraph.find("</w:pPr>")
    if ppr_end >= 0:
        prefix = paragraph[: ppr_end + len("</w:pPr>")]
    else:
        prefix = paragraph[:opening_end]
    replacement = (
        prefix
        + '<w:r><w:t xml:space="preserve">'
        + html.escape(new_text)
        + "</w:t></w:r></w:p>"
    )
    return xml[:start] + replacement + xml[end:]


def remove_paragraph(xml: str, text: str) -> str:
    start, end, _ = paragraph_span(xml, text)
    return xml[:start] + xml[end:]


def remove_cost_table(xml: str) -> str:
    tables = list(re.finditer(r"<w:tbl(?:\s[^>]*)?>.*?</w:tbl>", xml, flags=re.DOTALL))
    for match in tables:
        table = match.group(0)
        if "Chi phí tham khảo" in table and "Hạng mục" in table:
            return xml[: match.start()] + xml[match.end() :]
    raise RuntimeError("Khong tim thay bang du toan chi phi")


def revise_xml(payload: bytes) -> bytes:
    xml = payload.decode("utf-8")
    xml = replace_paragraph_with_many(xml, PROCESS_OLD, PROCESS_PARAGRAPHS)
    xml = replace_paragraph_with_many(xml, APPLICATION_OLD, APPLICATION_PARAGRAPHS)
    xml = replace_paragraph_text(
        xml,
        "Với camera AI, phiên bản đầu tiên",
        "Trên video hành lang dài 122 giây, hệ thống xác định đúng hai học sinh có hành vi hút thuốc, tạo 6 sự kiện hợp lệ và không báo nhầm các học sinh đứng gần. Từng sự kiện đều có ảnh bằng chứng, mã đối tượng, mức tin cậy, thời gian và vị trí camera để giám thị kiểm tra lại.",
    )
    for locator, new_text in CREATIVITY_PARAGRAPHS:
        xml = replace_paragraph_text(xml, locator, new_text)
    xml = replace_paragraph_text(
        xml,
        "3. Hướng dẫn lắp đặt và sử dụng.",
        "3. Hướng dẫn lắp đặt và sử dụng. Treo trạm cao khoảng 2 m, tránh cửa gió và cắm nguồn 5 V. Trên máy tính, mở phần mềm, chọn “Thêm camera” rồi đặt tên khu vực. Khi có sự kiện, giám thị xem ảnh và xác nhận hoặc bác bỏ.",
    )
    for old, new in REPLACEMENTS.items():
        if old not in xml:
            raise RuntimeError(f"Khong tim thay noi dung can thay: {old[:80]}")
        xml = xml.replace(old, new)
    xml = remove_cost_table(xml)
    xml = remove_paragraph(xml, "Bảng 12: Dự toán chi phí cho một trạm cảm biến theo giá thị trường năm 2026")
    return xml.encode("utf-8")


def encode_image(image: Image.Image, image_format: str = "PNG") -> bytes:
    stream = io.BytesIO()
    image.save(stream, format=image_format, quality=94, optimize=True)
    return stream.getvalue()


def crop_card(source: Image.Image, box: tuple[int, int, int, int]) -> bytes:
    crop = source.crop(box).convert("RGB")
    card = ImageOps.fit(crop, (400, 300), method=Image.Resampling.LANCZOS)
    return encode_image(card)


def dashboard_card(path: Path) -> bytes:
    with Image.open(path) as image:
        source = image.convert("RGB")
        width, height = source.size
        crop = source.crop((0, 0, width, min(height, int(width * 0.75))))
        card = ImageOps.fit(crop, (400, 300), method=Image.Resampling.LANCZOS)
        return encode_image(card)


def component_cards(product_path: Path, dashboard_path: Path) -> dict[str, bytes]:
    with Image.open(product_path) as image:
        source = image.convert("RGB")
        cards = {
            "word/media/image3.png": crop_card(source, (72, 142, 205, 264)),
            "word/media/image4.png": crop_card(source, (178, 18, 236, 73)),
            "word/media/image5.png": crop_card(source, (178, 66, 236, 123)),
            "word/media/image6.png": crop_card(source, (15, 30, 108, 121)),
            "word/media/image7.png": crop_card(source, (92, 31, 181, 137)),
            "word/media/image8.png": crop_card(source, (0, 141, 330, 266)),
            "word/media/image9.png": crop_card(source, (137, 0, 225, 42)),
        }
    cards["word/media/image10.png"] = dashboard_card(dashboard_path)
    return cards


def figure12(payload: bytes) -> bytes:
    with Image.open(io.BytesIO(payload)) as image:
        source = image.convert("RGB")
        panels = [
            source.crop((0, 590, 420, 935)),
            source.crop((432, 590, 850, 935)),
            source.crop((1295, 590, 1712, 935)),
        ]
        canvas = Image.new("RGB", (1712, 760), "white")
        draw = ImageDraw.Draw(canvas)
        font = ImageFont.load_default()
        title = "MINH CHUNG PHAT HIEN DUNG DOI TUONG"
        draw.text((856, 24), title, fill=(30, 74, 55), font=font, anchor="ma")
        labels = ["LUOT GHI NHAN 1", "LUOT GHI NHAN 2", "LUOT GHI NHAN 3"]
        panel_width, panel_height = 520, 620
        lefts = [46, 596, 1146]
        for panel, label, left in zip(panels, labels, lefts):
            fitted = panel.resize((panel_width, panel_height), Image.Resampling.LANCZOS)
            canvas.paste(fitted, (left, 86))
            draw.rectangle((left, 86, left + panel_width, 706), outline=(205, 60, 50), width=5)
            draw.rectangle((left, 711, left + panel_width, 750), fill=(245, 246, 248))
            draw.text((left + panel_width // 2, 730), label, fill=(38, 47, 60), font=font, anchor="mm")
        return encode_image(canvas, "JPEG")


def build(source: Path, output: Path, product: Path, dashboard: Path) -> None:
    cards = component_cards(product, dashboard)
    with zipfile.ZipFile(source, "r") as source_zip, zipfile.ZipFile(output, "w") as output_zip:
        for entry in source_zip.infolist():
            payload = source_zip.read(entry.filename)
            if entry.filename == "word/document.xml":
                payload = revise_xml(payload)
            elif entry.filename in cards:
                payload = cards[entry.filename]
            elif entry.filename == "word/media/image4.jpg":
                payload = figure12(payload)
            output_zip.writestr(entry, payload)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("product", type=Path)
    parser.add_argument("dashboard", type=Path)
    args = parser.parse_args()
    build(args.source, args.output, args.product, args.dashboard)


if __name__ == "__main__":
    main()
