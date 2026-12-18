# Mã thoát CLI (`python -m kb ...`)

Chuẩn hóa từ P2 (§12.5 mục 8). Mọi lệnh in kết quả JSON có `ok` + `warnings` khi gặp
cảnh báo QA/release (ví dụ chunk flagged, chương `flagged`/`errata`, font chưa map,
release invalid) nhưng **vẫn trả mã 0** — cảnh báo không phải lỗi fatal.

| Mã | Ý nghĩa | Nơi phát |
|---:|---|---|
| 0 | Xong (kể cả có cảnh báo; đọc `ok`/`warnings`/`status` trong JSON) | mọi lệnh |
| 2 | Hết ngân sách request OpenRouter (chạm `hard_stop`/`soft_stop`/429 ngày) | `QuotaExhausted` |
| 3 | Lỗi cấu hình/provider (config hỏng, model bị từ chối, provider lỗi fatal, `kb doctor` lõi lỗi) | `ConfigError`, `FatalProviderError`, `ModelRejected` |
| 4 | Lỗi dữ liệu/schema fatal (PDF hỏng, schema không hợp lệ, lỗi nội bộ khác) | `ProbeError`, `SchemaError`, `KBError` |
| 64 | Dùng sai cú pháp lệnh (ví dụ `kb fontmap` thiếu action) | `cmd_fontmap` |
| 130 | Người dùng ngắt (Ctrl-C) | `KeyboardInterrupt` |

Ghi chú:

- `argparse` vẫn dùng mã 2 cho lỗi cú pháp tham số; khác với `QuotaExhausted` cũng mã 2
  — nội dung stderr phân biệt (`Hết ngân sách:` so với `usage:`).
- WebUI (`tools/webui.py`) không suy luận cảnh báo từ mã thoát nữa: các tầng
  `structure/text/release/qa/verify` chạy với `--json`, `_run_stage` đọc
  `ok`/`warnings`/`status` để gắn `status="warned"`; `returncode != 0` luôn là thất bại.
- Mã 3 và 4 là lỗi fatal; không dùng chúng cho cảnh báo chất lượng.
