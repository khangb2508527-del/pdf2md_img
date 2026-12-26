# W4 — Ngân sách request nguyên tử, hợp đồng provider, kế hoạch theo hạn mức

Mục tiêu: sách dài chạy được trong nhiều ngày với ~1000 request/ngày, không vượt hạn mức, không đốt request vô ích, đổi nhà cung cấp mà không sửa pipeline.

## Hiện trạng (đo trong code/config)
- `configs/providers.yaml`: `daily_limit 1000`, `reserve 100`, `soft_stop 900`, `hard_stop 950`, `requests_per_minute 10`, `count_failed_attempts: true`.
- `core/ledger.py` (SQLite): có `can_spend()`, `record()` **và** `reserve_slot()/finish_slot()` (giao dịch `BEGIN IMMEDIATE`, đếm cả suất đã đặt).
- **#34.1:** `ORFreeClient.chat` gọi `can_spend()` rồi `record()` *sau* phản hồi → hai tiến trình (web UI + CLI) hoặc nhiều luồng có thể cùng vượt `hard_stop`. Chỉ `OpenAICompatClient` dùng `reserve_slot`.
- **#34.2/#38:** hai khóa cấu hình **không được code nào đọc**: `budget.openrouter.max_concurrent` và `providers.openrouter.max_attempts_per_model`. Code dùng `retry_transport` (mặc định 3, không có trong YAML) ở cả `or_client.py` và `openai_compat.py`. Mỗi lần thử lại tốn 1 request vì `count_failed_attempts: true`.
- Toàn bộ vision/summarize chạy tuần tự; `crops_per_request` (mặc định 4) đã có ở `vision.py`.
- `kb plan` đã tồn tại (`estimate_profile` trong `commands/probe.py`): ước lượng theo profile, **chưa biết hạn mức còn lại hôm nay**.
- Router (`core/router.py`) đã tách lỗi quota/fatal (#33); hợp đồng giữa client và router chưa có test dùng chung.

## Quyết định
1. **Một đường đặt suất duy nhất:** mọi client gọi `ledger.reserve_slot()` trước khi gửi và `finish_slot()` sau (kể cả khi lỗi, theo `count_failed_attempts`). `can_spend()/record()` chỉ còn dùng để *báo cáo*. (Sửa #34.1)
2. **D1 — xóa `max_concurrent`.** Free tier bị chặn bởi rpm=10, thêm song song không nhanh hơn mà chỉ tăng rủi ro vượt hạn mức. Giữ tuần tự; xem lại nếu thêm provider trả phí. Ghi quyết định vào YAML bằng comment.
3. **D2 — một khóa `max_attempts_per_model`** (mặc định 2: một lần thử + một lần thử lại cho lỗi tạm) thay cho `retry_transport`; cả hai client đọc cùng khóa. 429 theo phút vẫn dừng theo `max_retry_after_sec` như hiện tại.
4. **Test ngăn khóa chết:** một test quét `configs/*.yaml` và khẳng định mọi khóa cấp 2–3 được code tham chiếu (danh sách miễn trừ có chú thích). Không để #34.2 tái diễn.
5. **`kb plan` theo hạn mức:** thêm `--quota`: đọc `ledger.remaining()`, in theo stage: số request cần, số còn lại hôm nay, số ngày dự kiến, trang/sách nào dừng nếu gặp `soft_stop`. Đo độ chính xác bằng cách so ước lượng với số request thật sau khi chạy golden (mục tiêu sai số ≤ 10%).
6. **Chạy tiếp được:** `kb run --budget N` dừng ở `soft_stop`, ghi điểm dừng (stage + trang) vào `jobs`; lần sau tiếp tục từ đó nhờ cache theo `(sha nguồn, stage, fingerprint, trang)` của W2.
7. **Hợp đồng provider** (`providers/base.py`, Protocol): `chat()`, `vision()`, lỗi chuẩn (`QuotaExhausted`, `FatalProviderError`, `RateLimited`, `ModelRejected`), mọi lời gọi đi qua ledger. Bộ test hợp đồng parametrize trên mọi client với máy chủ giả (đã có fixture `tests/fixtures/openrouter_429_daily.json`). **Chỉ thêm provider thứ hai sau khi bộ test này xanh.**
8. **Cục bộ trước, API sau:** `ocr.py` (`--ocr auto`, Tesseract) đã có. Quy tắc: trang scan có độ tin cậy OCR ≥ ngưỡng thì **không** gọi vision; ngưỡng đo trên case scan của W1-5, không đoán.
9. **Gom nhiều crop/request:** `crops_per_request` thích ứng theo tổng kích thước ảnh; chốt giá trị bằng bench, kiểm tra điểm công thức golden không tụt.

## Tiến độ bổ sung
- ORFreeClient/OpenAICompatClient giữ một reservation cho mỗi HTTP attempt, kể cả retry; hard_stop và reserve được áp dụng cùng lúc. Test cạnh tranh hai client và retry đã có.
- `max_attempts_per_model` dùng ở cả hai client, mặc định 2; config cũ vẫn được đọc.
- Vẫn cần test hợp đồng chung, runtime quota được chia sẻ giữa tiến trình, đo trên provider thật, và resume/ước lượng quota.

## Chuỗi PR
| PR | Nội dung | Nghiệm thu |
|---|---|---|
| W4-1 | `ORFreeClient` dùng `reserve_slot/finish_slot` | Test 2 tiến trình/8 luồng cùng gọi giả: tổng không vượt `hard_stop` |
| W4-2 | Dọn cấu hình (D1, D2) + test quét khóa YAML | Test xanh; YAML không còn khóa chết |
| W4-3 | `providers/base.py` + bộ test hợp đồng; cả hai client qua bộ test | Cùng một bộ test chạy trên 2 client |
| W4-4 | `kb plan --quota`, `kb run --budget` + resume | Dừng ở `soft_stop`, chạy lại không gọi request cho trang đã xong |
| W4-5 | Quy tắc OCR-trước-vision theo ngưỡng đã đo | Case scan W1-5: số request giảm, điểm không tụt |
| W4-6 | `crops_per_request` thích ứng + bench | Số request/trang giảm, điểm công thức giữ nguyên |

## Tiêu chí "xong"
Sách 500 trang chạy qua nhiều ngày, tự dừng khi hết suất và tự tiếp tục; không thể vượt `hard_stop` kể cả khi chạy CLI và web UI cùng lúc; đổi provider chỉ sửa YAML.

## Rủi ro
- Chính sách model free đổi: danh sách model nằm ở YAML + `catalog`; bench định kỳ (`kb bench`).
- Gửi ảnh trang sách ra ngoài: giữ cờ `provider_preferences.data_collection: deny` như tùy chọn đã ghi sẵn trong YAML; ghi rõ đánh đổi trong README.
