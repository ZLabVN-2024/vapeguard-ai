from __future__ import annotations

from pathlib import Path
from typing import Iterable

import cv2

from .schemas import CameraSource


VIDEO_SUFFIXES = {".avi", ".mkv", ".mov", ".mp4", ".webm"}

DEMO_VIDEO_CATALOG: dict[str, tuple[str, str]] = {
    "data/demo/positive/student_cigarette_wall_wide_7244634.mp4": (
        "CAM-01 · Tường rào sau trường (Khu B)",
        "Khu vực tường rào phía sau nhà đa năng · Tầm quan sát 3.5m",
    ),
    "data/demo/positive/student_cigarette_stairs_wide_7231659.mp4": (
        "CAM-02 · Cầu thang bộ nhà C",
        "Khu giảng đường C · Cầu thang thoát hiểm tầng 1-2",
    ),
    "data/demo/positive/student_vape_park_wide_2340470.mp4": (
        "CAM-03 · Khuôn viên sân trường",
        "Sân trường trung tâm · Khu vực bồn cây xanh ngoài trời",
    ),
    "data/demo/positive/student_vape_backpack_wide_2340431.mp4": (
        "CAM-04 · Hành lang tòa nhà A",
        "Tòa nhà A · Hành lang ngoài trời tầng 2",
    ),
    "data/demo/vietnamese_students/pexels_vietnamese_students_classroom_37777213.mp4": (
        "CAM-05 · Phòng học 10A1",
        "Khu phòng học văn hóa · Giám sát nề nếp lớp học",
    ),
}


def discover_camera_sources(project_root: Path, configured: Iterable[str] = ()) -> list[CameraSource]:
    """Return only USB nodes that exist now, plus real local demo files."""
    sources: list[CameraSource] = []
    seen: set[tuple[str, str]] = set()

    # A single webcam often exposes two /dev/video nodes (capture + metadata).
    # Group nodes by their resolved sysfs device and keep the lowest capture index.
    physical_devices: dict[str, str] = {}
    for path in sorted(Path("/dev").glob("video[0-9]*"), key=lambda item: int(item.name.removeprefix("video"))):
        index = path.name.removeprefix("video")
        if not index.isdigit():
            continue
        sys_device = Path(f"/sys/class/video4linux/video{index}/device")
        try:
            physical_key = str(sys_device.resolve(strict=True))
        except OSError:
            physical_key = str(path)
        physical_devices.setdefault(physical_key, index)

    for index in physical_devices.values():
        device = Path(f"/dev/video{index}")
        name_path = Path(f"/sys/class/video4linux/video{index}/name")
        try:
            device_name = name_path.read_text(encoding="utf-8").strip()
        except OSError:
            device_name = "Camera USB"
        sources.append(
            CameraSource(
                kind="usb",
                value=index,
                label=f"{device_name} · {device}",
                available=True,
                detail=f"Thiết bị đang kết nối tại {device}",
            )
        )
        seen.add(("usb", index))

    demo_root = project_root / "data" / "demo"
    if demo_root.exists():
        for path in sorted(demo_root.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in VIDEO_SUFFIXES:
                continue
            rel_parts = path.relative_to(demo_root).parts
            if "results" in rel_parts or path.name == "source_vape_pexels_2340433.mp4":
                continue
            value = path.relative_to(project_root).as_posix()
            catalog_entry = DEMO_VIDEO_CATALOG.get(value)
            label = catalog_entry[0] if catalog_entry else path.stem.replace("_", " ")
            detail = (
                catalog_entry[1]
                if catalog_entry
                else f"Video kiểm thử · {path.suffix.removeprefix('.').upper()}"
            )
            sources.append(
                CameraSource(
                    kind="file",
                    value=value,
                    label=label,
                    available=True,
                    detail=detail,
                )
            )
            seen.add(("file", value))

    for value in configured:
        if value.isdigit() or value.startswith(("rtsp://", "rtsps://", "http://", "https://")):
            continue
        path = Path(value)
        resolved = path if path.is_absolute() else project_root / path
        if ("file", value) not in seen:
            sources.append(
                CameraSource(
                    kind="file",
                    value=value,
                    label=path.name or value,
                    available=resolved.is_file(),
                    detail="Nguồn đã cấu hình",
                )
            )

    return sources


def probe_camera_source(source: str) -> dict[str, int | float | str | bool]:
    """Open a USB/CCTV source and require one decodable frame before accepting it."""
    source = source.strip()
    is_usb = source.isdigit()
    if is_usb:
        device = Path(f"/dev/video{source}")
        if not device.exists():
            return {
                "ok": False,
                "detail": f"Không tìm thấy thiết bị {device}. Hãy kết nối camera hoặc cấp thiết bị vào container.",
            }
        capture_source: int | str = int(source)
    else:
        if not source.lower().startswith(("rtsp://", "rtsps://", "http://", "https://")):
            return {
                "ok": False,
                "detail": "Luồng CCTV phải bắt đầu bằng rtsp://, rtsps://, http:// hoặc https://.",
            }
        capture_source = source

    capture = cv2.VideoCapture()
    params: list[int] = []
    if hasattr(cv2, "CAP_PROP_OPEN_TIMEOUT_MSEC"):
        params.extend([cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 5000])
    if hasattr(cv2, "CAP_PROP_READ_TIMEOUT_MSEC"):
        params.extend([cv2.CAP_PROP_READ_TIMEOUT_MSEC, 5000])

    try:
        if params and not is_usb:
            opened = capture.open(capture_source, cv2.CAP_ANY, params)
        else:
            opened = capture.open(capture_source)
        if not opened or not capture.isOpened():
            return {
                "ok": False,
                "detail": "Không thể mở nguồn camera. Kiểm tra kết nối, địa chỉ, tài khoản và quyền truy cập.",
            }
        ok, frame = capture.read()
        if not ok or frame is None or frame.size == 0:
            return {
                "ok": False,
                "detail": "Đã mở nguồn nhưng không đọc được khung hình. Kiểm tra codec hoặc cấu hình luồng chính/phụ.",
            }
        height, width = frame.shape[:2]
        fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
        return {
            "ok": True,
            "detail": "Đã kết nối và đọc được hình ảnh trực tiếp.",
            "width": int(width),
            "height": int(height),
            "fps": round(fps, 2) if 0.0 < fps <= 240.0 else 0.0,
        }
    finally:
        capture.release()
