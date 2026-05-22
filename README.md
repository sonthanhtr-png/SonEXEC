# SonEXEC

SonEXEC là app nội bộ chạy trên Windows để thực thi và quản lý lệnh XAU/USD trên MetaTrader 5. App không tập trung phân tích chỉ báo; trọng tâm là đặt lệnh, quản lý lệnh đang mở, trailing stop, break-even, partial close, risk management, đọc tín hiệu từ SonFED và ghi trạng thái lệnh để SonFED đọc lại.

Toàn bộ giao diện, log và cảnh báo được viết bằng tiếng Việt.

## Tính năng chính

- Kết nối MT5, đọc balance, equity, margin, free margin, spread và positions.
- Đặt lệnh BUY/SELL thủ công với lot, SL, TP, comment và magic number.
- Đóng BUY, đóng SELL, đóng tất cả lệnh, đóng một phần lệnh.
- Dời SL về hòa vốn, trailing stop cố định và khung mở rộng cho ATR/structure/SonFED.
- Đọc `signal.json` từ SonFED và xử lý theo 3 chế độ: Chỉ cảnh báo, Bán tự động, Tự động hoàn toàn.
- Đọc `trade_adjustment.json` từ SonFED và xử lý theo 3 chế độ: Chỉ gợi ý, Hỏi xác nhận, Tự động áp dụng.
- Ghi `trade_status.json`, `risk_status.json`, `bot_log.json`.
- Journal CSV và SQLite.
- Gửi Telegram khi bật cấu hình.
- Module sẵn cho startup Windows.

## Cài đặt

1. Cài Python 3.11 hoặc mới hơn.
2. Cài MetaTrader 5 trên Windows.
3. Mở MT5 và đăng nhập tài khoản giao dịch trước khi chạy SonEXEC.
4. Mở PowerShell tại thư mục project:

```powershell
cd sonexec
```

5. Tạo virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

6. Cài thư viện:

```powershell
pip install -r requirements.txt
```

7. Chạy app:

```powershell
streamlit run app.py
```

## Cấu hình SonFED

Mặc định SonEXEC đọc thư mục:

```text
C:\SonFED\shared
```

Các file dùng chung:

- `signal.json`: tín hiệu vào lệnh từ SonFED.
- `trade_adjustment.json`: đề xuất chỉnh lệnh từ SonFED.
- `trade_status.json`: trạng thái tài khoản và lệnh do SonEXEC ghi ra.
- `risk_status.json`: trạng thái khóa giao dịch và lý do rủi ro.
- `bot_log.json`: log hành động của bot.

Bạn có thể đổi đường dẫn shared folder trong tab `Cài đặt`.

## Cấu hình Telegram

Sao chép `.env.example` thành `.env`:

```powershell
copy .env.example .env
```

Điền:

```env
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
```

Sau đó bật `Telegram` trong tab `Cài đặt`.

## Chế độ giao dịch

- `Chỉ cảnh báo`: SonEXEC chỉ đọc tín hiệu, hiển thị và gửi Telegram nếu bật. Không đặt lệnh.
- `Bán tự động`: SonEXEC hiển thị nút xác nhận. Người dùng bấm `Chấp nhận lệnh` mới vào lệnh.
- `Tự động hoàn toàn`: SonEXEC tự vào lệnh khi đủ điều kiện an toàn.

Mặc định là `Chỉ cảnh báo`.

## Điều kiện auto trade

SonEXEC chỉ tự động đặt lệnh khi tất cả điều kiện đạt:

- MT5 đã kết nối.
- Chế độ là `Tự động hoàn toàn`.
- `allow_auto_trade = true`.
- Confidence đạt ngưỡng người dùng đặt.
- Signal chưa quá cũ.
- Spread không vượt ngưỡng.
- Drawdown không vượt ngưỡng.
- Số lệnh đang mở chưa đạt `max_open_trades`.
- Không bị khóa giao dịch.
- Risk level không phải `Cao`.
- Symbol đúng.
- Free margin đủ.
- Nếu bật yêu cầu SL, lệnh phải có SL.

Nếu không đạt, SonEXEC không vào lệnh và ghi rõ lý do bằng tiếng Việt.

## Lot mode

- `Lot thủ công`: người dùng nhập lot trực tiếp.
- `Lot theo % rủi ro`: tính lot theo equity/balance, risk % và khoảng cách SL.
- `Lot theo SonFED`: nhận lot đề xuất từ SonFED nhưng không vượt `max_lot_per_trade`.

SonEXEC không tự tăng lot vượt giới hạn người dùng đặt.

## Startup Windows

Trong tab `Cài đặt`, dùng nút:

- `Bật startup Windows`: tạo file `.bat` trong Startup folder.
- `Tắt startup Windows`: xóa file startup.

Module liên quan nằm tại:

```text
modules/windows_service.py
```

## Lưu ý vận hành

- Luôn chạy thử trên tài khoản demo trước.
- Kiểm tra đúng tên symbol broker dùng, ví dụ `XAUUSD`, `XAUUSDm`, `GOLD`.
- Không bật `Tự động hoàn toàn` nếu chưa kiểm tra kỹ risk limit.
- SonEXEC ưu tiên theo thứ tự: lệnh thủ công của người dùng, cài đặt rủi ro của người dùng, đề xuất từ SonFED, logic tự động của SonEXEC.
