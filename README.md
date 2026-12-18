# Xử lý Webhook biến động số dư (SePay, Casso) tự động gạch nợ đơn hàng

> **Nhóm chuyên môn:** Tích hợp Web/App & Fintech Việt Nam | **Kho độc lập:** `vbc-official/fnt-bank-webhook-sepay-casso-recon` | **Giấy phép:** MIT

Thiết kế hệ thống tiếp nhận webhook biến động số dư ngân hàng từ SePay, Casso hoặc cổng đồng bộ giao dịch, xác thực chữ ký, chống xử lý trùng (idempotency), bóc tách mã đơn và gạch nợ an toàn.

---

## 1. Chức năng cốt lõi của Skill

Skill này giúp AI Agent và người dùng thực hiện trọn vẹn nghiệp vụ **Xử lý Webhook biến động số dư (SePay, Casso) tự động gạch nợ đơn hàng** theo quy trình chuẩn hóa:
1. **Kiểm tra & thu thập đủ đầu vào bắt buộc:** Tự động rà soát 4 trường dữ liệu đầu vào trước khi xử lý.
2. **Thực thi theo quy trình 5 bước chuẩn:** Dẫn dắt từng bước từ phân tích điều kiện, áp dụng căn cứ pháp lý đến hoàn thiện hồ sơ/kết quả đầu ra.
3. **Kiểm soát rủi ro & nghiệm thu:** Áp dụng các quy tắc kiểm soát bắt buộc, cảnh báo lỗi thường gặp và xuất checklist nghiệm thu 4 điểm.

## 2. Khi nào kích hoạt & Câu lệnh gọi mẫu

- Cần tự động xác nhận đơn hàng 'Đã thanh toán' ngay khi khách chuyển khoản VietQR về tài khoản ngân hàng công ty hoặc cá nhân.
- Tích hợp các dịch vụ đọc biến động số dư phổ biến tại Việt Nam như SePay, Casso hoặc webhook ngân hàng doanh nghiệp.
- Cần xử lý các tình huống thực tế như khách chuyển thiếu tiền, chuyển thừa tiền, chuyển 2 lần hoặc sai cú pháp nội dung.

**Ví dụ câu lệnh gọi AI Agent (Prompt mẫu):**
- *"Áp dụng skill `fnt-bank-webhook-sepay-casso-recon` để thực hiện: Xử lý Webhook biến động số dư (SePay, Casso) tự động gạch nợ đơn hàng."*
- *"Kiểm tra dữ liệu đầu vào và lập checklist nghiệm thu cho nghiệp vụ Xử lý Webhook biến động số dư (SePay, Casso) tự động gạch nợ đơn hàng."*
- *"Hướng dẫn chi tiết từng bước và cảnh báo lỗi thường gặp khi làm Xử lý Webhook biến động số dư (SePay, Casso) tự động gạch nợ đơn hàng."*

## 3. Căn cứ pháp lý & Chuẩn nghiệp vụ

- Cơ chế xác thực Webhook của SePay (API Key / Bearer Token trong header Authorization) và Casso (Secure-Token / Webhook Signature).
- Nguyên tắc kế toán đối soát công nợ: chỉ gạch nợ khi giao dịch là tiền vào (credit / transferType === 'in') và khớp số tiền hợp lệ.
- Nguyên tắc thiết kế API Idempotent và khóa bi quan (Pessimistic Locking / SELECT FOR UPDATE) trong CSDL giao dịch.

## 4. Dữ liệu đầu vào cần chuẩn bị

| Trường dữ liệu | Mô tả & Yêu cầu cụ thể |
| :--- | :--- |
| **Thông tin cấu hình Webhook Provider** | Nhà cung cấp (SePay/Casso), Secret Token / API Key xác thực và danh sách IP whitelist (nếu có). |
| **Quy tắc định dạng mã đơn hàng** | Prefix và mẫu Regex nhận diện mã đơn trong nội dung chuyển khoản (ví dụ /DH\d{8,12}/i). |
| **Chính sách xử lý sai lệch số tiền** | Ngưỡng dung sai (thường 0 VND), quy tắc xử lý khi khách chuyển thiếu (ghi nhận thanh toán một phần) hoặc chuyển thừa (cộng ví/hoàn). |
| **Cơ chế lưu trữ giao dịch ngân hàng** | Bảng bank_transactions với khóa duy nhất (unique constraint) trên cặp (provider, provider_tx_id hoặc reference_code). |

