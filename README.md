# Bạn Bạn Chat — bản web chạy cục bộ

## Khởi chạy

1. Nhấp đúp `Run-BauBanChat.bat`.
2. Giữ cửa sổ dòng lệnh đang mở. App mở trình duyệt tại `http://localhost:8765`.
3. Mở Ollama trước khi gửi tin nhắn.
4. Khi muốn tắt app, nhấn `Ctrl+C` trong cửa sổ dòng lệnh.

Nếu tab trình duyệt báo hết thời gian chờ, hãy kiểm tra cửa sổ dòng lệnh: máy chủ phải còn chạy và đã in dòng `Bạn Bạn Chat đang chạy tại http://localhost:8765`. Nếu khởi động lỗi, file `.bat` sẽ giữ cửa sổ lại để bạn xem thông báo.

Máy dùng Python 3.10 theo hướng dẫn. File `.bat` ưu tiên Python cài tại `%LOCALAPPDATA%\Python\pythoncore-3.10-64\python.exe`, nếu không thấy thì gọi lệnh `python` trong PATH. App chỉ dùng thư viện chuẩn, không cần `pip install`.

## Tính năng

- Chat bằng giao diện web, Enter để gửi, Shift+Enter để xuống dòng, có nút gửi lại và tạo cuộc trò chuyện mới.
- Chỉnh chỉ dẫn hệ thống, ví dụ nhiều dòng, model, tham số và bộ lọc. Áp dụng ngay hoặc lưu thành preset.
- Lưu, tải, đổi tên, xóa preset; giữ tối đa 10 bản lịch sử cho mỗi preset.
- Máy chủ chỉ lắng nghe trên loopback `localhost:8765`, không truy cập từ thiết bị khác.
- Chỉ gửi request tới Ollama tại `http://localhost:11434`.
- Nội dung chat chỉ trong bộ nhớ, không ghi ra file. Bộ đếm, preset và log chỉnh sửa lớp an toàn được lưu riêng.
- Kiểm tra nguy cơ luôn chạy trước model. Không có công tắc tắt lớp an toàn.

## Cấu tạo

```mermaid
flowchart LR
    B["Trình duyệt<br/>localhost:8765"] --> W["web_app.py<br/>máy chủ local"]
    W --> C["core.py<br/>kiểm tra nguy cơ<br/>lọc câu trả lời"]
    W --> P["presets.py<br/>preset và lịch sử"]
    W --> S["safety.json<br/>kịch bản và từ khóa"]
    C -->|"Chỉ khi không nguy hiểm"| O["ollama_api.py"]
    O --> L["Ollama<br/>localhost:11434"]
```

- `app.py`: điểm khởi chạy bản web.
- `Run-BauBanChat.bat`: khởi động nhanh trên Windows, chọn Python và giữ lại thông báo lỗi.
- `web_app.py`: máy chủ loopback, API chat, preset và cấu hình an toàn.
- `web/index.html`: giao diện và tương tác trình duyệt.
- `core.py`: nhận diện nguy cơ, trạng thái hội thoại và bộ lọc câu trả lời.
- `ollama_api.py`: gọi danh sách model và API chat Ollama cục bộ.
- `presets.py`: đọc/ghi preset, đánh phiên bản và giới hạn lịch sử 10 bản.
- `presets/`: file preset; `presets/history/`: bản cũ.
- `safety.json`: kịch bản/từ khóa nguy cơ, ẩn khỏi các tab thường.
- `bauban_meta.json`: bộ đếm khởi động/cập nhật.
- `safety_changes.log`: thời điểm sửa cấu hình an toàn, không ghi chat.
- `tests/`: kiểm tra tự động.
- `desktop_app.py`: giao diện Tkinter cũ.

## Kiểm tra

Chạy PowerShell trong thư mục `D:\CHATGPTcodex\bauban_app`:

```powershell
python bauban_chat.py --selftest
python -m unittest discover -s tests -v
```

Lần kiểm tra gần nhất: self-test đạt; 11 bài unittest đạt; module Python biên dịch được và JavaScript qua kiểm tra cú pháp.

## Ghi chú an toàn

Kịch bản khủng hoảng và số 115, Đường dây nóng Ngày Mai 096 306 1414 cần nhà tâm lý duyệt. Xác nhận lại số liên hệ và giờ trực trước khi cho người khác sử dụng. Đọc phần an toàn trong `core.py` trước khi dùng.
