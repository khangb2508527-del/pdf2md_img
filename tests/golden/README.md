# Câu hỏi vàng (C1)

Mỗi sách có `tests/golden/<book_id>/questions.json` gồm **30 câu do người viết** (lấy từ Quick Quiz, ví dụ, bài tập hoặc tự soạn theo mục). Khóa đích theo `(page, section)` hoặc `section`, **không** theo `chunk_id` để chunk đổi id sau khi sửa văn bản vẫn dùng lại được.

```json
{
  "book_id": "serway-9",
  "questions": [
    {"q": "Định luật bảo toàn động lượng phát biểu thế nào?", "page": 250, "section": "9.2"}
  ]
}
```

- `q`: câu hỏi tiếng Việt/Anh, không chứa nguyên văn hiếm từ của chunk.
- `page`: số trang PDF (một số hoặc mảng).
- `section`: tiêu đề/mã mục; so khớp chứa nhau, không phân biệt hoa thường.
- `chunk_id` chỉ dùng khi cố ý khóa vào một chunk cụ thể.

`kb eval` báo **hai số riêng**: `self_supervised` (tự sinh từ hiếm từ, chỉ để hồi quy) và `golden` (bộ vàng). Chỉ số `golden` mới dùng để kết luận chất lượng truy xuất. Câu không tìm được chunk đích được đếm ở `unresolved_gold_questions`.

Hiện có bộ mẫu cho `demo-bai-giang` (tài liệu demo, không phải sách riêng tư). Sách thật cần người đọc tự thêm câu hỏi; agent không bịa câu hỏi khi không có nguồn.


# Bộ golden chất lượng trích xuất (`kb check-golden`)

Khác với câu hỏi vàng ở trên (đo truy xuất), bộ này đo **chất lượng đầu ra của pipeline** bằng cách chạy `kb batch` thật
trên PDF rồi so artifact với kỳ vọng. Case nằm ở `tests/golden/cases/*.json`.

```
python -m kb check-golden                          # chạy case tổng hợp (không cần PDF bản quyền)
python -m kb check-golden --pdf-dir D:\\sach         # thêm case local (PDF thật, ví dụ serway-9)
python -m kb check-golden --only plain-text --json
python -m kb check-golden --keep out\\golden          # giữ dữ liệu trung gian để soi lỗi
```

Nguồn PDF của một case: `{"generator": "<tên trong src/kb/golden/synth.py>"}` hoặc `{"local": {"name": "...pdf", "sha256": "..."}}`.
Case local không tìm thấy PDF thì **skipped** (không bao giờ tính là đạt; `--require-local` biến nó thành lỗi).

Loại check: `page_class`, `text_contains`, `text_absent`, `order`, `block_kind_not`, `figure_count`, `figure_caption`,
`release_not_clean`, `release_total_min`, `batch_ok`. Điểm báo theo nhóm: class, text, order, figures, honesty, stability.

**Lỗi đã biết.** Check gắn `known_issue` được kỳ vọng FAIL (ghi lý do). Khi nó bắt đầu pass, kết quả là `fixed` và lệnh
trả mã 1 để buộc gỡ dấu: không để kỳ vọng lỗi thời nằm lại. Thêm ca mới mỗi khi gặp lỗi thật: tạo generator hoặc PDF local,
viết check, và nếu lỗi chưa sửa thì gắn `known_issue` kèm số issue.

Quy tắc cho PR: `kb check-golden` không được có check `fail`; CI chạy lệnh này và đính kèm `golden-report.json`.
