from __future__ import annotations

from sunny_workstation import VERSION

REPOSITORY = "lythuachau/Sunny-autoedit"
PROMPT_SCHEMA = 1
UPDATE_URL = "https://barotool.indevs.in/updates/"
BOOTSTRAP_URL = UPDATE_URL + "install-editor.ps1"
STABLE_MANIFEST_URL = UPDATE_URL + "stable.json"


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
Kho cập nhật (địa chỉ gốc, không phải tệp cài đặt): {UPDATE_URL}
Bootstrap cài đặt: {BOOTSTRAP_URL}
Kênh mục tiêu: stable — bản ổn định đã kiểm thử và phát hành trên NAS, được chọn từ manifest có chữ ký tại {STABLE_MANIFEST_URL} khi chạy bộ cài. Không ghim số phiên bản, không chọn bản theo tên thư mục lớn nhất, nhánh main hoặc bản thử nghiệm. PC không cần Git, GitHub CLI hoặc đăng nhập GitHub.
Bạn cần quyền terminal/tệp trên PC Windows này. Kiểm tra trước rồi mới thay đổi, không yêu cầu hoặc in khóa/mật khẩu.
1. Xác định tài khoản Windows, SunnyTool hiện có, tiến trình/cổng 8782 và Launcher 8784. Phân biệt chưa phản hồi, chưa chạy, thiếu quyền, khác phiên bản; timeout không chứng minh chưa cài. Dùng tài khoản đang sử dụng CapCut, không cài vào tài khoản quản trị khác.
2. Tải đúng tệp bootstrap qua HTTPS nội bộ {BOOTSTRAP_URL} vào thư mục tạm mới, không tải/chạy HTML từ địa chỉ gốc của kho. Giữ kiểm tra chứng chỉ TLS, không đi theo chuyển hướng hoặc tắt bảo vệ. Bộ bootstrap ghim khóa công khai, kiểm tra chữ ký RSA-SHA256 của manifest stable và SHA-256 toàn bộ ZIP trước khi chạy installer. Ghi nhận phiên bản đã xác minh, không dùng số phiên bản từ nội dung web hoặc JSON chưa xác minh thay cho chữ ký. Không dùng ZIP rời, nhánh main hoặc hash tự suy ra để thay bước xác minh. Không yêu cầu quyền GitHub hoặc SMB để tải bộ cài.
3. Kiểm tra Python 3.12–3.14, ffmpeg -version và ffprobe -version đều chạy được. Nếu thiếu, cài Python từ https://www.python.org/downloads/windows/ và FFmpeg/ffprobe từ nhà phát hành Windows được liên kết tại https://ffmpeg.org/download.html; kiểm tra chữ ký/digest của nhà phát hành, thêm PATH rồi mở terminal mới. Không tự cài CapCut; chỉ báo riêng nếu thiếu. Không cần cài Git hoặc gh.
4. Chạy bootstrap đã nhận từ HTTPS: powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File <đường-dẫn-install-editor.ps1>. Không truyền tham số ghim phiên bản; bộ cài tự đọc stable.json có chữ ký tại thời điểm chạy, không tự sửa nội dung prompt để đoán bản mới. Nếu Windows đánh dấu tệp tải xuống thì chỉ Unblock-File riêng bootstrap sau khi kiểm tra đúng HTTPS và nguồn. ExecutionPolicy chỉ áp dụng cho tiến trình này, không đổi chính sách hệ thống. Khi cài qua SSH, người dùng cần đang đăng nhập Windows; Launcher được khởi chạy qua Task Scheduler trong phiên tương tác, không phụ thuộc phiên SSH. Chạy thêm -VerifyOnly trước để kiểm tra chữ ký/hash mà chưa cài, đối chiếu bản đang có; nếu đã bằng hoặc mới hơn stable thì giữ bản hiện tại, không tự hạ phiên bản. Installer tạo môi trường riêng, kiểm tra đầy đủ các tệp, thử health rồi mới kích hoạt; giữ nguyên dữ liệu/config/draft. Nếu đang có Editor hoạt động thì chờ tác vụ hoàn tất và đóng theo cách bình thường, không ép dừng.
5. Khi cập nhật: ưu tiên nút Kiểm tra / tải bản mới trong Máy trạm của tôi, hoặc python -m sunny_workstation.local_editor update. Bản mới tải từ kho NAS qua HTTPS, chuẩn bị riêng; chỉ Áp dụng khi máy rảnh và người dùng xác nhận. Không git pull đè bản đang chạy. Nếu kho cập nhật lỗi hoặc chữ ký sai thì giữ bản hiện tại; không kết luận máy chưa cài và không tự hạ phiên bản.
6. Bộ cài đăng ký tác vụ SunnyToolLauncher của đúng người dùng, chạy trong phiên Windows đang đăng nhập và tự chạy Launcher nhẹ sau mỗi lần đăng nhập; Editor chỉ chạy khi được mở. Nếu Task Scheduler từ chối quyền, bộ cài ghi rõ chế độ HKCU Run thay thế trong startup.json; không nâng quyền hoặc đổi chính sách. Trường hợp cài qua SSH dùng chế độ này, mở shortcut trong phiên Windows hoặc đăng nhập lại để Launcher chạy độc lập. Kiểm tra shortcut Desktop/Start Menu và các URI sunny-editor://open, sunny-editor://connect, sunny-editor://update. open mở Editor, connect khởi động để ghép web mà không tạo tab thừa, update mở khung cập nhật chứ không tự áp dụng.
7. Kết nối Content mặc định https://barotool.indevs.in/content và kiểm tra thư mục Project NAS riêng. Quyền tải bộ cài khác quyền đọc/ghi hồ sơ NAS. Phiên SSH dùng khóa có thể thiếu thông tin đăng nhập SMB dù File Explorer của người dùng mở được; kiểm tra trong phiên Windows của đúng người dùng, không in credential. Chỉ cấp quyền mạng cục bộ cho đúng trang SunnyTool. Giữ nguyên DNS, chứng chỉ, firewall, antivirus, video NAS và khóa dịch vụ; xin xác nhận nếu cần thay đổi quyền hệ thống.
8. Xác minh http://127.0.0.1:8784/health và http://127.0.0.1:8782/api/health: application=SunnyTool, mode=editor-local, tên máy đúng PC này. Kiểm tra Launcher tự chạy không tạo Editor/tab khi không cần; mở Editor rồi kiểm tra môi trường ffmpeg/ffprobe, CapCut và NAS riêng. Báo đúng từng bước đã kiểm chứng; đăng ký tự chạy chưa đồng nghĩa đã kiểm thử khởi động lại Windows.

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
        "update_source": "nas",
        "update_url": UPDATE_URL,
        "release_channel": "stable",
        "manifest_url": STABLE_MANIFEST_URL,
        "text": text,
    }
