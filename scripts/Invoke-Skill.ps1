<#
.SYNOPSIS
PowerShell runner for standalone skill repository fnt-bank-webhook-sepay-casso-recon.
#>
[CmdletBinding()]
param(
    [ValidateSet('Info', 'Checklist', 'Template', 'Validate', 'InstallLocal')]
    [string]$Mode = 'Info',
    [string]$Path = '',
    [string]$TargetDir = '.agents/skills/fnt-bank-webhook-sepay-casso-recon'
)

$ErrorActionPreference = 'Stop'
$SkillId = '402'
$SkillSlug = 'fnt-bank-webhook-sepay-casso-recon'
$RepoUrl = 'https://github.com/vbc-official/fnt-bank-webhook-sepay-casso-recon.git'

$RequiredInputs = @(
    @{ Field = 'Thông tin cấu hình Webhook Provider'; Detail = 'Nhà cung cấp (SePay/Casso), Secret Token / API Key xác thực và danh sách IP whitelist (nếu có).' },
    @{ Field = 'Quy tắc định dạng mã đơn hàng'; Detail = 'Prefix và mẫu Regex nhận diện mã đơn trong nội dung chuyển khoản (ví dụ /DH\d{8,12}/i).' },
    @{ Field = 'Chính sách xử lý sai lệch số tiền'; Detail = 'Ngưỡng dung sai (thường 0 VND), quy tắc xử lý khi khách chuyển thiếu (ghi nhận thanh toán một phần) hoặc chuyển thừa (cộng ví/hoàn).' },
    @{ Field = 'Cơ chế lưu trữ giao dịch ngân hàng'; Detail = 'Bảng bank_transactions với khóa duy nhất (unique constraint) trên cặp (provider, provider_tx_id hoặc reference_code).' }
)
$Checklist = @(
    'Endpoint POST /webhooks/bank-transfer đã cấu hình xác thực Token và logging raw payload.',
    'Migration tạo bảng bank_transactions với Unique Index chống trùng giao dịch.',
    'Bộ test case bao phủ: chuyển đúng, chuyển thiếu, chuyển thừa, gửi trùng webhook 2 lần, sai chữ ký và không tìm thấy mã đơn.',
    'Cơ chế cảnh báo giao dịch UNMATCHED cho bộ phận kế toán/CSKH xử lý.'
)

switch ($Mode) {
    'Info' {
        [PSCustomObject]@{
            Id = $SkillId
            Slug = $SkillSlug
            Title = 'Xử lý Webhook biến động số dư (SePay, Casso) tự động gạch nợ đơn hàng'
            Category = 'Tích hợp Web/App & Fintech Việt Nam'
            RequiredInputs = $RequiredInputs.Count
            ChecklistItems = $Checklist.Count
            CloneCommand = "git clone $RepoUrl $TargetDir"
        } | Format-List
    }
    'Checklist' {
        for ($i = 0; $i -lt $Checklist.Count; $i++) {
            Write-Output ("{0}. [ ] {1}" -f ($i + 1), $Checklist[$i])
        }
    }
    'Template' {
        $outPath = if ($Path) { $Path } else { "$SkillSlug-input.json" }
        $tpl = [ordered]@{}
        foreach ($item in $RequiredInputs) { $tpl[$item.Field] = '' }
        $tpl | ConvertTo-Json -Depth 4 | Set-Content -Path $outPath -Encoding UTF8
        Write-Output "Created template at $outPath"
    }
    'Validate' {
        if (-not $Path -or -not (Test-Path $Path)) { throw "Provide an existing JSON file via -Path." }
        $payload = Get-Content -Path $Path -Raw -Encoding UTF8 | ConvertFrom-Json
        $missing = @()
        $present = @()
        foreach ($item in $RequiredInputs) {
            $f = $item.Field
            $val = $payload.$f
            if ($null -eq $val -or [string]::IsNullOrWhiteSpace([string]$val)) { $missing += $f } else { $present += $f }
        }
        [PSCustomObject]@{ Skill = $SkillSlug; Ready = ($missing.Count -eq 0); Present = $present; Missing = $missing } | ConvertTo-Json -Depth 4
        if ($missing.Count -gt 0) { exit 2 }
    }
    'InstallLocal' {
        git clone $RepoUrl $TargetDir
    }
}
