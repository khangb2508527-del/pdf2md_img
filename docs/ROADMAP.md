# ROADMAP — pdf2md_img: nhanh, chính xác, ổn định

Bản kế hoạch tương lai. `plan.md` và `PLAN_pdf2md_md2chunk_v2.md` là tài liệu thiết kế gốc (M0–M6); file này là
**thứ tự làm tiếp từ trạng thái hiện tại của `main`** và thay thế mọi nhánh/PR rời rạc trước đây.

## 0. Mục tiêu cuối

Biến nhiều PDF (Anh/Việt, 1–1000 trang, từ chỉ có chữ đến nhiều hình/công thức) thành dữ liệu sạch để AI tổng hợp
thành dataset/sách mới: Markdown + ảnh + chunk có trích dẫn trang, kèm báo cáo chất lượng trung thực.
Ràng buộc: máy yếu, ~1000 request/ngày (OpenRouter free), đổi được nhà cung cấp API.

## 1. Trạng thái hiện tại (sau PR #42)

- `main` là nhánh duy nhất. Đã gộp: fail-closed QA/release, provenance theo SHA-256 nguồn, giữ artifact theo trang khi
  chạy lại, ghi file nguyên tử, client OpenRouter chắc hơn, web UI hardening, suy chương từ running header, sửa lỗi
  text/math (thứ tự dòng, ký tự điều khiển, sub/superscript).
- CI: pytest trên Python 3.10/3.11/3.12 + smoke test `kb batch data/batch_demo`.
- Chưa có trên `main` (nằm ở tag `archive/true_main`, `archive/opt-true-main-hardening`): release v2 theo chương,
  bảng/danh sách, chương tiếng Việt và section giữa trang, web UI viewer + hàng đợi + thư viện, V3 class thresholds,
  bench vision thật, phát hiện chữ viết tay.
