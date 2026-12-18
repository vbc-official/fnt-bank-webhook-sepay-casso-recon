#!/usr/bin/env python3
"""Python runner and input validator for fnt-bank-webhook-sepay-casso-recon."""

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

SKILL_SPEC: Dict[str, Any] = json.loads(r"""{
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
}""")


def build_template() -> Dict[str, str]:
    """Create starter JSON keyed by every required field."""
    return {item["field"]: "" for item in SKILL_SPEC["inputsRequired"]}


def validate_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Validate input JSON against required fields."""
    missing: List[str] = []
    present: List[str] = []
    for item in SKILL_SPEC["inputsRequired"]:
        field = item["field"]
        val = payload.get(field)
        if val is None or (isinstance(val, str) and not val.strip()):
            missing.append(field)
        else:
            present.append(field)
    total = len(SKILL_SPEC["inputsRequired"])
    score = round((len(present) / total) * 100, 1) if total else 100.0
    return {
        "skill": SKILL_SPEC["slug"],
        "ready": len(missing) == 0,
        "readinessPercent": score,
        "presentFields": present,
        "missingFields": missing,
    }


def render_runbook(payload: Dict[str, Any]) -> str:
    """Render structured Markdown runbook from supplied inputs."""
    lines = [
        f"# Runbook: [{SKILL_SPEC['id']}] {SKILL_SPEC['title']}",
        f"- Category: {SKILL_SPEC['category']}",
        "",
        "## Provided Inputs",
    ]
    for item in SKILL_SPEC["inputsRequired"]:
        field = item["field"]
        lines.append(f"- **{field}**: {payload.get(field, '<missing>')}")
    lines.append("")
    lines.append("## Workflow Steps")
    for idx, step in enumerate(SKILL_SPEC["workflowSteps"], start=1):
        lines.append(f"{idx}. **{step['stepTitle']}**")
        for act in step["actions"]:
            lines.append(f"   - {act}")
    lines.append("")
    lines.append("## Checklist")
    for chk in SKILL_SPEC["checklist"]:
        lines.append(f"- [ ] {chk}")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=f"Runner for {SKILL_SPEC['slug']}")
    parser.add_argument("--info", action="store_true")
    parser.add_argument("--checklist", action="store_true")
    parser.add_argument("--template", metavar="FILE")
    parser.add_argument("--validate", metavar="FILE")
    parser.add_argument("--runbook", metavar="FILE")
    args = parser.parse_args()

    if args.template:
        out_path = Path(args.template)
        out_path.write_text(json.dumps(build_template(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Wrote starter input template to {out_path}")
        return 0
    if args.validate:
        data = json.loads(Path(args.validate).read_text(encoding="utf-8"))
        report = validate_payload(data)
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0 if report["ready"] else 2
    if args.runbook:
        data = json.loads(Path(args.runbook).read_text(encoding="utf-8"))
        print(render_runbook(data))
        return 0
    if args.checklist:
        for idx, chk in enumerate(SKILL_SPEC["checklist"], start=1):
            print(f"{idx}. [ ] {chk}")
        return 0

    print(json.dumps({
        "id": SKILL_SPEC["id"],
        "slug": SKILL_SPEC["slug"],
        "title": SKILL_SPEC["title"],
        "category": SKILL_SPEC["category"],
        "requiredInputCount": len(SKILL_SPEC["inputsRequired"]),
        "workflowStepCount": len(SKILL_SPEC["workflowSteps"]),
    }, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
