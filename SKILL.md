---
name: fnt-bank-webhook-sepay-casso-recon
description: >-
  Kích hoạt khi: Cần tự động xác nhận đơn hàng 'Đã thanh toán' ngay khi khách chuyển khoản VietQR về tài khoản ngân hàng công ty hoặc cá nhân. Thiết kế hệ thống tiếp nhận webhook biến động số dư ngân hàng từ SePay, Casso hoặc cổng đồng bộ giao dịch, xác thực chữ ký, chống xử lý trùng (idempotency), bóc tách mã đơn và gạch nợ an toàn. Đầu ra: Endpoint POST /webhooks/bank-transfer đã cấu hình xác thực Token và logging raw payload.
---

# Xử lý Webhook biến động số dư (SePay, Casso) tự động gạch nợ đơn hàng

> **Nhóm chuyên môn:** Tích hợp Web/App & Fintech Việt Nam | **Repository:** `vbc-official/fnt-bank-webhook-sepay-casso-recon`

## 1. Khi nào kích hoạt
- Cần tự động xác nhận đơn hàng 'Đã thanh toán' ngay khi khách chuyển khoản VietQR về tài khoản ngân hàng công ty hoặc cá nhân.
- Tích hợp các dịch vụ đọc biến động số dư phổ biến tại Việt Nam như SePay, Casso hoặc webhook ngân hàng doanh nghiệp.
- Cần xử lý các tình huống thực tế như khách chuyển thiếu tiền, chuyển thừa tiền, chuyển 2 lần hoặc sai cú pháp nội dung.

## 2. Căn cứ pháp lý & Chuẩn nghiệp vụ
- Cơ chế xác thực Webhook của SePay (API Key / Bearer Token trong header Authorization) và Casso (Secure-Token / Webhook Signature).
- Nguyên tắc kế toán đối soát công nợ: chỉ gạch nợ khi giao dịch là tiền vào (credit / transferType === 'in') và khớp số tiền hợp lệ.
- Nguyên tắc thiết kế API Idempotent và khóa bi quan (Pessimistic Locking / SELECT FOR UPDATE) trong CSDL giao dịch.

## 3. Dữ liệu đầu vào cần thu thập
| Thông tin cần có | Mô tả & Yêu cầu cụ thể |
| :--- | :--- |
| **Thông tin cấu hình Webhook Provider** | Nhà cung cấp (SePay/Casso), Secret Token / API Key xác thực và danh sách IP whitelist (nếu có). |
| **Quy tắc định dạng mã đơn hàng** | Prefix và mẫu Regex nhận diện mã đơn trong nội dung chuyển khoản (ví dụ /DH\d{8,12}/i). |
| **Chính sách xử lý sai lệch số tiền** | Ngưỡng dung sai (thường 0 VND), quy tắc xử lý khi khách chuyển thiếu (ghi nhận thanh toán một phần) hoặc chuyển thừa (cộng ví/hoàn). |
| **Cơ chế lưu trữ giao dịch ngân hàng** | Bảng bank_transactions với khóa duy nhất (unique constraint) trên cặp (provider, provider_tx_id hoặc reference_code). |

## 4. Quy trình thực hiện từng bước
### Bước 1: Xác thực nguồn gốc và tính hợp lệ của Webhook
  - Kiểm tra header Authorization / Secure-Token bằng hàm so sánh hằng thời gian (timingSafeEqual) để chống timing attack.
  - Xác minh loại giao dịch là tiền vào (transferType === 'in' hoặc amount > 0) và tài khoản nhận thuộc danh sách tài khoản cấu hình của hệ thống.

### Bước 2: Lưu vết giao dịch thô và chống trùng lặp (Idempotency)
  - Insert bản ghi vào bảng bank_transactions với unique key là mã giao dịch duy nhất từ ngân hàng/SePay/Casso; nếu trùng khóa thì trả HTTP 200 OK ngay để provider không retry.
  - Lưu toàn bộ raw JSON payload và headers để phục vụ truy vết khi cần đối soát thủ công.

### Bước 3: Bóc tách mã đơn hàng bằng Regex và chuẩn hóa nội dung
  - Chuẩn hóa chuỗi content (uppercase, loại bỏ khoảng trắng thừa hoặc dấu gạch ngang phát sinh do ngân hàng chèn thêm) trước khi khớp Regex.
  - Nếu không tìm thấy mã đơn hợp lệ, đánh dấu giao dịch trạng thái UNMATCHED và đẩy cảnh báo về kênh vận hành/CSKH.

### Bước 4: Khóa đơn hàng trong Transaction và kiểm tra số tiền
  - Mở Database Transaction, thực hiện SELECT ... FOR UPDATE trên bản ghi đơn hàng để tránh race condition khi webhook gửi song song.
  - Kiểm tra trạng thái đơn hiện tại (chỉ gạch nợ nếu đang PENDING/PARTIAL) và so sánh tổng tiền đã nhận với giá trị đơn hàng.

### Bước 5: Cập nhật trạng thái đơn, kích hoạt dịch vụ và phản hồi HTTP
  - Cập nhật trạng thái đơn sang PAID (hoặc PARTIAL_PAID nếu thiếu), ghi nhận thời điểm thanh toán và phát sự kiện (event/outbox) để xuất hóa đơn hoặc tạo vận đơn.
  - Trả về HTTP 200 OK với JSON xác nhận nhanh trong vòng < 3 giây; các tác vụ nặng như gửi email/ZNS đẩy sang hàng đợi bất đồng bộ.

## 5. Công thức & Quy tắc kiểm soát
- Idempotency Key bắt buộc: UNIQUE(bank_code, reference_number, transaction_date) hoặc UNIQUE(provider_tx_id).
- Điều kiện gạch nợ hoàn tất: sum(matched_inflow_amount) >= order.total_amount - allowed_tolerance (khuyến nghị allowed_tolerance = 0).
- Thời gian phản hồi endpoint webhook <= 3000ms để tránh nhà cung cấp timeout và bắn lại liên tục.

## 6. Lỗi thường gặp & Checklist nghiệm thu
### Lỗi thực tế cần tránh
- [!] Không kiểm tra unique transaction ID dẫn đến việc provider retry khi mạng chập chờn làm đơn hàng bị gạch nợ hoặc cộng tiền ví 2 lần.
- [!] Tin tưởng hoàn toàn vào nội dung chuyển khoản mà không kiểm tra chiều giao dịch (tiền ra vs tiền vào) hoặc không kiểm tra số tài khoản nhận.
- [!] Thực hiện gửi email, gọi API giao vận đồng bộ ngay trong request webhook khiến API bị timeout 504.

### Checklist đầu ra bắt buộc
- [ ] Endpoint POST /webhooks/bank-transfer đã cấu hình xác thực Token và logging raw payload.
- [ ] Migration tạo bảng bank_transactions với Unique Index chống trùng giao dịch.
- [ ] Bộ test case bao phủ: chuyển đúng, chuyển thiếu, chuyển thừa, gửi trùng webhook 2 lần, sai chữ ký và không tìm thấy mã đơn.
- [ ] Cơ chế cảnh báo giao dịch UNMATCHED cho bộ phận kế toán/CSKH xử lý.
