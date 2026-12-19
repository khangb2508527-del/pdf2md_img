# W3 — Port có kiểm soát từ `archive/true_main`

## Hiện trạng
`true_main` rẽ khỏi `main` ở một merge-base chung; nó có 7 commit riêng. Phần *mã* thực sự khác `main` nhỏ hơn con số "125 file" khiến người ta sợ: phần lớn là dữ liệu và font vendor.

| Loại | Quy mô | Xử lý |
|---|---|---|
| Mã `src/kb/*` | ~8 file `pdf2md` (+674/-72), `commands/*` (+637/-555), `md2chunk` (+270), 1 file mới `md2chunk/ops.py` | **Port** (xem bản đồ) |
| Web UI `tools/webui.py`, `webui.html`, `tests/test_webui.py` | ~+2200 dòng | **Port từng phần** |
| Schema mới `figure.v1`, `qa.v1`, `vision_page.v1`, `review.v1` | 4 file | **Port** cùng tính năng dùng chúng |
| Golden `tests/golden/{article,exercise_vn,handwritten_note,scan_book,slide,textbook_vi}` | 8 manifest | **Port sang W1** (cảnh báo: chưa người duyệt) |
| Script bench (`bench_vision_real.py`, `bench_v3_thresholds.py`, `compute_v3_thresholds.py`) | ~570 dòng | Port script, **không** port dữ liệu |
| `data/bench/*` (ảnh review 30 công thức, JSON bench), `tools/vendor/katex/fonts` (20 file), `docs/plans/*`, `plan.md` viết lại, LFS cho PDF | rất lớn | **Không port**: dữ liệu để ngoài repo; KaTeX chỉ vendor khi port viewer và nếu thật sự cần offline; plan gộp vào `docs/` hiện tại |

File bị sửa ở **cả hai phía** (vùng xung đột): `configs/providers.yaml`, `commands/{formulas,probe,release_ops,retrieval}.py`, `md2chunk/{chunker,qa}.py`, `pdf2md/{classify,figures,merge,probe,release,structure,textmath}.py`, `tests/{test_dashboard,test_release_v2,test_webui}.py`, `tools/webui.*`.

## Phương pháp (bắt buộc)
**Không `git merge` nhánh.** Với mỗi mảng: (1) đọc diff của commit nguồn (`git show <sha> -- <file>`); (2) lấy test của `true_main` làm đặc tả, chạy chúng trên `main` để thấy fail; (3) viết lại phần mã lên `main` cho qua test; (4) thêm/duyệt case golden chứng minh cải thiện; (5) PR nhỏ. Mảng nào không cải thiện golden thì bỏ.

## Bản đồ commit → mảng

