# A7 — Header rate-limit thật (2026-12-18/19)

## Kết luận
- `/chat/completions` thật (openrouter/free, task `chat`/stage `a7_probe`, 2026-12-18 04:55:43 GMT) **không trả** header `X-RateLimit-*`/`x-ratelimit-*` nào. Các header có mặt: `access-control-allow-origin, access-control-expose-headers, alt-svc, cf-cache-status, cf-ray, connection, content-encoding, content-type, date, permissions-policy, referrer-policy, server, set-cookie, strict-transport-security, transfer-encoding, vary, via, x-content-type-options, x-generation-id, x-openrouter-release`.
- Vì vậy `trust_rate_headers: false` trong `configs/providers.yaml` là đúng; nguồn hạn mức chuẩn là `GET /key` (`free_model_daily_requests`) + ledger.
- `/key` đồng bộ lúc đó: `free_model_daily_requests.used=72, limit=1000, remaining=928`; ledger cục bộ đã dùng 33 request trước A7 (34 sau khi A7 ghi) ⇒ `runtime_limit = remaining + used = 928 + 33 = 961` (khóa trong `ledger.runtime_limit`, nguồn `key.free_model_daily_requests`).
- Ngày 2026-12-19 (reset 00:00 UTC = 07:00 GMT+7): `/key --online` trả `runtime_limit=1006` (= remaining 1000 + local used 6), trần hiệu dụng vẫn là `configured_limit=1000`, `usable=900`.
- Log `data/logs/rate_headers.jsonl` (578 dòng) chỉ chứa header đã lọc (`authorization`, `cookie`, `x-api-key` bị loại); quét chuỗi: `{'sk-or-': False, 'authorization': False, 'bearer': False, 'api_key': False}`.
- Các dòng có `x-ratelimit-*` (71 dòng) đều thuộc model test cũ `test/vision:free` (fixture), không phải response thật: {'test/vision:free/text': 71}.
- 429 theo phút → `RateLimited` có backoff/`Retry-After`; 429 ngày (`free-models-per-day`) → `QuotaExhausted`, dừng ngay. Ghi nhận vận hành 2026-12-19 02:03–02:06 UTC: HTTP 503 lặp lại từ provider Nvidia (`content safety screening is temporarily unavailable`) và 429 upstream từ Google AI Studio cho Gemma ⇒ vision tạm thời không khả dụng; client đã ghi đủ mọi attempt vào ledger (mã `http_503`), không ghi đè, không bỏ qua lỗi.

## Bằng chứng
- `data/logs/rate_headers.jsonl` (dòng `task=chat` cuối cùng)
- `data/work/_global/work.sqlite` bảng `api_calls` (các dòng `stage=a7_probe`, `S6-page`)
- `data/bench/a7_rate_headers.json`
