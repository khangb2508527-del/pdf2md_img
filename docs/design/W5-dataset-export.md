# W5 — Đầu ra cho AI: dataset, trust, export, tổng hợp nhiều sách

Mục tiêu cuối: đưa nhiều PDF vào, nhận dữ liệu đủ tin cậy để AI (ví dụ Claude Code) tổng hợp thành sách/tài liệu ôn tập mới, mỗi câu truy được về sách, chương, trang.

## Hiện trạng
- Schema trên `main`: `book.v1`, `chunk.v2`, `equation.v1`, `page.v1`, `profile.v1`, `run_summary.v1`. **Chưa có** `figure.v1`, `qa.v1`, `vision_page.v1`, `review.v1` (có sẵn trên `true_main`, sẽ vào qua W3).
- Chunk (`chunks.v2.jsonl`) đã có: `chunk_id`, `book_id`, `subject`, `chapter`, `section`, `type`, `pages`, `text`, `equations`, `figures`, `prev_id/next_id/parent_id`, `source_sha256`, `content_hash`, `confidence`, `qa_flags`, `needs_review`, **`citation`** (ví dụ "tên sách, tr. 1–2"), `generated_at`.
- Tìm kiếm: chỉ mục SQLite FTS5/BM25, 0 request (`md2chunk/index.py`); `kb eval` đo recall bằng câu hỏi vàng (30 câu/sách do người viết, xem `tests/golden/README.md`).
- Tổng hợp: `kb compose` (`src/kb/synth.py`, M6) có chế độ offline (trích xuất có cấu trúc + trích dẫn `chunk_id`) và chế độ cloud (model free, lưu audit trail).
- Release v2 gắn trạng thái cho sách/chương (`verified`/`auto_clean`/`flagged`/…).

Nghĩa là **nền đã có**; W5 chủ yếu là làm cho nó *kiểm chứng được*, *đóng gói được* và *không để AI tin mù*.

## Quyết định
1. **Schema đầy đủ và bắt buộc:** thêm `figure.v1`, `qa.v1`, `vision_page.v1`, `review.v1` (từ W3). Test duyệt mọi file do pipeline sinh ra trong case golden và validate bằng `jsonschema` (thư viện đã là dependency). Quy tắc phiên bản: chỉ **thêm** trường tùy chọn trong cùng major; đổi/xóa trường = major mới (`chunk.v3`) kèm ghi chú migration.
2. **D6 — ba mức tin cậy `trust` trên mỗi chunk:** `verified` (chương đã qua duyệt người/golden + release `verified`), `auto_clean` (qua mọi cổng tự động, chưa người duyệt), `needs_review` (có cờ). Suy ra từ release v2 + `qa_flags`, **không** do AI tự nhận.
3. **`kb export`:** gói `dataset/`:
   - `manifest.v1.json`: danh sách sách (id, tiêu đề, `source_sha256`, trạng thái release, số chunk theo `trust`, `dataset_version`, thời điểm tạo, phiên bản công cụ).
   - `books/<id>/chunks.jsonl`, `figures/`, `index.sqlite`.
   - `AGENTS.md`: hướng dẫn agent dùng index/search, ý nghĩa `trust`, quy tắc trích dẫn.
   - Tùy chọn `--min-trust`, `--books`, `--subject`.
4. **Trích dẫn kiểm chứng được:** `kb verify-citations <file.md>`: mọi trích dẫn `[chunk_id]` phải tồn tại trong index; trang trích phải thuộc `pages` của chunk; chunk `needs_review` phải được đánh dấu trong văn bản. Đây là điều kiện của tổng hợp, không phải tùy chọn.
5. **Tổng hợp nhiều sách:** mở rộng `compose`: gom theo chủ đề bằng tìm kiếm, **hạn mức theo nguồn** (không để một sách chiếm hết), bỏ chunk `needs_review` mặc định, lưu bản ghi nguồn → câu. Chế độ cloud đi qua ngân sách W4.
6. **Đánh giá truy xuất:** giữ nguyên nguyên tắc cũ: câu hỏi vàng do người viết; agent không bịa câu hỏi. Thêm bảng recall theo `trust` để thấy mất bao nhiêu khi chỉ dùng chunk tin cậy.

## Chuỗi PR
| PR | Nội dung | Nghiệm thu |
|---|---|---|
| W5-1 | Validate toàn bộ artifact bằng schema trong test golden (cần W3 cho 4 schema mới) | Test fail khi cố ý bỏ trường bắt buộc |
| W5-2 | Trường `trust` trong chunk (`chunk.v2` thêm trường tùy chọn) + test suy luận từ release/QA | Chunk của sách `flagged` không bao giờ `verified` |
| W5-3 | `kb export` + `manifest.v1.json` + `AGENTS.md` | Export của 2 sách mẫu mở lại được bằng `kb search` |
| W5-4 | `kb verify-citations` | Trích dẫn ảo/sai trang bị bắt |
| W5-5 | `compose` đa nguồn: hạn mức theo nguồn, loại `needs_review`, audit | Từ 3 sách tạo một chương; `verify-citations` = 100% |
| W5-6 | Bảng recall theo `trust` trong `kb eval` | Báo cáo có cột `trust` |

## Tiêu chí "xong"
Từ ≥ 3 sách khác nhau tạo một chương mới trong đó mọi trích dẫn kiểm chứng được và không có chunk `needs_review` ẩn; gói `dataset/` mở và tìm kiếm được trên máy khác không cần PDF gốc.

## Rủi ro
- Bản quyền sách khi chia sẻ gói: gói chỉ để dùng cá nhân; `manifest` ghi rõ `source_sha256`, không kèm PDF.
- AI tự "sửa" nội dung khi tổng hợp: `verify-citations` + chế độ offline (trích nguyên văn có nguồn) làm đường chuẩn; chế độ cloud chỉ dùng khi bản offline không đủ.
