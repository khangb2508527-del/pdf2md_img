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
