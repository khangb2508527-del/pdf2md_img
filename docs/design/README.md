# Thiết kế chi tiết W0–W5

Mỗi file là một bản thiết kế có thể làm theo: hiện trạng đo được trong code, quyết định, chuỗi PR nhỏ, cách nghiệm thu bằng `kb check-golden`/test.
`docs/ROADMAP.md` là bức tranh tổng; thư mục này là bản triển khai.

| File | Hạng mục | Phụ thuộc |
|---|---|---|
| [W0-repo-hygiene.md](W0-repo-hygiene.md) | Vệ sinh repo, test không phụ thuộc dữ liệu máy, lint, gom issue | không |
| [W1-golden.md](W1-golden.md) | Bộ golden: mở rộng case, đáp án người duyệt, tiêu chuẩn PR | W0 |
| [W2-provenance.md](W2-provenance.md) | Một lớp provenance/fingerprint duy nhất, dọn `cli.py` | W1 |
| [W3-port-true-main.md](W3-port-true-main.md) | Port có kiểm soát từ `archive/true_main`; #5, #6, #32 | W1, W2 |
| [W4-budget-providers.md](W4-budget-providers.md) | Ngân sách request nguyên tử, hợp đồng provider, `kb plan` theo hạn mức; #34, #38 | W2 |
| [W5-dataset-export.md](W5-dataset-export.md) | Đầu ra cho AI: schema, trust, export, tổng hợp nhiều sách có trích dẫn | W3, W4 |

## Thứ tự và song song

```
W0 → W1 → W2 ─┬→ W3 ─┐
              └→ W4 ─┴→ W5
```
W3 và W4 làm song song được vì chạm vào module khác nhau (W3: `pdf2md/*`, `tools/*`; W4: `providers/*`, `core/ledger.py`, `configs/providers.yaml`).
Chỗ chung duy nhất là provenance (W2), nên W2 đi trước.

## Quy ước chung cho mọi PR trong kế hoạch này
1. Một PR một mục đích, tối đa ~500 dòng thay đổi (không tính test/golden).
2. Test viết trước hoặc cùng PR; PR sửa lỗi phải có test fail trước khi sửa.
3. `python -m pytest` và `python -m kb check-golden` đều thoát mã 0, chạy trong **clone sạch** (không dựa vào `data/` trên máy).
4. PR không làm giảm điểm golden; tính năng mới phải thêm case golden.
5. Merge bằng merge commit; xóa nhánh sau khi merge.

## Quyết định đang chờ bạn
Các quyết định này đổi thiết kế; mặc định tôi chọn phương án in đậm trong từng file nếu bạn không phản đối.

| # | Quyết định | Phương án mặc định | File |
|---|---|---|---|
| D1 | `budget.openrouter.max_concurrent` | **Xóa khóa**, giữ chạy tuần tự (rpm=10 là nút cổ chai) | W4 |
| D2 | Ngữ nghĩa retry | **Một khóa `max_attempts_per_model`** dùng cho cả hai client, mặc định 2 | W4 |
| D3 | `overwrite` trong web UI (#32) | **Chuyển `data/work/<book>` vào `_trash/<book>-<ts>`** rồi chạy lại | W3 |
| D4 | Đáp án vàng cho trang thật | **Bạn duyệt tay** 3–5 trang mỗi loại tài liệu; tôi không tự bịa | W1 |
| D5 | Web UI từ `true_main` | **Port từng phần** (viewer trước, queue/library sau), giữ kiểm tra request của #31 | W3 |
| D6 | Mức tin cậy chunk | **Ba mức** `verified` / `auto_clean` / `needs_review` suy ra từ release v2 | W5 |
