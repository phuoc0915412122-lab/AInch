# Bạn Bạn Chat — link truy cập và hướng dẫn

## Link truy cập

[**Mở Bạn Bạn Chat**](http://localhost:8765)

Link chỉ mở được khi máy chủ đang chạy trên máy của bạn. Nhấp đúp [Run-BauBanChat.bat](Run-BauBanChat.bat); ứng dụng sẽ khởi động và tự mở trình duyệt.

Hoặc mở PowerShell và chạy:

```powershell
Set-Location D:\CHATGPTcodex\bauban_app
python app.py
```

Mở Ollama trước khi gửi tin. Để tắt ứng dụng, nhấn `Ctrl+C` trong cửa sổ terminal đang chạy app.

## Cách sử dụng

1. Ở cột chat, nhập tin rồi nhấn `Enter` để gửi. Nhấn `Shift+Enter` để xuống dòng. Nút **Thử lại** gửi lại tin gần nhất.
2. Ở cột cài đặt, chỉnh **Chỉ dẫn AI**, ví dụ hội thoại, tham số model hoặc bộ lọc. Nhấn **Áp dụng** để dùng thay đổi cho tin tiếp theo.
3. Tab **Cấu hình** cho phép lưu, tải, đổi tên và xóa preset. Mỗi preset giữ tối đa 10 bản cũ trong thư mục `presets/history/`.
4. **Cuộc trò chuyện mới** xóa lịch sử chat và trạng thái đang giữ trong phiên.
5. **Chế độ nhà phát triển** có cảnh báo và yêu cầu cụm xác nhận trước khi cho sửa cấu hình an toàn.

> Kịch bản khủng hoảng và số liên hệ cần được nhà tâm lý duyệt; hãy xác nhận lại số điện thoại và giờ trực trước khi cho người khác dùng.

## Cấu tạo và luồng xử lý

```mermaid
flowchart LR
    B["Trình duyệt<br/>localhost:8765"] --> W["web_app.py<br/>máy chủ local"]
    W --> C["core.py<br/>kiểm tra nguy cơ<br/>lọc câu trả lời"]
    W --> P["presets.py<br/>preset và lịch sử"]
    W --> S["safety.json<br/>kịch bản và từ khóa"]
    C -->|"Chỉ khi không ở mức nguy hiểm"| O["ollama_api.py"]
    O --> L["Ollama<br/>localhost:11434"]
    W --> B
```

- `app.py`: điểm khởi chạy bản web.
- `Run-BauBanChat.bat`: cách mở nhanh trên Windows.
- `web_app.py`: phục vụ trang web trên loopback `localhost`, xử lý chat, preset và cấu hình an toàn.
- `web/index.html`: giao diện và tương tác trong trình duyệt.
- `core.py`: logic nhận diện nguy cơ và lọc câu trả lời. Tin nguy hiểm được xử lý trước khi gọi model.
- `ollama_api.py`: gọi danh sách model và API chat của Ollama cục bộ.
- `presets.py`: đọc, ghi và đánh số phiên bản preset.
- `presets/`: cấu hình đã lưu; `presets/history/` chứa tối đa 10 bản cũ cho mỗi preset.
- `safety.json`: kịch bản và từ khóa nguy cơ; không xuất hiện trong các tab thông thường.
- `bauban_meta.json`: bộ đếm khởi động và cập nhật.
- `safety_changes.log`: thời điểm sửa cấu hình an toàn, không ghi nội dung chat.
- `tests/`: kiểm tra tự động.
- `desktop_app.py`: giao diện Tkinter cũ, giữ lại để chạy riêng nếu cần.

## Riêng tư và kết nối

- Máy chủ web chỉ lắng nghe trên loopback `localhost`; thiết bị khác không truy cập được.
- App chỉ gọi Ollama tại `http://localhost:11434`.
- Nội dung chat chỉ nằm trong bộ nhớ của trình duyệt và tiến trình app; không được ghi vào file.
- Preset, bộ đếm và nhật ký thay đổi cấu hình an toàn được lưu riêng.

## Kiểm tra

Chạy các lệnh sau từ thư mục `D:\CHATGPTcodex\bauban_app`:

```powershell
python bauban_chat.py --selftest
python -m unittest discover -s tests -v
```

Lần kiểm tra gần nhất: self-test đạt; 11 bài `unittest` đạt; các module Python biên dịch được và JavaScript qua kiểm tra cú pháp.