**Mẫu JSON đầu vào (`input.json`):**
```json
{
  "Thông tin cấu hình Webhook Provider": "<Nhà cung cấp (SePay/Casso), Secret Token / API K>",
  "Quy tắc định dạng mã đơn hàng": "<Prefix và mẫu Regex nhận diện mã đơn trong nội d>",
  "Chính sách xử lý sai lệch số tiền": "<Ngưỡng dung sai (thường 0 VND), quy tắc xử lý kh>",
  "Cơ chế lưu trữ giao dịch ngân hàng": "<Bảng bank_transactions với khóa duy nhất (unique>"
}
```

## 5. Quy trình thực hiện chi tiết từng bước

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

## 6. Công thức, Định mức & Quy tắc kiểm soát

- Idempotency Key bắt buộc: UNIQUE(bank_code, reference_number, transaction_date) hoặc UNIQUE(provider_tx_id).
- Điều kiện gạch nợ hoàn tất: sum(matched_inflow_amount) >= order.total_amount - allowed_tolerance (khuyến nghị allowed_tolerance = 0).
- Thời gian phản hồi endpoint webhook <= 3000ms để tránh nhà cung cấp timeout và bắn lại liên tục.

## 7. Lỗi thường gặp & Checklist nghiệm thu

### Lỗi thực tế cần tránh
- [!] Không kiểm tra unique transaction ID dẫn đến việc provider retry khi mạng chập chờn làm đơn hàng bị gạch nợ hoặc cộng tiền ví 2 lần.
- [!] Tin tưởng hoàn toàn vào nội dung chuyển khoản mà không kiểm tra chiều giao dịch (tiền ra vs tiền vào) hoặc không kiểm tra số tài khoản nhận.
- [!] Thực hiện gửi email, gọi API giao vận đồng bộ ngay trong request webhook khiến API bị timeout 504.

### Checklist đầu ra bắt buộc
- [ ] Endpoint POST /webhooks/bank-transfer đã cấu hình xác thực Token và logging raw payload.
- [ ] Migration tạo bảng bank_transactions với Unique Index chống trùng giao dịch.
- [ ] Bộ test case bao phủ: chuyển đúng, chuyển thiếu, chuyển thừa, gửi trùng webhook 2 lần, sai chữ ký và không tìm thấy mã đơn.
- [ ] Cơ chế cảnh báo giao dịch UNMATCHED cho bộ phận kế toán/CSKH xử lý.

## 8. Hướng dẫn Cài đặt & Cấu trúc Kho

### Cài đặt trực tiếp vào dự án / công cụ AI
```bash
git clone https://github.com/vbc-official/fnt-bank-webhook-sepay-casso-recon.git
```

- **Antigravity Plugin:** chép thư mục này vào `%USERPROFILE%\.gemini\config\plugins\fnt-bank-webhook-sepay-casso-recon` (Windows) hoặc `~/.gemini/config/plugins/fnt-bank-webhook-sepay-casso-recon` (macOS/Linux).
- **Standalone Skill (Antigravity / Claude Code / Codex / Cursor / Gemini CLI):** chép `skills/fnt-bank-webhook-sepay-casso-recon/` vào `.agents/skills/fnt-bank-webhook-sepay-casso-recon` hoặc `.claude/skills/fnt-bank-webhook-sepay-casso-recon`.

### Cấu trúc tệp trong Repository
```text
fnt-bank-webhook-sepay-casso-recon/
├── SKILL.md                              # Hướng dẫn chuẩn cho AI Agent (YAML + 6 mục)
├── skills/fnt-bank-webhook-sepay-casso-recon/SKILL.md         # Bản tương thích Plugin/Agents
├── plugin.json                           # Metadata Antigravity Plugin
├── README.md                             # Tài liệu hướng dẫn đầy đủ
└── assets/icon.svg
```

## Giấy phép

MIT License - Copyright (c) 2026 Vietnam Enterprise Community Development Co., Ltd. (VBC).