- Nợ kỹ thuật: hai cơ chế fingerprint song song (`core.artifacts` và `core.provenance`); `cli.py` còn import/định nghĩa
  trùng với `commands/*` (issue #3); chưa có bộ golden chạy tự động trên tài liệu thật.

## 2. Nguyên tắc

1. **Đo trước, sửa sau.** Không đổi thuật toán nếu chưa có số đo trên bộ golden.
2. **Fail-closed.** Không chắc thì `needs_review`, không bao giờ xuất "sạch" khi chưa kiểm.
3. **Cục bộ trước, API sau.** Chỉ gọi model cho phần cục bộ không chắc (công thức khó, trang scan, hình phức tạp).
4. **Chạy lại theo trang, resume được.** Cache theo (sha nguồn, stage, fingerprint, trang).
5. **Một nhánh, PR nhỏ.** Mỗi PR một mục đích, CI xanh mới merge, tối đa 2 tầng PR chồng nhau.

## 3. Các hạng mục (theo thứ tự làm)

Bản thiết kế chi tiết, chuỗi PR và nghiệm thu của từng hạng mục: [`docs/design/`](design/README.md).

### W0 — Vệ sinh repo (làm ngay)
- Xóa nhánh đã gộp; giữ tag `archive/*`. Bật branch protection cho `main` (bắt buộc CI xanh).
- `.gitignore` chặn `*.egg-info`; `.gitattributes` đã chuẩn LF.
- Gom issue theo nhãn: `text-math`, `figures`, `qa-release`, `provenance`, `ui`, `api`, `tech-debt`.
- Đóng issue chỉ khi có test chứng minh đã sửa; mỗi issue đóng kèm tên test.
- **Xong khi:** `git branch -r` chỉ còn `main`; mọi issue có nhãn.

### W1 — Bộ golden và lệnh kiểm chất lượng (ưu tiên số 1)
- Chọn ~12 trang/tài liệu đại diện: Serway (công thức, hình), bài tập có lời giải, slide bài giảng, tiếng Việt font cũ
  (VNI/VnTime), trang scan, bảng, tài liệu thuần chữ.
- Lệnh `kb check-golden`: chạy pipeline trên bộ golden, so với kết quả mong đợi, in bảng điểm theo từng loại lỗi.
- PDF bản quyền không đưa vào repo: lưu hash + script tải/cấp phát ở máy cục bộ; CI dùng tài liệu mẫu nhỏ tự tạo.
- **Đã có (PR check-golden):** `kb check-golden`, 7 case tổng hợp chạy ở CI + case local `serway-9`. Còn phải làm: thêm case cho
  slide, bài tập có lời giải, tiếng Việt font cũ (VNI/VnTime), bảng, và gắn PDF thật qua `--pdf-dir`.
- **Xong khi:** một lệnh cho ra điểm số lặp lại được; mọi PR sau đó phải không làm giảm điểm.

### W2 — Một lớp provenance duy nhất
- Gộp `core.artifacts` + `core.provenance` thành một module: `source_sha256`, `stage_fingerprint`, `version`,
  gộp theo trang, kiểm nguồn. Mọi stage (text, figures, equations, OCR, vision) dùng chung một API.
- Di chuyển dữ liệu cũ: bản ghi thiếu fingerprint bị coi là lỗi thời, tự chạy lại đúng trang.
- Dọn `cli.py` ↔ `commands/*` (issue #3) trong cùng đợt.
- **Xong khi:** chỉ còn một hàm fingerprint; test partial-rerun, đổi nguồn, đổi DPI đều xanh.

### W3 — Port từ `true_main` theo mảng (mỗi mảng một PR, có test + golden)
| Thứ tự | Mảng | Nguồn | Ghi chú |
|---|---|---|---|
| 1 | Chương tiếng Việt, section giữa trang | `archive/true_main` | Liên quan trực tiếp tới W1 |
| 2 | Bảng, danh sách | `archive/true_main` | Cần golden có bảng |
| 3 | Release v2 theo chương + V7 | `archive/true_main` | Phải tương thích fail-closed hiện tại |
| 4 | Web UI viewer, hàng đợi, thư viện | `archive/true_main` | Giữ các kiểm tra request/path của #31 |
| 5 | V3 class thresholds, bench vision, chữ viết tay | `archive/true_main` | Chỉ nhận nếu golden không tụt |
- Quy tắc: cherry-pick/viết lại trên `main`, không merge cả nhánh. Mảng nào không cải thiện golden thì bỏ.
- Khi xong mảng 5: xóa các tag archive đã được thay thế.

### W4 — Nhanh và tiết kiệm request
- `kb plan` ước lượng số request theo sách/stage **trước** khi chạy; hiển thị còn lại trong ngày.
- Chạy cục bộ trước: phân loại trang, OCR Tesseract cho trang scan đơn giản, kiểm LaTeX cục bộ.
- Gộp nhiều crop công thức vào một request; không gọi lại khi cache hợp lệ (đã có kiểm tra output hỏng).
- Đa nhà cung cấp: hợp đồng provider ổn định (chat, vision, giới hạn tốc độ, lỗi quota/fatal) để đổi nhà cung cấp
  không đụng pipeline. Thêm provider thứ hai chỉ sau khi hợp đồng có test.
- **Xong khi:** sách 500 trang chạy xong qua nhiều ngày, tự dừng khi hết quota, chạy tiếp không làm lại.

### W5 — Đầu ra cho AI tổng hợp
- Định dạng ổn định, có version: `book.v1`, `page.v1`, `chunk.v2`, kèm trích dẫn (sách, chương, trang).
- `kb synth`: gom nhiều sách theo chủ đề, mỗi đoạn giữ nguồn, đánh dấu đoạn `needs_review` để AI không tin mù.
- Gói xuất cho agent (Claude Code): manifest + hướng dẫn dùng index/search/evaluate.
- **Xong khi:** từ 3 sách khác nhau tạo được một chương mới, mọi câu đều truy được về trang gốc.

## 4. Chỉ số nghiệm thu

| Chỉ số | Cách đo | Mục tiêu |
|---|---|---|
| Chính xác chữ | golden: tỉ lệ ký tự sai/trang | giảm dần, không tăng giữa các PR |
| Chính xác công thức | golden: LaTeX đúng / tổng, có kiểm chứng | báo cáo thật cả khi thấp |
| Trung thực | trang lỗi bị gắn `needs_review` / tổng trang lỗi | gần 100% (không "sạch giả") |
| Nhanh | request/trang, giây/trang trên máy yếu | theo dõi mỗi release |
| Ổn định | chạy lại 2 lần cho cùng kết quả; cắt giữa chừng rồi resume | 100% |
| CI | pytest + smoke trên 3.10–3.12 | luôn xanh trên `main` |

## 5. Rủi ro

- **Golden thiên lệch** → lấy đủ loại tài liệu, thêm ca mới mỗi khi gặp lỗi thật.
- **Quota/chính sách model free thay đổi** → hợp đồng provider + chạy cục bộ trước.
- **Port `true_main` làm hỏng fail-closed** → mỗi mảng phải qua golden và test fail-closed hiện có.
- **Bản quyền tài liệu test** → không commit PDF; chỉ commit hash và đầu ra mẫu nhỏ.

## 6. Quy trình làm việc

Nhánh `main` + PR nhỏ → CI xanh → `kb check-golden` không tụt → merge (merge commit) → xóa nhánh.
Việc lớn tách thành PR ≤ ~500 dòng. Mỗi PR ghi rõ hạng mục W0–W5 và test chứng minh.
