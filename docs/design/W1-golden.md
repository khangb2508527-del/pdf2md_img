# W1 — Bộ golden chất lượng

## Hiện trạng
- Đã có `kb check-golden` (PR #43): chạy `kb batch` thật trong thư mục tạm (`KB_DATA`/`KB_LIBRARY` cô lập), đọc `profile.v1.json`, `blocks.jsonl`, `figures.v1.jsonl`, `release.v2.json`, chấm 10 loại check, điểm theo nhóm `class/text/order/figures/honesty/stability`.
- 7 case tổng hợp chạy ở CI (sinh PDF bằng `src/kb/golden/synth.py`) + case local `serway-9` (12 trang, skipped nếu thiếu PDF).
- Lỗi đã biết được theo dõi bằng `known_issue` (hiện có 1: câu văn ngắn bị bọc `$$` vì phân loại `math`).
- `archive/true_main` có 8 manifest golden (`tests/golden/{article,exercise_vn,handwritten_note,scan_book,slide,textbook_vi}/*.json`), cùng định dạng với `serway-9/golden.json`. **Cảnh báo trung thực:** các manifest này có `review_status: "auto_from_profile_unreviewed"`, tức được sinh tự động từ profile, chưa người nào xác nhận. Chúng chỉ chặn được *hồi quy phân loại trang*, không chứng minh trích xuất đúng.

## Quyết định
1. **Hai tầng golden, gọi tên rõ:**
   - *Tầng cấu trúc* (tự động, tin được ở mức "không tụt"): class trang, số hình, release không "sạch giả", thứ tự đọc. Nguồn: PDF tổng hợp (CI) + manifest auto-derived (local).
   - *Tầng đáp án người duyệt* (chuẩn thật): vài trang mỗi loại tài liệu do **bạn** gõ/duyệt đáp án (D4): đoạn chữ phải có, công thức LaTeX đúng, chú thích hình. Mỗi case ghi `reviewed_by` + `reviewed_at`. Tôi không tự bịa đáp án cho trang thật.
2. **Không commit PDF bản quyền.** Case local dùng `{"name","sha256"}`; `--pdf-dir` hoặc `KB_GOLDEN_PDFS` chỉ nơi chứa sách. Thêm `scripts/golden_hash.py` in sha256 để điền vào case.
3. **Ngưỡng PR:** mọi check `fail` = chặn merge; `known` không chặn; `fixed` chặn (buộc gỡ `known_issue`). Giữ nguyên.
4. **Điểm nền (baseline) bằng số, không bằng cảm giác:** thêm `--baseline file.json` để so `categories` và liệt kê check tụt; CI so với `tests/golden/baseline.json` cho các case tổng hợp.

## Việc cần làm
| PR | Nội dung | Nghiệm thu |
|---|---|---|
| W1-1 | Thêm case tổng hợp còn thiếu: bảng, danh sách đánh số, trang có header/footer lặp, tiêu đề chương + mục (`1.1`), hai chương cùng số trong hai Part (hồi quy #11), thư mục chứa nhiều PDF | Mỗi case có ít nhất một check mà mutation test làm fail |
| W1-2 | Chuyển 8 manifest của `true_main` thành case local (`serway-9` làm mẫu), đánh dấu `reviewed: false` | `check-golden --pdf-dir` chạy được, thiếu PDF thì skipped |
| W1-3 | Cơ chế đáp án người duyệt: schema `golden_answer.v1` (`text_contains`, `latex`, `figure_caption`, `reviewed_by`) + công cụ `scripts/golden_template.py` in trang ra để bạn điền | 1 case mẫu hoàn chỉnh (3–5 trang) |
| W1-4 | `--baseline`, báo cáo markdown cho PR comment (CI upload artifact đã có) | PR cố ý làm tụt điểm bị chặn |
| W1-5 | Case "scan thật": ảnh trang scan + đáp án người duyệt để đo OCR/vision cục bộ (phục vụ W4) | Có điểm nền OCR |

## Tiêu chí "xong"
Một lệnh in bảng điểm lặp lại được; ít nhất mỗi loại trong {thuần chữ, hai cột, công thức, hình+caption, bảng, scan, tiếng Việt font cũ, slide, bài tập} có một case; có ít nhất một case với đáp án do người duyệt.

## Rủi ro
- Golden thiên lệch (chỉ sách vật lý của bạn): thêm 1–2 tài liệu khác ngành; case tổng hợp sinh bằng code để người khác cũng chạy được.
- Phông Unicode thiếu trên máy khác: `GeneratorUnavailable` → `skipped`, không `pass`.
