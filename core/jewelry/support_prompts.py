from __future__ import annotations

from sunny_workstation import VERSION

REPOSITORY = "lythuachau/Sunny-autoedit"
PROMPT_SCHEMA = 1


def support_prompt(kind: str, context: dict | None = None) -> dict:
    if kind not in {"install", "repair", "update"}:
        raise ValueError("Chọn cài đặt, sửa lỗi hoặc cập nhật.")
    context = context or {}
    details = {
        key: str(context[key])[:160]
        for key in ("code", "version", "mode", "state")
        if key in context
    }
    purpose = {
        "install": "Cài và khởi động Sunny Editor Local trên chính PC Windows này.",
        "repair": "Chẩn đoán và sửa Sunny Editor Local trên chính PC Windows này, giữ nguyên dữ liệu.",
        "update": "Cập nhật Sunny Editor Local trên chính PC Windows này bằng bộ cập nhật chính thức.",
    }[kind]
    text = f"""{purpose}
Nguồn duy nhất: https://github.com/{REPOSITORY}; bản mục tiêu v{VERSION}; gói sunny-editor.zip.
Bạn cần quyền terminal/tệp trên PC này. Nếu phiên AI chỉ có chat, hãy nói rõ thao tác nào cần công cụ PC. Thực hiện kiểm tra trước rồi mới thay đổi.
1. Xác định tài khoản Windows, SunnyTool hiện có, tiến trình/cổng 8782 và Launcher 8784. Phân biệt chưa phản hồi, chưa chạy, thiếu quyền, khác phiên bản; timeout không chứng minh chưa cài.
2. Repo là private: dùng phiên GitHub đã đăng nhập có quyền đọc của người dùng. Nếu thiếu, hướng dẫn đăng nhập gh auth login qua giao diện chính thức. Không yêu cầu hoặc in token/mật khẩu, không dùng khóa của máy chủ.
3. Lấy đúng Release v{VERSION} và asset sunny-editor.zip từ GitHub API/gh, kiểm tra digest SHA-256 do GitHub trả về trước khi giải nén. Kiểm tra đường dẫn ZIP không thoát thư mục cài. Nếu Release/asset/digest chưa hợp lệ thì giữ bản hiện tại và báo đúng nguyên nhân, không tự lấy nhánh main thay thế.
4. Dùng scripts/install_sunny_editor.ps1 trong gói đã xác minh để cài/khôi phục: pwsh -File scripts/install_sunny_editor.ps1 -Archive <đường-dẫn-sunny-editor.zip> -ExpectedSha256 <SHA256-độc-lập-từ-GitHub>. Nếu máy chỉ có Windows PowerShell thì dùng powershell thay pwsh. Không thay ExecutionPolicy hệ thống. Trước khi chạy bộ cài, kiểm tra Python 3.12–3.14, ffmpeg -version, ffprobe -version và gh --version đều chạy được. Nếu thiếu, cài Python từ https://www.python.org/downloads/windows/, GitHub CLI từ https://cli.github.com/ và FFmpeg/ffprobe từ nhà phát hành Windows được liên kết tại https://ffmpeg.org/download.html; xác minh nguồn phát hành, chữ ký/digest do nhà phát hành cung cấp trước khi chạy. Không tải binary từ nguồn chưa xác minh. Thêm công cụ vào PATH, mở terminal mới rồi chạy lại installer; installer dừng trước kích hoạt nếu thiếu công cụ. Xác thực gh bằng tài khoản GitHub riêng của người dùng có quyền đọc repo, không gửi bí mật vào chat. CapCut là luồng cài riêng hiện có; chỉ cảnh báo nếu thiếu, không tự cài CapCut. Chạy theo tài khoản đang dùng CapCut; cấu hình và draft nằm ngoài thư mục phiên bản. Cài lại phải tiếp tục hoặc sửa phần thiếu, không tạo bản trùng. Không sửa mã nguồn để né bước kiểm tra.
5. Khi cập nhật: ưu tiên nút Cập nhật Editor hoặc python -m sunny_workstation.local_editor update; chờ lượt dựng và tải video hoàn tất. Không dừng tác vụ đang chạy, không git pull đè bộ đang chạy. Xác minh khởi động, quay lại phiên bản trước nếu bản mới lỗi.
6. Khi sửa kết nối: kiểm tra DNS/địa chỉ Content được người dùng cấu hình, NAS, origin, cổng và quyền truy cập localhost của đúng trang https://barotool.indevs.in. Cổng web do máy Content trong LAN phục vụ; Editor và lượt dựng chạy trên PC này qua Sunny Launcher. Liên kết sunny-editor://open chỉ khởi động; sunny-editor://update chỉ mở phần cập nhật để người dùng xác nhận. Hướng dẫn/cấp quyền đúng trang khi người dùng cho phép; giữ nguyên bảo vệ chung, kiểm tra chứng chỉ, firewall và antivirus. Không xuất dữ liệu kịch bản/video/khóa lên cổng web hoặc chat.
7. Chỉ thay đổi trong SunnyTool. Xin xác nhận trước thay đổi quyền quản trị, DNS hệ thống, chứng chỉ hoặc quyền trình duyệt. Giữ nguyên draft CapCut, video NAS, nhãn và khóa dịch vụ. Nếu cần mở rộng phạm vi thì giải thích trước.
8. Kiểm tra kết quả tại http://127.0.0.1:8784/health và http://127.0.0.1:8782/api/health: application=SunnyTool, mode=editor-local, tên máy đúng PC này. Mở Editor cục bộ, kiểm tra và báo riêng ffmpeg/ffprobe/gh, CapCut/NAS và báo từng bước đã xác minh; chưa xác minh thì ghi đang chờ, không báo thành công giả.
"""
    if details:
        text += "\nChẩn đoán giới hạn từ giao diện: " + "; ".join(
            f"{key}={value}" for key, value in details.items()
        )
    return {
        "ok": True,
        "schema": PROMPT_SCHEMA,
        "kind": kind,
        "version": VERSION,
        "repository": REPOSITORY,
        "text": text,
    }
