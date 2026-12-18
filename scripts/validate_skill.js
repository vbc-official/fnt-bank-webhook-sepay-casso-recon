#!/usr/bin/env node
"use strict";

const fs = require("fs");
const path = require("path");

const SKILL_SPEC = {
  "id": "402",
  "slug": "fnt-bank-webhook-sepay-casso-recon",
  "title": "Xử lý Webhook biến động số dư (SePay, Casso) tự động gạch nợ đơn hàng",
  "description": "Thiết kế hệ thống tiếp nhận webhook biến động số dư ngân hàng từ SePay, Casso hoặc cổng đồng bộ giao dịch, xác thực chữ ký, chống xử lý trùng (idempotency), bóc tách mã đơn và gạch nợ an toàn.",
  "category": "Tích hợp Web/App & Fintech Việt Nam",
  "language": "vi",
  "nd30Compliant": false,
  "inputsRequired": [
    {
      "field": "Thông tin cấu hình Webhook Provider",
      "detail": "Nhà cung cấp (SePay/Casso), Secret Token / API Key xác thực và danh sách IP whitelist (nếu có)."
    },
    {
      "field": "Quy tắc định dạng mã đơn hàng",
      "detail": "Prefix và mẫu Regex nhận diện mã đơn trong nội dung chuyển khoản (ví dụ /DH\\d{8,12}/i)."
    },
    {
      "field": "Chính sách xử lý sai lệch số tiền",
      "detail": "Ngưỡng dung sai (thường 0 VND), quy tắc xử lý khi khách chuyển thiếu (ghi nhận thanh toán một phần) hoặc chuyển thừa (cộng ví/hoàn)."
    },
    {
      "field": "Cơ chế lưu trữ giao dịch ngân hàng",
      "detail": "Bảng bank_transactions với khóa duy nhất (unique constraint) trên cặp (provider, provider_tx_id hoặc reference_code)."
    }
  ],
  "workflowSteps": [
    {
      "stepTitle": "Xác thực nguồn gốc và tính hợp lệ của Webhook",
      "actions": [
        "Kiểm tra header Authorization / Secure-Token bằng hàm so sánh hằng thời gian (timingSafeEqual) để chống timing attack.",
        "Xác minh loại giao dịch là tiền vào (transferType === 'in' hoặc amount > 0) và tài khoản nhận thuộc danh sách tài khoản cấu hình của hệ thống."
      ]
    },
    {
      "stepTitle": "Lưu vết giao dịch thô và chống trùng lặp (Idempotency)",
      "actions": [
        "Insert bản ghi vào bảng bank_transactions với unique key là mã giao dịch duy nhất từ ngân hàng/SePay/Casso; nếu trùng khóa thì trả HTTP 200 OK ngay để provider không retry.",
        "Lưu toàn bộ raw JSON payload và headers để phục vụ truy vết khi cần đối soát thủ công."
      ]
    },
    {
      "stepTitle": "Bóc tách mã đơn hàng bằng Regex và chuẩn hóa nội dung",
      "actions": [
        "Chuẩn hóa chuỗi content (uppercase, loại bỏ khoảng trắng thừa hoặc dấu gạch ngang phát sinh do ngân hàng chèn thêm) trước khi khớp Regex.",
        "Nếu không tìm thấy mã đơn hợp lệ, đánh dấu giao dịch trạng thái UNMATCHED và đẩy cảnh báo về kênh vận hành/CSKH."
      ]
    },
    {
      "stepTitle": "Khóa đơn hàng trong Transaction và kiểm tra số tiền",
      "actions": [
        "Mở Database Transaction, thực hiện SELECT ... FOR UPDATE trên bản ghi đơn hàng để tránh race condition khi webhook gửi song song.",
        "Kiểm tra trạng thái đơn hiện tại (chỉ gạch nợ nếu đang PENDING/PARTIAL) và so sánh tổng tiền đã nhận với giá trị đơn hàng."
      ]
    },
    {
      "stepTitle": "Cập nhật trạng thái đơn, kích hoạt dịch vụ và phản hồi HTTP",
      "actions": [
        "Cập nhật trạng thái đơn sang PAID (hoặc PARTIAL_PAID nếu thiếu), ghi nhận thời điểm thanh toán và phát sự kiện (event/outbox) để xuất hóa đơn hoặc tạo vận đơn.",
        "Trả về HTTP 200 OK với JSON xác nhận nhanh trong vòng < 3 giây; các tác vụ nặng như gửi email/ZNS đẩy sang hàng đợi bất đồng bộ."
      ]
    }
  ],
  "rules": [
    "Idempotency Key bắt buộc: UNIQUE(bank_code, reference_number, transaction_date) hoặc UNIQUE(provider_tx_id).",
    "Điều kiện gạch nợ hoàn tất: sum(matched_inflow_amount) >= order.total_amount - allowed_tolerance (khuyến nghị allowed_tolerance = 0).",
    "Thời gian phản hồi endpoint webhook <= 3000ms để tránh nhà cung cấp timeout và bắn lại liên tục."
  ],
  "pitfalls": [
    "Không kiểm tra unique transaction ID dẫn đến việc provider retry khi mạng chập chờn làm đơn hàng bị gạch nợ hoặc cộng tiền ví 2 lần.",
    "Tin tưởng hoàn toàn vào nội dung chuyển khoản mà không kiểm tra chiều giao dịch (tiền ra vs tiền vào) hoặc không kiểm tra số tài khoản nhận.",
    "Thực hiện gửi email, gọi API giao vận đồng bộ ngay trong request webhook khiến API bị timeout 504."
  ],
  "checklist": [
    "Endpoint POST /webhooks/bank-transfer đã cấu hình xác thực Token và logging raw payload.",
    "Migration tạo bảng bank_transactions với Unique Index chống trùng giao dịch.",
    "Bộ test case bao phủ: chuyển đúng, chuyển thiếu, chuyển thừa, gửi trùng webhook 2 lần, sai chữ ký và không tìm thấy mã đơn.",
    "Cơ chế cảnh báo giao dịch UNMATCHED cho bộ phận kế toán/CSKH xử lý."
  ]
};