| # | Mảng | Commit nguồn | Mã chính | Test nguồn | Ghi chú đối chiếu với `main` |
|---|---|---|---|---|---|
| 1 | Golden thêm | `11bfec9` | 8 manifest | — | Chuyển thành case W1-2 |
| 2 | Chương tiếng Việt, mục giữa trang, bảng, danh sách | `d973b49` | `structure.py` (+107), `textmath.py` (+71), `merge.py`, `chunker.py` | `tests/test_output_quality.py` | `main` đã có ID chương phân cấp (#22) và gỡ ký tự điều khiển (#26/#29): phải giữ ID duy nhất khi thêm mục giữa trang |
| 3 | Release v2 theo chương + V7, `printed_page`, nhận dạng chữ viết tay, chuẩn mã thoát | `e46e3a6` | `release.py` (+245), `classify.py` (+83), `retrieval.py`, `release_ops.py`, `configs/chapters.yaml`, `schemas/review.v1.json` | `test_release_v2.py`, `test_exit_codes.py`, `test_pages_printed_handwritten.py` | **Xung đột ngữ nghĩa:** `main` có cổng fail-closed (#15/#21). Nguyên tắc: *cổng của `main` thắng*, trạng thái theo chương không được "sạch" hơn trạng thái cấu trúc sách. Đọc định nghĩa V7 trong `release.py` của `true_main` trước khi port và ghi vào PR |
| 4 | Web UI: viewer tiếng Việt, hàng đợi server, thư viện | `b14e2ca` + phần web của `d973b49` | `tools/webui.py` (+572), `webui.html` (+2007) | `tests/test_webui.py` (+289) | Giữ kiểm tra request/đường dẫn đã có ở #31. Port theo ba PR: viewer chỉ đọc → hàng đợi → thư viện. Quyết định #32 bên dưới |
| 5 | V3 ngưỡng theo class, hình không caption, `bg_full`, `chart_text`, DOI, kiểm QA mở rộng | `11bfec9` | `qa.py` (+87), `figures.py` (+28), `probe.py`, `classify.py`, `schemas/{figure,qa,vision_page}.v1.json`, script `compute_v3_thresholds.py` | `tests/golden/*` | Giải quyết **#5**. Ghi hình không caption `fig-p{trang}-{k}`, `caption: ""`, cờ `captionless` |
| 6 | Bench vision thật, allowlist model, log header rate | `91fb480` | `scripts/bench_vision_real.py`, `configs/providers.yaml` | — | Chỉ port script; allowlist đi theo W4 (hợp đồng provider) |

`md2chunk/ops.py` (file mới duy nhất của `src/` trên `true_main`) chưa thuộc commit nào đã phân tích: PR W3-0 đọc nó và xếp vào một mảng hoặc loại bỏ.

Thứ tự làm: 1 → 2 → 5 → 3 → 4 → 6. Lý do: 1 không cần mã, 2 và 5 chỉ đụng `pdf2md/*` và có golden đo được, 3 dễ vỡ nhất nên đặt sau khi golden đã dày, 4 là mảng lớn nhất và độc lập, 6 cuối.

## Quyết định thiết kế đi kèm

### #32 — UI
- **overwrite thật sự ghi đè (D3):** khi bật "Ghi đè", chuyển `data/work/<book>` sang `data/work/_trash/<book>-<timestamp>` rồi chạy lại; không xóa. Có lệnh `kb trash --purge --older-than 14d`.
- **Màn hình duyệt `needs_review`:** danh sách trang/chunk có cờ, hiện ảnh trang cạnh văn bản, nút "đúng/sai/sửa"; kết quả ghi vào `review.v1.json` (schema đã có trên `true_main`). Đây là nguồn đáp án người duyệt cho W1 (D4).
- **Dashboard tĩnh:** đọc từ `dashboard_data.json` do `kb report` sinh; không tự quét `data/`.

### #6 — Kiểm chứng LaTeX từ vision
Hai lớp, bật dần:
1. *Dựng lại rồi so:* render LaTeX (KaTeX/mathtext) → so cấu trúc khối với crop gốc; lệch → `needs_review`. Chạy cục bộ, 0 request.
2. *Đồng thuận 2 model:* chỉ nhận công thức khi hai model khác nhau cho kết quả chuẩn hóa giống nhau; tốn gấp đôi request nên **chỉ áp dụng cho công thức mà lớp 1 nghi ngờ** và phải đi qua ngân sách W4.
Đo bằng bộ 30 công thức (ảnh ở `data/bench/formula_review_30` trên `true_main`, để ngoài repo). **Lưu ý:** theo thông điệp commit `11bfec9`, lần review đó do AI vision làm và cho tỉ lệ FAIL 40%, nên chưa phải chuẩn thật: bạn duyệt tay bộ này (D4) trước khi dùng làm thước đo. Mục tiêu sau khi có chuẩn: công thức sai bị gắn `needs_review` ≥ 95%.

## Nghiệm thu từng mảng
Test của `true_main` tương ứng pass trên `main`; có ít nhất một case golden mới cho mảng; `pytest` + `check-golden` mã 0 trong clone sạch; PR mô tả khác biệt so với bản `true_main` và lý do.

## Kết thúc W3
Khi 6 mảng xong hoặc bị loại có lý do ghi lại: xóa tag `archive/opt-true-main-hardening`, `archive/fix-output-quality`, `archive/fix-ignore-nontext-legacy-font-spans`; giữ `archive/true_main`.
Cần xác minh khi làm: nội dung `fix/output-quality` và `fix/ignore-nontext-legacy-font-spans` có phần nào chưa được #18/#26/#29 bao phủ không (chưa so tay; đây là việc của PR W3-0).
