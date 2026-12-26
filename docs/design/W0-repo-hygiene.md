# W0 — Vệ sinh repo

## Hiện trạng (đo trên `main` @ sau PR #43)
- Một nhánh `main`, branch protection đã bật, 4 tag `archive/*`. CI: pytest trên Python 3.10/3.11/3.12 + smoke batch + `kb check-golden`.
- Repo dùng object format **SHA-256** của Git (CI đặt `GIT_DEFAULT_HASH: sha256`); hash commit dài 64 ký tự. Cần ghi vào CONTRIBUTING để người clone dùng Git đủ mới.
- `.gitattributes` đã chuẩn hóa LF; `*.egg-info` đã vào `.gitignore`.
- `ruff check src`: 39 F401 (import thừa), 38 F811 (định nghĩa trùng), 13 BLE001, 9 B023… (issue #3). Chưa có bước lint trong CI.
- **Test phụ thuộc dữ liệu máy:** `tests/test_dashboard.py` đòi đúng 4 sách riêng (`serway-9`, `hoa-dai-cuong-1`, `dong-hoc-chat-diem`, `ktct-mac-lenin`) và `kpi.chunks == 2435` khi `data/work` có dữ liệu; chỉ `skip` khi thư mục trống. Chạy smoke test trước đó làm 2 test này hỏng một cách vô lý. `tests/golden/serway-9` cũng `skipif` thiếu profile local.
- 14 issue mở; 8 đã sửa nhưng chưa đóng (cần quyền Issues của token).

## Quyết định
1. **Test không được phụ thuộc `data/`**: mọi test đọc dữ liệu thật phải tự dựng dữ liệu trong `tmp_path` (đặt `KB_DATA`) hoặc đánh dấu `@pytest.mark.local` và chỉ chạy với `--local`. Hai test dashboard chuyển sang dựng thư mục work giả có 2 sách nhỏ rồi so số liệu đúng với dữ liệu giả đó.
2. **Lint theo kiểu "không làm xấu thêm"**: CI chạy `ruff check` chỉ trên file bị đổi trong PR (`--diff` qua `git diff --name-only`), chọn rule `F401,F811,F821,E9`. Khi W2 dọn xong #3 thì chuyển thành chạy toàn repo.
3. **Nhãn issue**: `text-math`, `figures`, `qa-release`, `provenance`, `ui`, `api`, `tech-debt`, `golden`, kèm `P0/P1/P2`.
4. **Chính sách tag**: giữ vĩnh viễn `archive/true_main` (nguồn tham chiếu cho W3); xóa 3 tag còn lại khi W3 xác nhận không còn cần.
5. **CONTRIBUTING.md** ngắn: quy ước PR (xem README thư mục này), cách chạy pytest/golden trong clone sạch, lưu ý SHA-256.

## Tiến độ bổ sung
- Test dashboard đã dùng catalog/artefact tổng hợp trong thư mục tạm, không phụ thuộc 4 sách máy riêng; hướng dẫn clone sạch Windows và Linux có trong README/CONTRIBUTING.
- Lint gate và gom/đóng issue vẫn cần nghiệm thu riêng.

## Chuỗi PR
| PR | Nội dung | Nghiệm thu |
|---|---|---|
| W0-1 | Sửa `test_dashboard` dựng dữ liệu giả; thêm marker `local` | pytest xanh cả khi `data/work` trống lẫn khi đầy |
| W0-2 | Job `lint` (ruff trên file đổi) + CONTRIBUTING.md | PR thử cố ý thêm F811 bị chặn |
| W0-3 | Đóng 8 issue đã sửa kèm test; gán nhãn 14→6 issue còn lại | `gh issue list` chỉ còn issue có hạng mục W* |
| W0-4 | `.github/ISSUE_TEMPLATE` (bug có PDF/trang tái hiện, đề xuất) | — |

## Bảng gom issue còn mở
| Issue | Nội dung | Hạng mục | Quyết định |
|---|---|---|---|
| #3 | Import/định nghĩa trùng `cli.py` ↔ `commands/*` | W2 | Chuyển helper dùng chung sang `commands/_common.py`; `cli.py` chỉ giữ wrapper mỏng |
| #5 | Hình không caption, độ phân giải, regex classify, golden | W3 (mục 5) | Port captionless từ commit `11bfec9`; ghi `fig-p{trang}-{k}`, `caption: ""` |
| #6 | Kiểm LaTeX từ vision yếu | W3 (mục 6) | Render-rồi-so + đồng thuận 2 model; phụ thuộc ngân sách W4 |
| #32 | UI: overwrite, duyệt needs_review, dashboard tĩnh | W3 (mục 4) | D3, D5 |
| #34 | Ledger không nguyên tử, config không dùng | W4 | D1, D2 |
| #38 | Còn việc tối ưu API sau #37 | W4 | D1, D2, gom nhiều crop/request |