function buildTemplate() {
  const tpl = {};
  for (const item of SKILL_SPEC.inputsRequired) {
    tpl[item.field] = "";
  }
  return tpl;
}

function validateInput(payload) {
  const present = [];
  const missing = [];
  for (const item of SKILL_SPEC.inputsRequired) {
    const val = payload[item.field];
    if (val === undefined || val === null || String(val).trim() === "") missing.push(item.field);
    else present.push(item.field);
  }
  const total = SKILL_SPEC.inputsRequired.length;
  const score = total > 0 ? Math.round((present.length / total) * 1000) / 10 : 100;
  return { slug: SKILL_SPEC.slug, ready: missing.length === 0, readinessPercent: score, presentFields: present, missingFields: missing };
}

function main() {
  const args = process.argv.slice(2);
  const tplIdx = args.indexOf("--template");
  if (tplIdx !== -1 && args[tplIdx + 1]) {
    const target = path.resolve(args[tplIdx + 1]);
    fs.writeFileSync(target, JSON.stringify(buildTemplate(), null, 2) + "\n", "utf8");
    console.log("Created template:", target);
    return;
  }
  const valIdx = args.indexOf("--validate");
  if (valIdx !== -1 && args[valIdx + 1]) {
    const result = validateInput(JSON.parse(fs.readFileSync(path.resolve(args[valIdx + 1]), "utf8")));
    console.log(JSON.stringify(result, null, 2));
    if (!result.ready) process.exitCode = 2;
    return;
  }
  if (args.includes("--checklist")) {
    SKILL_SPEC.checklist.forEach((item, i) => console.log(`${i + 1}. [ ] ${item}`));
    return;
  }
  console.log(JSON.stringify({
    id: SKILL_SPEC.id,
    slug: SKILL_SPEC.slug,
    title: SKILL_SPEC.title,
    category: SKILL_SPEC.category,
    requiredFields: SKILL_SPEC.inputsRequired.map((x) => x.field),
  }, null, 2));
}

if (require.main === module) {
  main();
}

module.exports = { SKILL_SPEC, buildTemplate, validateInput };
