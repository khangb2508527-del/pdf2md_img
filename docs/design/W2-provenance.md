# W2 — Một lớp provenance/fingerprint duy nhất

## Hiện trạng (đo trong code)
Hai module cùng giải một bài toán:

| | `core/artifacts.py` | `core/provenance.py` |
|---|---|---|
| Fingerprint | `artifact_fingerprint(stage, *, config=None, version="1")` | `artifact_fingerprint(stage, config, *, version)` |
| Payload | `{"stage","version","config"}` → JSON chuẩn hóa → SHA-256 | cùng payload, qua `canonical_json` → SHA-256 |
| Khác | `allow_nan=False` | — |
| Ngoài ra | `merge_page_scoped_rows(...)` (giữ trang không chọn khi chạy lại một phần) | `active_source_sha256`, `verify_source_for_book`, `vision_equation_input_fingerprint` |
| Nơi gọi | `pdf2md/figures.py`, `commands/formulas.py`, `commands/probe.py` | `pdf2md/ocr.py`, `merge.py`, `figures.py`, `vision.py`, `equations.py` |

- **Hai hàm `artifact_fingerprint` sinh cùng hash** với cùng đầu vào (cùng khóa, cùng dấu phân cách, cùng `ensure_ascii=False`). Vì vậy **gộp không cần di chuyển dữ liệu fingerprint**; điều này phải được khóa bằng test trước khi xóa hàm nào.
- `figures.py` import cả hai module.
- Dấu vết lưu ở hàng dữ liệu (`source_sha256`, `stage_fingerprint`) và ở các `*.summary.json` (`s3`, `s4`, `s5`, `s6`, `ocr`, `vision_blocks`, `chunks`, `qa`, `verify`), nhưng mỗi stage tự đọc/ghi theo cách riêng (`ocr.py:167,373`, `merge.py:97,125,300`, `vision.py:249,494`…): thiếu một chỗ chung để hỏi "dữ liệu này còn hợp lệ không".
- `cli.py` ↔ `commands/*` còn định nghĩa trùng (#3): ruff báo 38 F811, 39 F401.

## Thiết kế
**Một module `core/provenance.py`** là nguồn duy nhất:

```python
@dataclass(frozen=True)
class StageStamp:
    source_sha256: str
    stage_fingerprint: str
    version: str                      # tên phiên bản thuật toán, ví dụ "figure-extractor-v2"
    def stamp(self, row: dict) -> dict            # trả bản sao có 2 khóa dấu vết
    def matches(self, row_or_summary: dict) -> bool  # cả hai khóa phải khớp, thiếu = không khớp

def fingerprint(stage: str, config: dict, *, version: str) -> str   # hợp nhất 2 hàm cũ
def make_stamp(stage, config, *, version, book_id, source_path) -> StageStamp   # đã verify nguồn
def merge_page_scoped_rows(...)   # chuyển từ artifacts.py, nhận StageStamp thay vì 4 tham số rời
```
Quy tắc duy nhất: **một hàng hợp lệ khi và chỉ khi cả `source_sha256` lẫn `stage_fingerprint` khớp stamp hiện tại; thiếu một trong hai là cũ.** Hàng cũ chỉ bị chạy lại ở đúng trang đó, không mất cả sách (giữ hành vi của #14/#20).

`core/artifacts.py` còn lại một lớp mỏng re-export có `DeprecationWarning` một chu kỳ rồi xóa.

## Chuỗi PR
| PR | Nội dung | Nghiệm thu |
|---|---|---|
| W2-1 | Test khóa hash: giá trị `fingerprint` cho 5 cấu hình mẫu bằng hằng số, chạy với **cả hai** hàm cũ | Test xanh, chứng minh tương đương |
| W2-2 | Thêm `StageStamp`, `make_stamp`, chuyển `merge_page_scoped_rows` sang `provenance`; `artifacts.py` re-export | Không đổi hành vi; toàn bộ test cũ xanh |
| W2-3 | Chuyển từng stage sang `StageStamp` (text, figures, formulas, ocr, vision, merge): mỗi stage một commit, golden xanh sau mỗi commit | Grep `artifact_fingerprint(` chỉ còn 1 định nghĩa |
| W2-4 | `kb status --stale`: liệt kê theo stage những trang có dấu vết cũ/thiếu | Test: đổi DPI → báo đúng trang figures cũ |
| W2-5 | Dọn #3: helper chung (`_make_client`, `_parse_pages`, `_print_json`…) sang `commands/_common.py`; `cli.py` chỉ còn wrapper; bỏ import vòng | `ruff --select F401,F811 src` = 0 lỗi; bật lint toàn repo |

## Tiến độ bổ sung
- `core.provenance` trở thành nơi triển khai duy nhất của fingerprint và page-scoped merge; `core.artifacts` re-export để tương thích. Test khóa hash và kiểm trang được chọn đã có.
- Chưa chuyển từng stage sang StageStamp, chưa có `status --stale`, chưa dọn import vòng.

## Dữ liệu cũ
Không có migration: hash không đổi (xem trên). Hàng cũ thiếu `stage_fingerprint` đã bị coi là cũ từ #20, nên W2 không làm thay đổi ai.

## Tiêu chí "xong"
Một hàm fingerprint, một `StageStamp`, một chỗ kiểm nguồn; test partial-rerun, đổi nguồn, đổi DPI, đổi config text đều xanh; `check-golden` không tụt; ruff F401/F811 = 0.

## Rủi ro
- Quên một stage dùng dấu vết riêng → thêm test quét: mọi `*.summary.json` do stage ghi phải có `source_sha256` + `stage_fingerprint` (test duyệt danh sách stage).
- `vision_equation_input_fingerprint` là fingerprint theo từng input, không phải theo cấu hình: giữ riêng, đặt tên rõ `input_fingerprint`.
