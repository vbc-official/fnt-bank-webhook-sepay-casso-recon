#!/usr/bin/env bash
set -euo pipefail

SKILL_ID="402"
SKILL_SLUG="fnt-bank-webhook-sepay-casso-recon"
REPO_URL="https://github.com/vbc-official/fnt-bank-webhook-sepay-casso-recon.git"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

show_help() {
  cat <<EOF
Usage: bash scripts/quickstart.sh [--info | --inputs | --checklist | --template FILE | --validate FILE | --install DIR]
Skill: [${SKILL_ID}] ${SKILL_SLUG}
EOF
}

show_info() {
  printf 'Skill ID: %s\n' "${SKILL_ID}"
  printf 'Slug:     %s\n' "${SKILL_SLUG}"
  printf 'Repo:     %s\n' "${REPO_URL}"
}

show_inputs() {
  printf 'Required inputs for %s:\n' "${SKILL_SLUG}"
  printf '  - %s: %s\n' "Thông tin cấu hình Webhook Provider" "Nhà cung cấp (SePay/Casso), Secret Token / API Key xác thực và danh sách IP whitelist (nếu có)."
  printf '  - %s: %s\n' "Quy tắc định dạng mã đơn hàng" "Prefix và mẫu Regex nhận diện mã đơn trong nội dung chuyển khoản (ví dụ /DH\d{8,12}/i)."
  printf '  - %s: %s\n' "Chính sách xử lý sai lệch số tiền" "Ngưỡng dung sai (thường 0 VND), quy tắc xử lý khi khách chuyển thiếu (ghi nhận thanh toán một phần) hoặc chuyển thừa (cộng ví/hoàn)."
  printf '  - %s: %s\n' "Cơ chế lưu trữ giao dịch ngân hàng" "Bảng bank_transactions với khóa duy nhất (unique constraint) trên cặp (provider, provider_tx_id hoặc reference_code)."
}

show_checklist() {
  printf 'Verification checklist for %s:\n' "${SKILL_SLUG}"
  printf '%s\n' "1. [ ] Endpoint POST /webhooks/bank-transfer đã cấu hình xác thực Token và logging raw payload."
  printf '%s\n' "2. [ ] Migration tạo bảng bank_transactions với Unique Index chống trùng giao dịch."
  printf '%s\n' "3. [ ] Bộ test case bao phủ: chuyển đúng, chuyển thiếu, chuyển thừa, gửi trùng webhook 2 lần, sai chữ ký và không tìm thấy mã đơn."
  printf '%s\n' "4. [ ] Cơ chế cảnh báo giao dịch UNMATCHED cho bộ phận kế toán/CSKH xử lý."
}

MODE="${1:---info}"
case "${MODE}" in
  --help|-h) show_help ;;
  --info) show_info ;;
  --inputs) show_inputs ;;
  --checklist) show_checklist ;;
  --template)
    OUT_FILE="${2:-input-template.json}"
    if command -v python >/dev/null 2>&1; then python "${SCRIPT_DIR}/run_skill.py" --template "${OUT_FILE}"; else node "${SCRIPT_DIR}/validate_skill.js" --template "${OUT_FILE}"; fi
    ;;
  --validate)
    IN_FILE="${2:?Missing input JSON file path}"
    if command -v python >/dev/null 2>&1; then python "${SCRIPT_DIR}/run_skill.py" --validate "${IN_FILE}"; else node "${SCRIPT_DIR}/validate_skill.js" --validate "${IN_FILE}"; fi
    ;;
  --install)
    TARGET_DIR="${2:-.agents/skills/${SKILL_SLUG}}"
    git clone "${REPO_URL}" "${TARGET_DIR}"
    ;;
  *)
    show_help
    exit 1
    ;;
esac
