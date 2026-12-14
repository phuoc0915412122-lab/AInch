# Bạn Bạn Chat — bản web chạy cục bộ

## Khởi chạy

Máy trong hướng dẫn đang có Python 3.10. Bản web này chỉ dùng thư viện chuẩn, không cần `pip install`.

- Cách dễ nhất: nhấp đúp `Run-BauBanChat.bat`.
- Hoặc mở PowerShell và chạy:

```powershell
Set-Location D:\CHATGPTcodex\bauban_app
python app.py
```

Lệnh mở trình duyệt tại `http://127.0.0.1:8765`. Máy chủ chỉ bind vào loopback; nhấn `Ctrl+C` trong cửa sổ terminal để dừng. Mở Ollama trước khi gửi tin nhắn.

## Riêng tư và an toàn

- Chỉ kết nối tới Ollama ở `http://localhost:11434`.
- Nội dung chat được giữ trong bộ nhớ của trình duyệt và tiến trình Python; không ghi vào file. Bộ đếm khởi động, preset và cấu hình an toàn được lưu riêng.
- Bộ kiểm tra nguy cơ chạy trước model. Các cuộc trò chuyện mới xóa trạng thái phiên.
- Kịch bản khủng hoảng, số 115 và Đường dây nóng Ngày Mai 096 306 1414 cần nhà tâm lý duyệt và cần xác nhận số, giờ trực trước khi cho người khác dùng.
- Đọc lớp an toàn trong `core.py` trước khi sử dụng. Chỉnh cấu hình an toàn chỉ trong mục nhà phát triển, sau cảnh báo và cụm xác nhận.

## Kiểm tra

Chạy từ thư mục `bauban_app`, không phải `C:\Users\Admin`:

```powershell
python bauban_chat.py --selftest
python -m unittest discover -s tests
```

Giao diện tkinter cũ vẫn có ở `desktop_app.py` nếu muốn thử riêng.
