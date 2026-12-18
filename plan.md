# plan.md — MASTER: pdf2md + md2chunk KB, kế hoạch một lần xong dứt điểm

> **Vị trí:** `C:\Users\KhongKhang\.opencode\plan\plan.md` (bản trong thư mục plan được phép ghi khi đang ở Plan mode).
> **Ngày lập:** 2026-12-18. **Trạng thái:** kế hoạch **chuẩn duy nhất** đang có hiệu lực cho dự án `D:\Wd\PC\Desktop\pdf2md_kb_package`.
> **Quan hệ với kế hoạch cũ:** bản này **kế thừa toàn bộ, không bỏ mục nào**, của 3 tài liệu: `D:\Wd\PC\Desktop\pdf2md_kb_package\plan.md` (1.386 dòng, bản 2026-12-17a), `D:\Wd\PC\Desktop\pdf2md_kb_package\PLAN_pdf2md_md2chunk_v2.md` (1.696 dòng, thiết kế gốc) và `C:\Users\KhongKhang\.opencode\plan\pdf2md-kb-cloud-plan.md` (912 dòng, bản cloud 2026-12-11). Các file gốc **không được xóa**; khi triển khai, bản cũ của `plan.md` được lưu thành lịch sử (`docs/plans/plan-2026-12-17.md` hoặc tên tương đương) trước khi thay bằng bản master này. `PLAN_pdf2md_md2chunk_v2.md` tiếp tục là phụ lục thiết kế + mã nguồn tham chiếu.
> **Giới hạn Plan mode:** bản master này chưa sửa bất kỳ file nào trong dự án. Muốn thực thi P0–P8 phải chuyển sang agent Build/thực thi. Bản plan Setup-PC cũ từng nằm ở đường dẫn này đã được sao lưu nguyên vẹn thành `C:\Users\KhongKhang\.opencode\plan\plan-setup-pc.backup.md`.

| Hạng mục | Giá trị |
|---|---|
| Ngày soạn master | 2026-12-18 |
| Gốc dự án | `D:\Wd\PC\Desktop\pdf2md_kb_package` |
| Tham khảo lịch sử | `D:\Wd\PC\Desktop\pdf2md_img` (nguồn port ban đầu) |
| Kế hoạch gốc | `PLAN_pdf2md_md2chunk_v2.md` (giữ nguyên) |
| Kế hoạch tiền nhiệm | `plan.md` bản 2026-12-17a (giữ nguyên lịch sử) |
| API | OpenRouter, **chỉ model free**, ngân sách **1.000 request/ngày** |
| Cấu hình key | biến `OPENROUTER_API_KEY` hoặc `data/.openrouter_key` (đã bỏ đọc `API.txt`); **không commit, không in key** |
| Máy đích | Windows, không GPU rời đáng kể; Python 3.13; tesseract portable trong `tools/tesseract/` |
| Đích của master | **một chiến dịch liên tục P0–P8**, đóng toàn bộ khoảng trống còn lại và nghiệm thu dự án một lần |

---

## 0. Cam kết kế thừa — sổ bàn giao toàn bộ plan cũ

### 0.1 Bảng kế thừa

| Nguồn | Quy mô | Vai trò | Nội dung trong master | Bảo toàn |
|---|---:|---|---|---|
| `D:\Wd\PC\Desktop\pdf2md_kb_package\plan.md` | 1.386 dòng | Kế hoạch thi hành chuẩn 2026-12-11 → 2026-12-17a | §0–§17 → master §1–§10, §13–§17; **§18 nhật ký → master §16**; bảng trạng thái thi hành → §11; toàn bộ số hiệu, quyết định, bẫy, phụ lục port | File gốc giữ nguyên; trước khi thay thế, copy thành bản lịch sử trong repo |
| `D:\Wd\PC\Desktop\pdf2md_kb_package\PLAN_pdf2md_md2chunk_v2.md` | 1.696 dòng | Thiết kế gốc v2 + phụ lục mã nguồn khám nghiệm | §0 → §3; §1 → §4; §2 → §6; §3 → §7; §4 → §8; §5 → §9; §6 → §10; §7 → §12; §8 → §15; §9 → §5; §10 (A–F) → §10; Phụ lục A–E → §17.1–§17.5; **Phụ lục F (dòng 888–1358, gồm mã `kb_triage.py` 949–1358) → §17.6 + file gốc**; **Phụ lục G (dòng 1359–1696, mã `kb_vnmath.py`) → §17.7 + file gốc** | File gốc giữ nguyên, là phụ lục mã nguồn chính thức |
| `C:\Users\KhongKhang\.opencode\plan\pdf2md-kb-cloud-plan.md` | 912 dòng | Bản cloud-first 2026-12-11 (tiền nhiệm của plan.md) | Toàn bộ §0–§17 của nó nằm trong `plan.md` dự án; 4 khác biệt đã kiểm đếm: (a) ghi chú trạng thái đầu file, (b) dòng cấu hình key (bản mới bỏ `API.txt`), (c) bảng trạng thái thi hành thêm 2026-12-13, (d) vài dòng bảng port được cập nhật/bỏ; phần còn lại trùng khớp | File gốc giữ nguyên |
| `C:\Users\KhongKhang\.opencode\plan\plan.md` (cũ) | 312 dòng | Plan Setup-PC “Hòa tan ADMIN” — **không thuộc dự án này** | Không trộn vào master; đã sao lưu `plan-setup-pc.backup.md` | Bản backup giữ nguyên |
| `plan2.md`, `plan3.md`, `bettergi-en-plan.md` | 431 / 320 / 379 dòng | Việc khác (giải nén, dọn rác, BetterGI i18n) | Ngoài phạm vi; không xóa, không sửa | Giữ nguyên |
| Nguồn sự thật vận hành | — | `data/bench/agent_report.md`, `dashboard_data.json`, `source_review_data.json`, `doctor_after.json`, `release.v2.json`, `qa.summary.json`, `audit.summary.json`, `chunk_id_migration.json`, `library/catalog.json`, git log, test run | Dùng cho bảng hiện trạng §1, §11, nhật ký §16 | Không sửa; làm mới ở P8 |

### 0.2 Quy tắc phân xử

1. **Hiện trạng và yêu cầu thi hành** trong master này thắng các số cũ trong 2 plan tiền nhiệm. Số cũ chỉ là mốc lịch sử.
2. **Mã nguồn phụ lục F/G** trong `PLAN_pdf2md_md2chunk_v2.md` vẫn là bản gốc đầy đủ; master chỉ tóm tắt + lập chỉ mục dòng để không mất mát. Không sửa file gốc.
3. Toàn bộ yêu cầu “không làm”, ngân sách, bảo mật, tiêu chí nghiệm thu, định nghĩa 100% (A+B+C), V1–V8, đặc tả A–F, công thức/ngưỡng và errata nguồn đã biết đều được giữ trong master; không có mục nào bị giảm chuẩn để “cho xong”.
4. Khi thực thi, mọi thay đổi phải giữ tương thích schema hoặc tăng version + migration; không ghi đè artifact đo cũ trước khi snapshot.

---

## 1. Tóm tắt điều hành & hiện trạng đo ngày 2026-12-18

### 1.1 Mục tiêu không đổi

Biến mỗi tài liệu (Anh/Việt, 1–1.000+ trang, chữ thuần đến nhiều hình/công thức) thành **một kho Markdown sạch, có cấu trúc, truy vết được về trang gốc**, rồi chunk/index để Claude Code tổng hợp sách mới hoặc tài liệu ôn thi đa môn. Đích đến là **“đạt chuẩn như sách” theo định nghĩa A+B+C ở §5**, không phải tuyên bố đúng 100% từng ký tự.

### 1.2 Động cơ đã chốt (giữ nguyên từ plan cloud-first)

1. **Bỏ khỏi đường chính** MinerU GPU, Ollama VLM, OCRmyPDF/Tesseract chạy hàng loạt, embedding local mặc định.
2. **Đưa phần nặng/không chắc lên VLM free**: OCR trang scan, công thức xếp chồng, bảng khó, mô tả hình lazy, hiệu chỉnh bảng font, tóm tắt chương.
3. **Giữ local phần nhẹ và chính xác hơn cloud**: probe, phân loại trang, đọc text layer, giải mã chữ Việt cũ, sửa ký hiệu theo font, khôi phục chỉ số trên/dưới, phân số theo hình học, cắt hình theo caption, ghép Markdown, QA, chunk, FTS5.
4. **Không đảo nguyên tắc “deterministic trước, LLM sau”**: chỉ phần *nặng và mơ hồ* mới đẩy lên cloud; text layer + hình học của Serway tốt hơn VLM và tốn 0 request.
5. **API là tài nguyên hạng nhất**: mọi request qua free-gate, ledger, cache; hết quota dừng sạch, hôm sau chạy tiếp; không có đường vòng.

### 1.3 Ba chế độ chạy

| Chế độ | Dùng khi | Local làm | Cloud làm | Request ước tính |
|---|---|---|---|---:|
| `hybrid` (mặc định) | PDF có text layer, giáo trình, Serway | Probe, phân loại, text + toán hình học, font map, cắt hình, ghép MD, QA, chunk, BM25 | Công thức khó, bảng hỏng, mô tả hình lazy, tóm tắt chương | 220–350 cho Serway (trần có retry ~450) |
| `cloud-all` | PDF scan, sách chụp, slide ít chữ | Render trang, chuẩn hóa JSON, ghép MD, QA | Đọc toàn bộ trang bằng VLM | ~65–90 cho Serway; ~50–80 cho sách scan 293 trang |
| `local-only` | Không có mạng, tài liệu nhạy cảm, kiểm chứng | Toàn bộ phần deterministic; OCR tesseract tùy chọn | Không | 0 |

`hybrid` là mặc định vì text layer của giáo trình chính xác hơn VLM, đọc được 0 request, mọi ký tự truy vết được. `cloud-all` không bị cấm: với sách scan nó là đường chính; với sách có text layer nó là **phương án so sánh/fallback**, không phải mặc định.

### 1.4 Bàn giao

- `plan.md` master (bản này; khi vào Build mode copy vào gốc package, lưu bản cũ làm lịch sử).
- `PLAN_pdf2md_md2chunk_v2.md` giữ nguyên làm thiết kế gốc + phụ lục F/G.
- `configs/providers.yaml`, `configs/pipeline.yaml`, `configs/books.yaml`, `configs/fontmaps/<book>.yaml`.
- `src/kb/` — package Python, CLI `kb` (36 lệnh); giữ `scripts/kb_triage.py`, `scripts/kb_vnmath.py`, `data/` làm nền đo và công cụ khám nghiệm.
- `library/<môn>/<sách>/` — Markdown + figures + `book.json`/`book.v1.json` + `_qa/` + `_chunks/` + index SQLite.
- `tests/golden/` — golden set 12 trang Serway + golden cho từng lớp tài liệu mới.
- Báo cáo `_qa/report.md`, `_qa/requests.md`, `release.v2.json`, `review.v1.json`, dashboard/source_review cập nhật, snapshot bàn giao.

### 1.5 Định nghĩa “xong”

Không phải “chạy hết trang”. Xong khi:

- **0 lỗi im lặng**: mọi bất thường thành `flagged`/`errata`, không có ký tự lạ bị bỏ qua.
- Mỗi mục ở đúng một trạng thái: `verified`, `flagged`, `errata`, `failed`; **không còn `flagged`** trong phạm vi phát hành.
- Có **audit trail**: trang → khối → hình/công thức → chunk → câu trả lời (mỗi đoạn văn bản tổng hợp có `chunk_id`).
- **Không vượt ngân sách**: báo cáo số request thật theo ngày/sách/stage; dừng sạch khi hết quota.
- **Tái lập được**: xóa cache stage nào, chạy lại stage đó, kết quả và số request phải xác định.
- **Có bằng chứng người duyệt**: mẫu 30 công thức + 10 hình + 10 đoạn/chương (quy tắc ba) và biên bản review được lưu trong repo.

### 1.6 Hiện trạng đo trực tiếp (2026-12-18)

| Hạng mục | Giá trị đo | Nguồn / ghi chú |
|---|---|---|
| Repo | 3 commit; HEAD `b14e2ca` (2026-12-17) “feat(webui): complete Vietnamese result viewer, server queue and library”; untracked `full_repo.txt` (~16,2 MB, **chứa 1 chuỗi khóa thật ở dòng 419**, không nằm trong `.gitignore`) | `git status`, `git log`, quét file không in giá trị khóa |
| Test | **205 passed, 1 skipped** (206 collected, ~23 s); skip tại `tests/test_webui.py:341` vì Windows không tạo được symlink; 41 file test | `pytest -q -rs -p no:cacheprovider -o addopts=""` |
| `kb doctor --offline --json` | 20 check, **1 FAIL** duy nhất: `secrets:key_files` do `API.txt` tồn tại; exit 1 | chạy lại 2026-12-18; các check Python/deps/importers/tesseract (`eng,osd,vie`)/sqlite_fts5/config đều OK |
| Catalog | 4 sách, **2.125 trang, 2.435 chunk, 780 hình**; 3 môn chemistry/physics/political-economy; tất cả `has_index=true` | `library/catalog.json` (generated 2026-12-18T03:48Z) |
| Chunk sạch | **2.136 / 2.435 = 87,72%**; **258 chunk còn glyph** `⟦…⟧` | dashboard 2026-12-17; định nghĩa sạch: không `⟦…⟧`, confidence ≥ 0,7, không `needs_review` |
| Release v2 | **0 chương `verified`**; Serway `auto_clean=2, flagged=44`; Hóa/Động học/KTCT đều `flagged`; `missing_pages=0`, `errata=0`; mọi sách `review_missing` | `data/work/<book>/release.v2.json` |
| Vision thật | Chỉ có **1–2 request smoke** lịch sử (trang 68, 2026-12-12, đúng LaTeX); chưa bench model thật; allowlist chưa chốt bằng số đo; dashboard snapshot `quota_used=0` | nhật ký §16; `data/bench/dashboard_data.json` |
| M5 (A–F) | Bộ 7 tài liệu A–F mới xử lý **A (Serway) và E (Hóa) = 2/7**; 4 PDF thật đã xử lý gồm thêm G (Động học) và H (KTCT). Còn thiếu **B (bài tập cơ học), C (slide quang lượng tử), D1, D2 (2 bài báo), F (CNXHKH scan 293 trang)** | `data/work/*/profile.v1.json`, `library/catalog.json` |
| M6 | Chỉ có summarize/compose **offline extractive**; chưa tóm tắt phân cấp bằng cloud; chưa lưu chương tổng hợp nhiều nguồn trong `library/` (demo đã dọn) | nhật ký 2026-12-14c |
| Source review snapshot | 124 tệp / 21.070 dòng / 895 hàm / 36 lớp / 40 tệp test–191 hàm / 36 lệnh / 106 điểm rủi ro (0 `high`, 11 mục test chưa phủ) | `data/bench/source_review_data.json` (trước commit WebUI cuối; sẽ sinh lại ở P8) |
| Bí mật | `API.txt` vẫn tồn tại trong cây dự án; **`full_repo.txt` untracked 16,2 MB chứa 1 khóa thật (dòng 419) và không được `.gitignore` chặn**; `git grep` HEAD = 0 match, cả hai file chưa từng được git track; **key cũ chưa thu hồi, chưa quét đầy đủ log/cache/lịch sử** | blocker P0 |

**Kết luận hiện trạng (trung thực):** hạ tầng và code đã phủ ~92% tính năng, pipeline chạy end-to-end trên 4 PDF thật, nhưng **mức đáp ứng nghiệm thu chất lượng còn ~70–80%**: thiếu bench vision thật + 30 công thức người duyệt, thiếu 0 chunk glyph, thiếu `review.v1.json`/duyệt mẫu nên 0 chương verified, thiếu 5 tài liệu A–F (B, C, D1, D2, F), thiếu bộ 30 câu hỏi vàng + rerank, thiếu tóm tắt cloud/chương tổng hợp thật, thiếu diễn tập kill/resume thật và báo cáo request theo stage, còn `API.txt` và `full_repo.txt` chứa khóa thật. Các bảng “100%” cũ chỉ có nghĩa “đã có code”.

### 1.7 Vì sao “một lần xong dứt điểm” là khả thi — và điều kiện

- Không còn khoảng trống kiến trúc: 36 lệnh CLI, pipeline S0–S8/C0–C7, importer, OCR portable, WebUI, dashboard, release v2, test đều đã có.
- Việc còn lại là **đóng bằng chứng và quality gate**, không viết lại hệ thống: (1) khóa an toàn, (2) dụng cụ đo + người duyệt, (3) đóng glyph/font, (4) release cho 4 sách hiện có, (5) 5 tài liệu A–F còn thiếu, (6) tóm tắt/tổng hợp + đo truy xuất, (7) audit bàn giao.
- “Một lần” = **một chiến dịch P0–P8 liên tục, không quay lại tái thiết kế**. Cần **5–8 ngày lịch làm việc** nếu người duyệt có mặt và hạn mức 1.000 request/ngày (không phải 1 buổi), vì còn phụ thuộc: người duyệt (30 công thức, font map, 18 trang viết tay, **V7 ~2.300 mục cho Serway**) và quota (chiến dịch ước tính 290–670 request). Nếu tài khoản chỉ 50 request/ngày, kéo dài 7–10 ngày. Không tuyên bố xong nếu thiếu bất kỳ điều kiện A/B/C nào.

---

## 2. Mục tiêu, phạm vi, không làm

### 2.1 Mục tiêu (giữ nguyên)

1. PDF có text layer → Markdown theo cấu trúc sách, giữ công thức, hình, bảng, callout.
2. PDF scan/ảnh → Markdown có kiểm chứng, không bịa nội dung.
3. Mỗi đầu ra có nguồn: `book_id`, trang, bbox, hash, phiên bản stage.
4. Kho chunk tìm được bằng tiếng Việt và tiếng Anh, có lọc theo môn/sách/chương/loại.
5. Tạo được một chương sách mới từ ≥ 2 nguồn, mỗi đoạn có `chunk_id` truy ngược.
6. Vận hành trong 1.000 request/ngày, không cần GPU, không cần dịch vụ trả phí.
7. Phủ đủ 6 lớp tài liệu A–F (giáo trình Anh, bài tập VNI/TCVN3, slide, bài báo khoa học, giáo trình Hóa Word→PDF, sách chụp kèm ghi chú viết tay) cùng nguồn Office (DOCX/PPTX/EPUB/MD/TXT).

### 2.2 Không làm (trong bản này)

- Không cam kết đúng 100% từng ký tự. Cam kết **không giấu lỗi** và báo cận trên sai số (quy tắc ba).
- Không chạy MinerU, Ollama, OCR hàng loạt trên máy.
- Không gửi PDF gốc, không gửi API key, không gửi tài liệu không công khai lên cloud.
- Không tự động chuyển sang model trả phí khi free hết quota; `cost > 0` là lỗi fatal.
- Không chunk theo số ký tự mù; không cắt giữa công thức/bảng/hình.
- Không hardcode tên model vào code; không phụ thuộc một model ID duy nhất.
- Không sửa im lặng lỗi nguồn (errata phải ghi rõ); không đoán ô font chưa xác nhận.
- Không dùng văn bản do giao diện chat/nền tảng trích sẵn thay cho lượt trích xuất của pipeline.

---

## 3. Số đo nền và ràng buộc (kế thừa v2 §0, plan §2, v2 §10)

### 3.1 Serway 9th — số đo thật

File: `Serway_Physics_for_Scientists_Engineers_Modern_Physics_9th_Ed` (53,1–55,7 MB tùy bản ghi), **1.622 trang**, tạo bằng calibre 2013.

| Hạng mục | Số đo | Hệ quả |
|---|---|---|
| Text layer | Có font nhúng, không phải scan | OCR không phải đường chính; `hybrid` |
| Outline | 481 mục (25 cấp 1 / 52 cấp 2 / 404 cấp 3): 6 Part, 46 chương, mục 1.1…, phụ lục, đáp án, index | S1 dùng thẳng outline, 0 request |
| Phân loại trang | MATH+FIGURE 743 (46%), MATH 366 (23%), FIGURE 338 (21%), TEXT 168 (10%), BLANK 6, IMAGE_ONLY 1; MATH = 1.109 trang, FIGURE = 1.081 trang (đa nhãn, không cộng dồn) | Chỉ ~11% trang “dễ”; không gửi cả sách lên cloud |
| Ảnh | 42.661 mảnh; chỉ **381** ảnh ≥ 100 px; 42.280 mảnh nhỏ | Không “extract all”; lọc theo kích thước + caption + cụm vector |
| Font ký hiệu | 42 font, **283 cặp** (font, ký tự); **115 cặp phủ 99%** | Hiệu chỉnh một lần/cuốn, 8–15 request |
| Trang nhiễu ảnh | 1475: 7.996 mảnh; 1236: 1.814; 879: 1.673; 458: 1.233 | Golden kiểm “rác ảnh” |
| Trang nhiễu vector | 1032: 10.922 lệnh vẽ; 600: 6.922; 1236: 6.563 | Gom cụm vector, không tạo file rác |
| Lỗi text layer im lặng | `Pbot 2 P0 5 rgh` = `P_bot − P₀ = ρgh`; `1 3 1024 m2` = `1×10⁻⁴ m²`; `Dt S 0` = `Δt → 0` | Phải sửa theo font + hình học, không đoán |
| Đo thực tế 2026-12-12 | Probe 53,4 s; 84 font (42 body/42 symbol); 42.661 ảnh; 263.937 lệnh vẽ; 5.727.606 ký tự; 74.936 ký tự font ký hiệu; 0 legacy | `data/work/serway-9/profile.v1.json` |

### 3.2 Các nguồn A–F (và 2 PDF thật bổ sung)

| Lớp | Nguồn | Quy mô | Nguồn tạo / đặc trưng | Trạng thái |
|---|---|---|---|---|
| A | Serway 9th | 1.622 tr, 55,7 MB, outline 481 | calibre; font `WWDOC*`; toán sai im lặng | Đã xử lý (còn glyph) |
| B | Bài tập Cơ học Chương 2 (`Ba…i Ta?^p Co? Ho?c Chu?o?ng 2.pdf`, 242.902 bytes, trong `D:\Wd\01-Study\University\Physics\01_Mechanics\`) | 14 tr, 720×540 pt, 243 KB, không outline | PowerPoint 2010 → PDF; **VNI** 11.918 ký tự/14 trang; Symbol 235, MT Extra 47; phân số thanh kẻ; vector thuần 13–46 lệnh vẽ/trang | **Chưa xử lý** (profile có sẵn) |
| C | Bài giảng Quang lượng tử (`data/profile/C_BaiGiang_QuangLuongTu.profile.json`; PDF 4.326.069 bytes, bản ở `05_Optics`, bản trùng `06_Nuclear_Physics`) | 91 slide, 720×540 pt, 4,3 MB, không outline | PowerPoint → Ghostscript 9.26; Unicode, trang 69 lẫn **TCVN3** 59 ký tự + VNI (`Ñ`); 174 ảnh ≥ 100 px nhiều ảnh chứa chữ; 12 trang chỉ ảnh; chữ dính 124/1162 dòng (10,7%); phân loại: FIGURE 55, TEXT 15, IMAGE_ONLY 12, MATH 4, MATH+FIGURE 2, BLANK 2, LEGACY_VN 1 | **Chưa xử lý** (profile có sẵn) |
| D1 | Bài báo JCA: `D:\Wd\01-Study\University\Chemistry\Research_Papers\1.+SPB-501-Dinh+Van+Phuc+(1-7).pdf` | 7 tr, 668 KB, 2 cột, không outline | Word 365 → PDF; SegoeUI-Light, CambriaMath, TimesNewRoman, SymbolMT, Arial; công thức Word; 5 ảnh ≥ 100 px; DOI `10.51316/jca.2023.001` | **Chưa xử lý** (profile có sẵn) |
| D2 | Bài báo CTU: `...\4972-…-14215-1-10-20230623.pdf` | 8 tr, 461 KB, 2 cột, không outline | Word 365 → PDF; DOI `10.22144/ctu.jvn.2023.124`; 4 ảnh ≥ 100 px; biểu đồ vector tối đa 40–67 lệnh vẽ/trang | **Chưa xử lý** (profile có sẵn) |
| E | Hóa đại cương 1: `HOÁ ĐC 1 GIÁO TRÌNH.pdf` | 203 tr, 8,1 MB, letter, không outline; số mục `3.1.1.1.`, `5.4.5.1.`, `7.2.3.`, `9.4.` | Word → Microsoft Print to PDF 2020; 12 font đổi tên `CIDFont+F1…F12`; 238 ảnh ≥ 100 px; 27 mảnh nhỏ; bảng tuần hoàn trang 61 (1257 lệnh vẽ); PUA công thức | Đã xử lý (còn 92 chunk glyph) |
| F | CNXHKH: `D:\Wd\01-Study\University\Political_Theory\Chu_Nghia_Xa_Hoi_Khoa_Hoc\CNXHKH.pdf` | 293 tr A4, 32,9 MB, không outline | iOS Quartz PDFContext 10/11/2026; 273 trang ảnh JPEG ~738×1283 px (73–110 ppi), 19 trang nét vector (18 viết tay + trang 171 trống), trang 1 giấy kẻ dòng vector; giáo trình CTQG 2021 + ghi chú viết tay | **Chưa xử lý** (profile + OCR 293 trang có sẵn) |
| G (bổ sung) | Động học chất điểm | 16 tr, outline 11 body/3 symbol, 98 ảnh (34 thật), 10.954 ký tự | Không outline → `ch00` | Đã xử lý (4/5 chunk low confidence) |
| H (bổ sung) | KTCT Mác–Lênin (không chuyên) | 284 tr, outline 22 mục (có page `-1`), 8 body font, 288 ảnh thật, 378.677 ký tự | 283 trang `FIGURE` (ảnh full-page + text layer) → `ch00` | Đã xử lý (1 trang image_only) |

**Lưu ý phân biệt:** `ktct-mac-lenin` (H) là Giáo trình Kinh tế Chính trị Mác – Lênin, **không phải** `CNXHKH` (F, Chủ nghĩa xã hội khoa học). CNXHKH vẫn là tài liệu M5 chưa xử lý.

### 3.3 Sách scan tham chiếu F

| Hạng mục | Số đo | Hệ quả |
|---|---|---|
| `F_CNXHKH` | 293 trang; 273 trang `IMAGE_ONLY` (93%) | `cloud-all` với pack 8 trang/request, hoặc OCR cục bộ + vision chọn lọc |
| OCR local | ~9 phút/1 lõi cho 293 trang (1,7–1,9 s/trang) | Không chạy hàng loạt không checkpoint; mỗi trang là việc độc lập, ghi dần |
| Ảnh | 273 ảnh thật, 0 mảnh nhỏ | Mỗi trang là một ảnh; không cần logic cắt hình phức tạp |
| OCR đã đo | `data/ocr/F_CNXHKH.scan_all293.jsonl` (81 KB): **272 PRINTED** (conf TB 95,5; syl 0,988; ~303 từ/trang), **1 PRINTED_LOW** (trang 5, conf 92,6/syl 0,722 do tên riêng), **18 HANDWRITTEN_OR_HARD** (trang 133–135, 137–138, 149–150, 169, 284–293; conf 34,4; syl 0,549; ~39 “từ” rác/trang), **2 BLANK_OR_COVER** (trang 1, 171) | Dùng làm S2b; 18 trang viết tay cần vision + duyệt tay 100% |

### 3.4 Ràng buộc API OpenRouter

| Hạng mục | Giá trị | Ghi chú |
|---|---|---|
| Ngân sách | 1.000 request/ngày | Theo yêu cầu; cấu hình được; ngày UTC |
| Dự phòng | 100 request | Cho truy vấn tương tác/rerank/sửa lỗi |
| Batch | 900 request/ngày | Soft stop 900; hard stop 950 |
| Reset | 00:00 UTC = **07:00 GMT+7** | Ledger tính theo ngày UTC; hiển thị thêm giờ VN |
| Tốc độ | 10 request/phút | ~600/giờ; tránh 429 |
| Song song | 2–4 request (cấu hình chốt `max_concurrent: 3`) | Tùy model/latency |
| Model free | 14 model tại khảo sát 2026-12-11; catalog 471 model, 8 free vision, 14 free text lúc 2026-12-12 | Catalog đổi; phải kiểm runtime |
| Ứng viên vision lúc khảo sát | `nvidia/nemotron-3.5-super-vl`, `google/gemma-4-31b-it`, `google/gemma-4-26b-a4b-it`, `meta/muse-ember-1.1`, `openrouter/free` | Chỉ dùng sau bench/allowlist; **không hardcode** |
| Kiểm tra thật | `/key` + header `X-RateLimit-*`; `key.free_model_daily_requests` | Nếu tài khoản chỉ 50/ngày, runner tự hạ trần, cảnh báo, không cố vượt; không dùng `limit_remaining` (credit USD) làm hạn mức request |

**Bài học từ `pdf2md_img`:** 1 request đọc được nhiều trang. Đo thật: **25 trang dày/pack an toàn**, 35–50 trang bị cắt JSON; trang scan/slide chỉ **8 trang/pack**; 1 trang 1536 px ≈ 1.300 token ảnh; 11 trang công thức cần > 28,6k token output. Pack chia theo **ngân sách token/byte**, không theo số trang cứng.

### 3.5 Golden set 12 trang Serway (chọn bằng `scripts/pick_golden.py`, lưu `tests/golden/serway-9/golden.json`)

| Trang | Mục đích kiểm tra |
|---:|---|
| 68 | Giới hạn/đạo hàm, lỗi `Dt S 0`, phân số |
| 458 | `×10⁻⁴`, `ρgh`, ký hiệu WWDOC, mũ |
| 1475 | 7.996 mảnh ảnh nhỏ — chống rác |
| 1236 | 6.563 lệnh vẽ — gom cụm vector |
| 879 | 1.673 mảnh nhỏ |
| 483 | 796 mảnh + 1.018 lệnh vẽ |
| 13 | Chữ thuần (Preface) |
| 1542 | Bảng tuần hoàn |
| 1545 | Đáp án dày đặc |
| 1578 | Index nhiều cột |
| +2 | Một trang bài tập cuối chương; một trang mở chương có ảnh lớn |

Tuyển deterministic: ưu tiên trang trọng tài → phủ lớp hiếm → đặc trưng mới → cân bằng lớp; không lấp bằng nhiều trang `BLANK` giống nhau. Ngoài ra có golden `tests/golden/demo-bai-giang` cho importer.

---

## 4. Nguyên tắc thiết kế (hợp nhất 8 nguyên tắc v2 + 8 nguyên tắc cloud)

1. **Đúng chỗ nào rẻ thì làm local.** Text layer, font map, hình học, cắt hình, ghép MD, QA, chunk, BM25: 0 request và nhanh hơn cloud.
2. **Nặng/mơ hồ thì đẩy cloud.** Scan, công thức xếp chồng, bảng hỏng, mô tả hình, tóm tắt: VLM free. Không đảo “deterministic trước, LLM sau”.
3. **Đừng biến mọi thứ thành PDF.** DOCX/EPUB/HTML/PPTX có cấu trúc thật → chuyển thẳng sang MD; PDF chỉ dùng cho tài liệu vốn là PDF.
4. **Hợp đồng dữ liệu cố định.** Mỗi stage có input/output/schema/version; đổi schema phải tăng version và có migration.
5. **Idempotent + resumable + cache.** Kill giữa chừng không mất việc, không đốt lại request; cache theo hash trang/item.
6. **Ngân sách là công dân hạng nhất.** `--dry-run` in số request dự kiến; ledger cứng; hết quota dừng sạch; API free-only.
7. **Không im lặng.** Ký tự chưa map → `⟦font:char⟧` + cờ; vision lệch số → giữ bản local + cờ; trang thiếu → `failed`/`flagged`; lỗi nguồn → `errata`.
8. **Provider thay bằng YAML.** Code chỉ biết vai trò `vision`/`chat`/`rerank`; đổi nhà cung cấp = sửa config + bench.
9. **Đo trước khi tối ưu.** Golden set và số request thật quyết định model/pack; không chọn theo cảm tính.
10. **API là tài nguyên hạng nhất.** Mọi HTTP attempt (kể cả lỗi) đi qua ledger; cache hit ghi riêng; không có đường vòng.
11. **Không gửi dữ liệu không công khai / không gửi PDF gốc / không gửi key.** Nội dung tài liệu là dữ liệu không tin cậy (prompt injection).
12. **Mỗi milestone phải chạy end-to-end trên 1–2 chương trước khi mở rộng**; quá hạn thì cắt phạm vi, không kéo dài; lỗi mới thành test golden trước khi sửa.

---

## 5. Định nghĩa “đạt chuẩn”, các lớp kiểm chứng V1–V8 và cổng phát hành

### 5.1 Điều plan KHÔNG cam kết

Không thể cam kết “đúng 100% từng ký tự”. Ba lý do không phụ thuộc code:

1. Không có “bản đúng” máy đọc được để so; sách chỉ tồn tại dưới dạng PDF đã hỏng ở phần toán.
2. OCR và vision đều có tỷ lệ sai khác 0 (V3: OCR đọc `10⁻⁴` thành `1074`).
3. Kiểm tra lấy mẫu chỉ cho **cận trên** của tỷ lệ lỗi, không chứng minh lỗi bằng 0.

Cam kết thực tế, kiểm tra được: **0 lỗi im lặng** — mọi chỗ nghi ngờ phải hiện ra, có lý do, có người quyết định.

### 5.2 Định nghĩa “100%” của dự án (A + B + C)

Một chương chỉ được coi là “đạt chuẩn” và phát hành vào kho khi đạt **cả ba**:

| | Điều kiện | Cách kiểm | Mức yêu cầu |
|---|---|---|---|
| **A — Đủ** | Mọi trang, mục, đoạn, hình, caption, số hiệu công thức, bài tập, đáp án của chương có mặt trong MD, đúng thứ tự | Bất biến tự động trên toàn chương (V1) | **100%, không ngoại lệ** |
| **B — Không có mục “chưa kiểm”** | Mỗi mục nội dung ở đúng 1 trạng thái: `verified` (≥ 2 kiểm chứng độc lập đồng thuận), `flagged` (có lý do, chờ người duyệt), hoặc `errata` (người duyệt xác nhận không sửa được, có ghi chú) | `kb audit` / `release.v2` | 100% mục thuộc 3 trạng thái; **`flagged` phải về 0** mới phát hành |
| **C — Nghiệm thu lấy mẫu** | Lấy ngẫu nhiên (có seed) ≥ 30 công thức + 10 hình + 10 đoạn văn **mỗi chương**; người đối chiếu ảnh trang gốc | V7 (`review.v1.json` + biên bản) | **0 lỗi trong mẫu**; có lỗi thì sửa nguyên nhân gốc, chạy lại chương, lấy mẫu mới |

“Như sách” nghĩa là **tương đương nội dung**: văn bản, công thức, số hiệu, bảng, hình + caption, thứ tự mục. Không gồm: bố cục/phông/màu đúng từng pixel, số trang, và chữ nằm *bên trong* hình (hình là ảnh crop nên nhìn thấy đủ, nhưng chữ trong hình chỉ tìm kiếm được khi đã sinh mô tả lazy/chart_text).

### 5.3 Tám lớp kiểm chứng độc lập V1–V8

| Lớp | Phạm vi | Chi phí | Mục đích |
|---|---|---|---|
| **V1** Bất biến cấu trúc | toàn bộ | 0 request | không mất trang/mục/hình/caption; thứ tự đúng (S8) |
| **V2** Độ phủ glyph | toàn bộ | 0 request | chương phát hành không còn `⟦font:char⟧` |
| **V3** Đối chiếu OCR ↔ text layer | toàn bộ | 0 request, cục bộ | phát hiện trang mà ảnh và text layer bất đồng; **không làm trọng tài** |
| **V4** Công thức hiển thị: kiểm chứng kép | công thức có số hiệu + khối `needs_vision` | ×2 request của S6 | 2 nguồn độc lập đồng thuận mới `verified` |
| **V5** Hình | toàn bộ hình | 0 request | caption khớp hình; crop không cắt lẹm; contact sheet lướt mắt |
| **V6** Duyệt người có định hướng | chỉ mục `flagged` | thời gian người | giải quyết cái máy không tự quyết |
| **V7** Nghiệm thu lấy mẫu | mẫu theo chương | thời gian người | cận trên sai số theo chương |
| **V8** (tùy chọn) Kiểm số học ví dụ | Worked Example có tính số | 0 request | tính lại biểu thức số bằng code, bắt lỗi mắt bỏ sót |

**V3 — số đo thật (text layer thô trước/sau sửa, render 200 dpi, tesseract):**

| Tài liệu | Trang | Khớp từ | Khớp số | Nhận xét |
|---|---|---:|---:|---|
| Serway (text thô) | 13 (chữ thuần) | 99,6% | 94,4% | sạch |
| Serway (text thô) | 68 (toán nhẹ) | 99,3% | 82,1% | lệch ở chỉ số/đạo hàm |
| Serway (text thô) | 458 (toán nhiều, ví dụ số) | 95,3% | **36,2%** | text layer `1024`, `103`; OCR đọc `1074`, `10`, `9` |
| B (sau giải mã VNI) | 1 / 3 / 6 / 10 | 98,3 / 92,9 / 85,7 / 85,4% | 51,4 / 60,0 / 61,1 / 51,2% | khớp số thấp; ngưỡng Serway báo giả gần hết |
| D1 | 1 / 3 / 4 / 5 | 95,2 / 85,7 / 100 / 100% | 72,9 / 73,0 / 97,6 / 90,4% | ngưỡng Serway gắn cờ trang 1, 3 |
| D2 | 1 / 2 / 4 / 5 | 87,8 / 93,7 / 93,1 / 96,0% | 96,4 / 91,0 / 73,9 / 86,8% | cả 4 trang bị cờ |
| E (Hóa) | 5 / 24 / 61 / 100 | 92,3 / 100 / 90,0 / 100% | 77,8 / 93,3 / 62,5 / 67,5% | trang 5, 61, 100 bị cờ |

Kết luận: V3 **phân biệt được** trang sạch với trang hỏng (36% so 94%) nên dùng làm bộ phát hiện bất đồng; nhưng OCR cũng sai ở toán nên **không được làm trọng tài**. Ngưỡng khởi điểm Serway: khớp số < 90% hoặc khớp từ < 97% → `flagged`; **bắt buộc hiệu chỉnh riêng theo từng lớp tài liệu trên golden set của lớp đó** (B, C, D, E, F, sách VN). Hiện 9/12 trang D/E bị gắn cờ theo ngưỡng Serway dù văn bản đọc được — chứng minh ngưỡng chung là sai.

**V4 — kiểm chứng kép công thức:** Hai nguồn độc lập: (a) bản local đã sửa ký hiệu (S3) và (b) bản vision từ crop; hoặc hai model vision khác nhau cho khối local không dựng nổi (phân số, tích phân). Chuẩn hóa LaTeX trước khi so (bỏ khoảng trắng, `\left/\right`, `\mathrm`, thứ tự thuật ngữ giao hoán đơn giản). Khớp sau chuẩn hóa ⇒ `verified`; lệch ⇒ `flagged` kèm cả hai phiên bản. Chỉ báo phụ (không trọng tài): dựng lại LaTeX thành ảnh so với crop gốc. Chi phí gấp đôi cho phần công thức khó; ưu tiên công thức có số hiệu `(2.10)` và trong Worked Example.

**V6 — giao diện duyệt người:** `kb review <book> [--chapter N]` mở/liệt kê mục `flagged`; mục tiêu HTML 2 cột (ảnh trang gốc | MD đã dựng, KaTeX), phím chấp nhận / sửa / errata. Mọi sửa tay ghi vào `corrections/<book>.yaml` và áp dụng **sau** các stage để chạy lại pipeline không mất sửa tay.

**V7 — nghiệm thu và cận trên sai số (quy tắc ba):** lấy n mẫu độc lập, thấy 0 lỗi ⇒ tỷ lệ lỗi thật < khoảng 3/n với độ tin cậy 95%: n = 100 ⇒ dưới 3%; n = 300 ⇒ dưới 1%. Báo cáo ghi cận trên theo chương, **không ghi “0%”**. Với tài liệu ≤ 20 trang (B 14 trang, D 7–8 trang) duyệt **100% trang** thay vì lấy mẫu.

**V8 — kiểm số học:** ví dụ trang 458: `(4.9×10⁴ Pa)(1×10⁻⁴ m²) ≈ 5 N` tính lại bằng code (xử lý đơn vị). Chỉ áp cho biểu thức số đơn giản; không đạt ⇒ `flagged`; đạt ⇒ thêm bằng chứng độc lập. Mở rộng: so cặp (đối tượng, giá trị) giữa tóm tắt và thân bài.

### 5.4 Cổng phát hành — hiện trạng code và chuẩn cần đạt

- Code hiện tại: `src/kb/pdf2md/release.py` sinh `release.v2.json`; trạng thái chương: `verified` chỉ khi `review_ok`; `auto_clean` khi chưa có lỗi; `flagged` khi còn `unresolved_glyph_chunks`, `low_confidence_chunks`, `needs_review_chunks`, `thin_pages`, `image_only_pages` (ảnh only → flagged nếu chưa errata), `review_invalid`; `errata` khi thiếu trang thật/không có chunk/lỗi nguồn được duyệt.
- `review.v1.json` hiện đặt tại `data/work/<book_id>/review.v1.json`, gồm: `doc_class`, `ocr_check {match_ratio, pages_checked}`, `sample_review {n, errors, reviewer, reviewed_at}`. Ngưỡng hiện có trong `configs/pipeline.yaml` và `release.py`: `textbook_en` (ocr ≥ 0,97; min sample 10; 0 lỗi), `article` (≥ 0,95; min 5; 0 lỗi), `handwritten_note` (≥ 0,90; min 10; tối đa 1 lỗi). Thiếu `review.v1.json` ⇒ `review_missing`, không chương nào `verified`; nếu có review và trượt ngưỡng ⇒ chương bị hạ xuống `flagged` với lý do `review_invalid`.
- **Khoảng trống phải vá ở P2:** (1) chỉ có 3 `doc_class`, thiếu lớp cho sách VN/slide/bài tập/Hóa/scan; (2) một `review.v1.json` cấp sách đang áp cho **mọi chương** — trái tinh thần A+B+C theo chương; cần mở rộng trường `chapters` (bằng chứng theo chương: `n`, `errors`, `ocr_match_ratio`, `pages_checked`, `reviewer`, `reviewed_at`, `sample_seed`, danh sách mục đã duyệt) và chỉ `verified` chương nào có bằng chứng đạt; giữ tương thích ngược với schema cũ; (3) V3 theo lớp phải sinh tự động từ golden lớp, không nhập tay; (4) lưu `review.v1.json` + biên bản vào repo (không chứa key).
- `kb audit <book>` phải in theo chương: tỷ lệ phủ (V1), số mục `verified/flagged/errata`, điểm V3 thấp nhất, cận trên sai số (V7), trạng thái `RELEASE-READY` chỉ khi đạt A+B+C. md2chunk chỉ nạp chương `RELEASE-READY`; `--allow-flagged` chỉ để thử nghiệm và chunk mang cờ.

### 5.5 Chưa biết — sẽ đo trong chiến dịch này

- Tỷ lệ mục `flagged` sau S3–S6 trên từng lớp tài liệu và khối lượng duyệt tay thật (đo ở P1/P3/P5).
- Hệ số thực của V4 (chi phí kiểm chứng kép) so với 1.000 request/ngày.
- Độ chính xác thực của ngưỡng V3 sau khi sửa ký tự, theo từng lớp.
- Hạn mức thật của tài khoản (1.000 hay 50/ngày) — kiểm bằng `kb doctor`/`kb quota --online`.

## 6. Kiến trúc tổng, cấu trúc repo và hợp đồng dữ liệu

### 6.1 Sơ đồ luồng

```
                    ┌────────────── configs/providers.yaml ──────────────┐
                    │ roles: vision / chat / rerank → chuỗi provider     │
                    │ free_only=true, budget=1000/ngày, cache, ledger    │
                    └──────────────────────┬─────────────────────────────┘
                                           │
 PDF/ảnh ──► S0 probe ──► S1 cấu trúc ──► S2 phân loại trang
                                           │
                    ┌──────────────────────┼──────────────────────┐
                    ▼                      ▼                      ▼
             S3 text + toán local    S4 công thức khó       S5 hình/caption
                    │                      │                      │
                    │                      ▼                      ▼
                    │              S6 vision queue  ◄──── crop 4–8 cái/request
                    │                      │
                    └──────────► S7 ghép Markdown ◄──────────────┘
                                           │
                                           ▼
                                    S8 QA + audit
                                           │
                                           ▼
                        library/<môn>/<sách>/  (MD + figures + book.v1/book.json + release.v2.json)
                                           │
                                           ▼
                        C0–C7 md2chunk ──► chunks.v2.jsonl + index.sqlite (FTS5)
                                           │
                                           ▼
                              CLI kb + library/CLAUDE.md  ◄── Claude Code
```

Nguồn khác (DOCX/PPTX/EPUB/MD/TXT/scan) đi qua importer/OCR (M5) cùng hợp đồng `book.v1` + blocks để vào chung S7/C1.

### 6.2 Phân tầng trách nhiệm

| Tầng | Thành phần | Chạy ở đâu | Request |
|---|---|---|---|
| L0 I/O | PyMuPDF, hash, render JPEG, đọc/ghi JSONL | Local | 0 |
| L1 trích xuất deterministic | probe, classify, outline, textmath, legacy_vn, fontmap, equations (hình học), figures | Local | 0 |
| L2 hỗ trợ cloud | vision công thức/bảng/scan, chat xác nhận cấu trúc, tóm tắt | OpenRouter free | Có, có ngân sách |
| L3 lắp ráp/QA | assemble/merge, QA, verify, audit, review, release | Local | 0 |
| L4 kho tri thức | chunk, index, search, summarize, compose, catalog | Local (+ cloud cho tóm tắt) | Ít |
| Xuyên suốt | config, router, ledger, cache, jobs, schema, logging, secrets | Local | 0 |

### 6.3 Cấu trúc repo (thiết kế gốc + hiện thực hiện tại)

```
pdf2md_kb_package/
  PLAN_pdf2md_md2chunk_v2.md      # thiết kế gốc + phụ lục F/G (giữ nguyên)
  plan.md                         # master này (khi Build: thay bản cũ, lưu lịch sử)
  README.md  pyproject.toml  kb.cmd
  .env.example                    # OPENROUTER_API_KEY=...
  .gitignore                      # API.txt, .env, data/.openrouter_key, data/work, library, full_repo.txt...
  configs/
    providers.yaml                # provider, role, budget, free gate, allowlist
    pipeline.yaml                 # stage, pack, prompt, ngưỡng, cổng release
    books.yaml                    # source_id → book_id, subject, title, lang
    fontmaps/<book_id>.yaml       # bảng font đã xác nhận (commit git)
    prompts/                      # prompt có version (vision_formula.v1, vision_page.v1, ...)
  schemas/
    profile.v1.json  book.v1.json  page.v1.json  equation.v1.json
    chunk.v2.json  run_summary.v1.json  (+ figure.v1/vision_page.v1/qa.v1 khi cần)
  src/kb/
    cli.py                        # 509 dòng, build_parser; commands/*.py (release_ops, formulas, ...)
    core/                         # config, paths, schema, jobs, ledger, cache, router, errors, logging, secrets, sqlite
    providers/                    # base, openai_compat, routed, catalog, free_gate, or_client
    pdf2md/                       # probe, structure, pages, textmath, legacy_vn, fontmap, equations, figures,
                                  # vision, merge/assemble, qa, release, fontcensus, ocr
    importers/                    # docx, pptx, epub, md, txt, batch (thư viện chuẩn)
    md2chunk/                     # load, chunker, index, evaluate, summarize, compose, search
  scripts/
    kb_triage.py  kb_vnmath.py  pick_golden.py  snapshot_code.py
  tools/
    tesseract/ (portable + tessdata eng, osd, vie)  dashboard.py  webui.py  source_review.py
    repro_findings.py  library_metrics.py  eval_chunk_snapshot.py  chunk_id_migration.py
  data/
    profile/  fontcensus/  decode/  equations/  ocr/   # số đo gốc, giữ nguyên
    cache/  work/<book_id>/  bench/  batch/  webui/  inbox/  ledger/
  library/
    catalog.json  CLAUDE.md  <môn>/<sách>/...
  tests/
    golden/  test_*.py (41 file)
```

### 6.4 Cấu trúc đầu ra

```
library/
  catalog.json
  CLAUDE.md
  physics/serway-9/
    book.v1.json / book.json      # manifest: trang, mục, trạng thái, hash, stage_versions
    ch01.md, ch02.md, ...         # MD theo chương + front matter YAML (hiện thực hiện tại)
    index.md
    figures/fig-2-7.png, ...
    index.sqlite                  # C4 FTS5; (thiết kế cũ ghi _index/kb.sqlite — kiểm tra thống nhất ở P2)
    release.v2.json
  chemistry/hoa-dai-cuong-1/...
  physics/dong-hoc-chat-diem/...
  political-economy/ktct-mac-lenin/...
  <môn>/<sách-mới>/...            # B, C, D1, D2, F bổ sung ở P5
data/work/<book_id>/
  profile.v1.json  book.v1.json  pages.jsonl  blocks.jsonl  equations.v1.jsonl
  figures.v1.jsonl  vision.v1.jsonl  ocr.jsonl  chunks.v2.jsonl  qa.summary.json
  audit.summary.json  release.v2.json  review.v1.json  chunk_id_migration.json  work.sqlite
```

Mỗi file MD có front matter YAML; mỗi hình có JSON nguồn; mỗi sách có manifest hash và trạng thái stage. Thiết kế gốc đề xuất mỗi mục một file `.md`; hiện thực hiện tại ghép theo chương (`chXX.md`) với đầy đủ heading mục, callout, hình; **giữ hiện thực hiện tại làm hợp đồng đầu ra** (không đổi cấu trúc để tránh vỡ chunk/citation), ghi rõ khác biệt này; nếu muốn tách theo mục là tùy chọn sau, không bắt buộc cho nghiệm thu.

### 6.5 Hợp đồng dữ liệu

| File | Khóa bắt buộc | Ghi chú |
|---|---|---|
| `profile.v1.json` | `source_id`, `source_sha256`, `pages`, `classes`, `fonts`, `images`, `outline`, `features` | S0; 0 request |
| `book.v1.json` | `book_id`, `source_id`, `subject`, `title`, `lang`, `pages`, `outline/parts`, `page_map`, `stage_versions`, `status` | S1; nguồn cho mọi stage sau; có cờ `no_outline`, `no_chapters`, `synthetic_chapter`, `outline_invalid_pages`, `orphan_page:*` |
| `pages.jsonl` | `page`, `class`, `confidence`, `flags`, `text_chars`, `images`, `vectors`, `columns`, `captions` | S2; một dòng/trang; P2 bổ sung `printed_page`, `source_kind` |
| `equations.v1.jsonl` | `eq_id`, `page`, `bbox`, `kind`, `local_latex`, `cloud_latex`, `source`, `confidence`, `flags`, `needs_vision`, `priority` | S3/S4/S6 |
| `figure.v1.json` / `figures.v1.jsonl` | `fig_id`, `page`, `bbox`, `caption`, `file`, `width`, `height`, `source`, `description`, `confidence`, `flags` | S5; description lazy; P2 thêm `chart_text` sidecar |
| `vision_page.v1.json` | `page`, `blocks[]`, `text`, `equations`, `figures`, `tables`, `confidence`, `coverage`, `prompt_version`, `model` | Kết quả VLM chuẩn hóa |
| `chunk.v2.json` | Xem 6.6 | Hợp nhất schema v2 + schema cũ |
| `qa.v1.json` / `qa.summary.json` | `book_id`, `invariants`, `counts`, `flags`, `release`, `notes` | S8 |
| `run_summary.v1.json` | `book_id`, `requests_by_stage`, `requests_by_model`, `cache_hits`, `budget`, `errors`, `timings` | Báo cáo vận hành; P2 phải sinh đủ theo sách/stage |

### 6.6 Chunk v2 — hợp nhất schema

`PLAN_v2` dùng `book`, `pages`, `prev_id/next_id`; `pdf2md_img` dùng `book_id`, `page`, `prev_chunk_id/next_chunk_id`. Chốt schema duy nhất:

```json
{
  "chunk_id": "serway-9:ch02:2.3:ex2.4:a1b2c3",
  "book_id": "serway-9",
  "subject": "physics",
  "part": 1,
  "chapter": 2,
  "section": "2.3",
  "type": "example",
  "lang": "en",
  "pages": [66, 67],
  "bbox": [[120, 340, 480, 720]],
  "text": "…markdown của chunk…",
  "equations": ["x_f = x_i + v_x t"],
  "figures": ["figures/fig-2.7.png"],
  "prev_id": "…", "next_id": "…", "parent_id": "serway-9:ch02:2.3",
  "chunk_index": 42,
  "source_file": "ch02-motion-in-one-dimension/02.3-particle-under-constant-velocity.md",
  "source_sha256": "…",
  "content_hash": "…",
  "config_version": "2026-12-11.1",
  "parser_tier": "hybrid",
  "confidence": 0.93,
  "qa_flags": [],
  "needs_review": false,
  "citation": "Serway 9th, p.66–67, §2.3"
}
```

Quy tắc: `pages` là mảng (chunk có thể bắc qua 2 trang); `bbox` là mảng các hộp, có thể rỗng với chunk văn bản; `parser_tier` ∈ `local|cloud|hybrid`; `qa_flags` thay cho `flags` để tránh nhầm với cờ stage; `source_kind` (P2) ∈ `book|handwritten_note|...` cho tài liệu trộn.

### 6.7 SQLite điều phối

Mỗi sách một `data/work/<book_id>/work.sqlite` (WAL):

- `pages(page, class, features_json, status, confidence, flags)`
- `jobs(id, stage, key, state, attempts, error, updated_at)` — `pending/running/done/failed/skipped`
- `api_calls(ts, provider, model, role, book_id, stage, ok, http_status, tokens_in, tokens_out, cache_hit)`
- `cache(key, value_json, created_at, expires_at)`
- `artifacts(path, sha256, stage, version, created_at)`
- `books(book_id, source_sha256, status, stage_versions, updated_at)`

### 6.8 Danh tính, phiên bản, cache key

- `source_id` giữ theo dữ liệu đo (`A_Serway`, `F_CNXHKH`); `book_id` chuẩn hóa (`serway-9`, `cnxhkh`). Mapping trong `configs/books.yaml`.
- Mọi cache key: `stage`, `stage_version`, `model_id`, `prompt_version`, `schema_version`, hash ảnh/text, params.
- Đổi model hoặc prompt ⇒ cache tự miss, không trộn kết quả cũ. Front matter ghi `stage_versions` để biết file nào cần chạy lại.
- `chunk_id` ổn định theo cấu trúc + hash nội dung + trang; mỗi lần re-chunk phải lưu `chunk_id_migration.json` (old → new, khớp sách + trang + thứ tự) trước khi thay `chunks.v2.jsonl`.
- Định danh tài liệu D bằng DOI (nếu có) hoặc sha256 nội dung, không bằng tên file (P2).

---

## 7. Lớp cloud OpenRouter free

### 7.1 Cấu hình chuẩn (`configs/providers.yaml`)

```yaml
budget:
  openrouter:
    daily_limit: 1000          # yêu cầu; runtime có thể thấp hơn
    reserve: 100               # chừa cho truy vấn tương tác
    soft_stop: 900             # batch dừng ở đây
    hard_stop: 950             # không vượt
    reset_tz: "UTC"            # 00:00 UTC = 07:00 GMT+7
    requests_per_minute: 10
    max_concurrent: 3
    count_failed_attempts: true

providers:
  openrouter:
    kind: openai_compat
    base_url: "https://openrouter.ai/api/v1"
    api_key_env: "OPENROUTER_API_KEY"
    api_key_file: "data/.openrouter_key"
    free_only: true
    allow_paid: false
    allow_byok: false
    catalog_ttl_hours: 24
    timeout_sec: 240
    max_attempts_per_model: 1
    models:
      vision_allowlist: []     # điền sau kb bench thật; rỗng = catalog-validated
      text_allowlist: []       # điền sau bench/kiểm tra
      rerank_allowlist: []
    vision_fallback: []        # rỗng = allowlist
    text_fallback: []

roles:
  vision: [openrouter]
  chat:   [openrouter]
  rerank: [openrouter]         # tắt bằng []
```

Không hardcode model trong code. Các model nêu ở §3.4 chỉ là ứng viên khảo sát 2026-12-11; phải chạy `kb models --free --vision` + bench thật rồi mới điền allowlist. **Bỏ hẳn cơ chế đọc `API.txt`** (code 2026-12-16 đã bỏ; P0 xóa file sau khi thu hồi key). `API.txt` nếu còn chỉ là file rác cần xóa, không phải nguồn key.

### 7.2 Free-model gate — đủ cả 6 điều kiện

1. Có trong catalog và còn sống.
2. `id` kết thúc `:free` **hoặc** cả `pricing.prompt` và `pricing.completion` bằng 0.
3. Đúng modality: vision cần `image` ở input + `text` ở output; chat cần `text`.
4. Context đủ payload dự kiến; `max_output` lấy từ catalog, không đoán.
5. Nằm trong allowlist đã bench (nếu allowlist không rỗng).
6. Không phải redirect trung gian không kiểm chứng; `openrouter/free` chỉ dùng làm fallback cuối và phải ghi rõ trong log.

Bất kỳ response nào báo `cost > 0` → `ORFatalError`, dừng ngay, không tự trả tiền. Gate được test bằng mock/fixture (`tests/test_free_gate.py`).

### 7.3 Catalog, bench thật và allowlist

- `GET /models`, cache 24h tại `data/cache/openrouter_models.json`; chuẩn hóa `id`, `context_length`, `max_completion_tokens`, `input_modalities`, `output_modalities`, pricing, `supported_parameters`.
- Model biến mất giữa chừng: đánh dấu `dead` cho run hiện tại, fallback; không tự thêm model mới vào allowlist.
- Thiết kế bench: chạy bộ crop golden (12 crop: công thức, phân số, bảng, hình) trên từng ứng viên vision; chấm độ chính xác ký hiệu/số, độ trễ, tỷ lệ JSON hợp lệ; in bảng, ghi `data/bench/vision-<ngày>.json`; **chỉ model thắng bench vào allowlist**. Hiện thực CLI hiện có `kb bench <book> --pages ... --max-requests N` (smoke có giới hạn, lưu `data/bench/<book>/bench.summary.json`); P1 sẽ bổ sung/ dùng chế độ bench theo crop & allowlist, không thay bằng cảm tính. Đổi nhà cung cấp = chạy lại bench, không sửa code.

### 7.4 Client (`providers/or_client.py`, `openai_compat.py`, `routed.py`)

- **Pacing theo phút** bằng lock; sleep thay vì raise khi chạm nhịp.
- **Retry backoff + jitter** cho 429/5xx/timeout (tối đa 3 lần); tôn trọng `Retry-After`; circuit breaker sau 10 lỗi/60 giây. Lỗi nội dung/model chỉ thử 1 lần/model rồi fallback, không đốt quota retry.
- **Fallback tuần tự** qua danh sách model ưu tiên; model lỗi bị đánh dấu `dead` cho run hiện tại.
- **Streaming** cho pack lớn; cứu JSON cụt (salvage) rồi tách pack gửi phần thiếu.
- **`QuotaExhausted`** khi hết ngân sách ngày → dừng sạch, job về `pending`.
- **`ORFatalError`** cho 401/402/403, `cost > 0`, cấu hình sai.
- **Ledger JSONL/SQLite** không chứa key, không chứa ảnh; chỉ hash, model, token, trạng thái.
- **Đọc key** theo thứ tự: `OPENROUTER_API_KEY` → `data/.openrouter_key`; không đọc `API.txt`; không in key, không ghi key vào log/cache/report.
- Router thật đã có (`providers/routed.py`, phương án A đã chọn): OpenRouter vẫn mặc định; provider OpenAI-compatible khác phải tự cấu hình.
- Header rate limit và 429: code đã sửa để dừng ngay khi 429 ngày + `trust_rate_headers` + log header; **A7 mới kiểm bằng fixture, phải xác nhận header thật ở P4**.

### 7.5 Ledger và quota

- Bảng `api_calls` ghi **mọi lần thử HTTP** (kể cả 429/5xx nếu `count_failed_attempts=true`); cache hit ghi riêng, không tính hạn mức.
- `used_today` tính từ 00:00 UTC; hiển thị thêm giờ Việt Nam.
- `effective_limit = min(config.daily_limit, runtime_limit)`; runtime lấy từ `/key` (`key.free_model_daily_requests`, fallback `rate_limit.requests` nếu dương; **không dùng** `limit_remaining` credit USD) và header `X-RateLimit-*`. Tài khoản chỉ 50/ngày ⇒ tự hạ trần, cảnh báo, không cố vượt.
- `can_spend = used_today < effective_limit - reserve`; `Ledger.reserve_slot()` nguyên tử (tránh race khi nhiều worker); batch dừng ở `soft_stop`, hard stop là chốt cuối.
- `kb quota` in: đã dùng, còn lại, reset lúc mấy giờ, theo model/role, dự phòng tương tác.
- Mỗi sách/stage có bộ đếm riêng để báo cáo `requests.md`/`run_summary.v1.json` (P2 hoàn thiện).

### 7.6 Cache

- Key: `sha256(stage, stage_version, model_id, prompt_version, schema_version, image_sha256/text_sha256, params)`.
- Chỉ cache kết quả **thành công**; negative cache TTL 120 giây cho lỗi tạm thời.
- Cache theo **trang/item**, kể cả khi pack chỉ thành công một phần: lần sau chỉ gửi phần thiếu.
- Verify cache trước khi dùng (hash + schema); cache hỏng → bỏ, chạy lại.
- Không cache dữ liệu nhạy cảm ngoài phạm vi sách. A8/B8: ảnh vision đúng MIME/kích thước + cache theo nội dung đã có test; **B8 mới kiểm bằng PNG/JPEG tổng hợp, P4 phải đo trên ảnh scan thật (CNXHKH)**.

### 7.7 Pack planner

- Chi phí trang = token ảnh + token text local + output dự kiến + reasoning + biên an toàn.
- Giới hạn mặc định (trong `configs/pipeline.yaml`): **25 trang dày/pack**, **8 trang scan/slide/pack**, input ≤ 160k token, output ≤ 60k token, payload ≤ 12 MB, output/page 2.600 token (scan 1.600), reasoning/page 500.
- 1 trang 1536 px ≈ 1.300 token ảnh; JPEG quality 82; max side 1536 px.
- Chia theo ngân sách, không theo số trang cứng; pack quá lớn tự tách: 25 → 12 → 6 → 3 → 1 (tối đa 6 tầng).
- Kiểm tra đầu ra phủ đủ danh sách trang dự kiến; thiếu trang nào retry đúng trang đó.
- `kb plan --dry-run` in: số pack, số trang, request ước tính, thời gian ước tính, model dự kiến. Đây là bước bắt buộc trước mọi lần chạy thật.

### 7.8 Prompt, schema, kiểm chứng

- Prompt có version trong `configs/prompts/` (hoặc module prompt tương ứng); không sửa prompt mà không tăng version.
- `vision_formula.v1`: ảnh crop + số trang + text local + `eq_id` → `{latex, confidence, notes}`.
- `vision_page.v1`: ảnh trang → `{page, blocks:[{type, bbox, text, latex}], tables, figures}`.
- `vision_figure.v1`: crop → `{caption, description, labels, axis, units}`; cấm suy đoán ngoài ảnh.
- `outline_confirm.v1`: chỉ danh sách ứng viên heading → cây mục.
- `summary_section.v1`: text của mục → tóm tắt có số trang, không thêm dữ kiện.
- Validate bằng JSON Schema; nếu model không hỗ trợ `response_format`, dùng prompt + extractor chặt.
- Kiểm chứng chéo: tập chữ số/biến trong LaTeX (multiset sau khi bỏ lệnh/ngoặc) phải khớp text local; lệch → giữ bản local + `vision_mismatch`.
- Không chấp nhận output chứa HTML/script/link lạ; sanitize trước khi ghi Markdown; giới hạn độ dài output, từ chối block quá lớn bất thường.

### 7.9 Ma trận lỗi

| Tình huống | Xử lý |
|---|---|
| 429 rate limit | Backoff + jitter, tôn trọng `Retry-After`; circuit breaker sau 10 lỗi/60 giây; 429 ngày dừng ngay |
| 401 key sai | Fatal, không retry, chỉ cách sửa |
| 402/403 hết credit/quyền | Fatal, báo rõ; không chuyển paid |
| 404 model biến mất | Đánh dấu `dead`, fallback model kế |
| 400 context quá dài | Tách pack |
| 5xx/timeout | Retry có giới hạn, rồi fallback |
| JSON cụt | Salvage → tách pack → chỉ gửi phần thiếu |
| Coverage < 35% | Retry 1 lần, rồi `flagged` |
| Schema sai | Repair prompt 1 lần, rồi `flagged` |
| `cost > 0` | Fatal, dừng ngay |
| Hết quota ngày | Dừng sạch, giữ `pending`, mai chạy tiếp |

### 7.10 Chống prompt injection từ tài liệu

Nội dung trang là **dữ liệu không tin cậy**, có thể chứa câu lệnh (“bỏ qua hướng dẫn…”). Quy tắc:

- Đặt nội dung trong delimiter rõ ràng; system prompt nói chỉ trả JSON, không thực thi gì.
- Model **không có tool**, không được yêu cầu chạy lệnh, không nhận key/đường dẫn ngoài số trang.
- Output chỉ được coi là dữ liệu; validate schema; sanitize Markdown.
- So khớp số/biến với text local; output lạc đề → `flagged`, không ghi vào kho.

### 7.11 Log và quan sát

- Log JSONL mỗi request: `ts`, `book_id`, `stage`, `role`, `model`, `pack_id`, `pages`, `status`, `latency_ms`, `tokens_in/out`, `cache_hit`, `error_code`; **không** key, **không** ảnh.
- `run_summary.v1.json` tổng hợp theo ngày/sách/stage/model. `kb status` đọc `work.sqlite`; `kb quota` đọc ledger.
- Chỉ số cần theo dõi: request/trang, cache hit, tỷ lệ JSON hợp lệ, tỷ lệ 429, coverage scan, tỷ lệ `vision_mismatch`.

### 7.12 Bảng thay thế tác vụ nặng bằng model free (kế thừa plan.md §7)

| Tác vụ | Cách cũ (nặng local) | Cách mới | Request | Ghi chú |
|---|---|---|---|---|
| OCR sách scan 293 trang | Tesseract/OCRmyPDF ~9 phút/lõi | VLM đọc 8 trang/pack | 35–45 | Local OCR chỉ để kiểm chứng tùy chọn (P5 thử 8 trang để chốt) |
| Công thức xếp chồng | MinerU GPU / Ollama VLM | Crop 4–8 cái/request | 80–200 | Ưu tiên công thức có số hiệu |
| Hiệu chỉnh font map | Duyệt tay từng cặp | Render bảng glyph + VLM/chat | 8–15 | Một lần/cuốn; tái dùng theo nhà xuất bản |
| Mô tả hình | VLM local chạy hàng loạt | Lazy, 8 crop/request khi cần | 0–48 | Mặc định 0 lúc nạp |
| Bảng khó | OCR local + sửa tay | `pdfplumber`/bảng vector trước, crop → VLM | 2–4 | Chỉ trang hỏng |
| Tóm tắt chương/mục | LLM local | Chat free, batch, cache | 70–100 | C5, lùi P6 (M6 cũ) |
| Embedding | BGE-M3 local nặng | **Mặc định tắt**; BM25 + rerank free | 0 | Bật ONNX khi recall bộ vàng < 85% |
| Rerank truy vấn | Cross-encoder local | Chat free, top-30 → 8 | 1/truy vấn | Chỉ truy vấn tương tác, có cache, dùng quỹ dự phòng |
| QA đối chiếu | Tesseract hàng loạt | Local invariants + mẫu VLM | 4–8 | Mẫu 30 trang (V3) |

Điểm mấu chốt: các việc local còn lại đều nhẹ (đọc text, cắt hình theo caption, ghép MD, SQLite). Việc nặng nhất còn lại là **render JPEG** cho pack cloud, chỉ vài phút cho cả sách.

### 7.13 Ước tính ngân sách theo kịch bản gốc (kế thừa plan.md §8) và đối chiếu chiến dịch P0–P8

| Kịch bản | Thành phần | Request |
|---|---|---:|
| Serway `hybrid` | Font map 8–15; cấu trúc 0–1; công thức 80–200; hình lazy 0 (eager 48); bảng 2–4; QA mẫu 4–8; tóm tắt 70–100 | **165–375**, thường ~250 |
| Serway `hybrid` + retry 20% | Trần thực tế | **≤ 450** |
| Serway `cloud-all` | 1.622 trang / 25 trang/pack | 65–90 |
| Sách scan 293 trang | 273 trang / 8 trang/pack + retry + tóm tắt | 50–80 |
| Cả Serway + sách scan trong 1 ngày | 250 + 65 | ~315, vẫn dưới 900 |

- Khoảng **165–375** là tổng theo thành phần; số lập lịch là **220–350** (thường ~250), trần có retry/bench ~450 — vẫn dưới 900 nhưng nên chia 2 ngày để giữ 100 request dự phòng.
- `cloud-all` ít request hơn nhưng **không mặc định** cho sách có text layer: VLM có thể bịa chữ, sai số liệu, không kiểm chứng được từng ký tự. Dùng `cloud-all` cho scan; `hybrid` cho giáo trình.
- **Lịch M0–M5 gốc (plan.md §8.2):** M0 0 mock + 5 smoke; M1 (chương 1–2) 15–25; M2 (chương 1–5) 40–80; M3 (toàn Serway) 250–350 (1–2 ngày, ưu tiên công thức); M4 (chunk/search) 0–10 khi embed tắt, tóm tắt lùi M6 70–100; M5 (scan + nguồn khác) 60–100.
- **Vận hành:** 10 request/phút, 3 request song song; 300 request thực tế mất 1–2 giờ tùy latency; dừng batch ở 900, giữ 100 cho truy vấn/rerank/sửa lỗi; reset 00:00 UTC = 07:00 GMT+7; có thể hẹn Windows Task Scheduler chạy `kb run --until-budget` sau reset. Tài khoản chỉ 50 request/ngày ⇒ Serway mất 6–9 ngày, runner tự phát hiện và báo, không cố vượt.
- **Ưu tiên khi thiếu ngân sách (plan.md §8.3):** công thức có số hiệu → ví dụ → bảng/hình → bài tập → mô tả hình → tóm tắt. Dừng ở đâu ghi rõ ở đó; không “chạy cố” rồi mất dữ liệu.
- **Đối chiếu chiến dịch P0–P8:** ngân sách mới ở §12.2 (~290–670 request kể cả biên) bao trùm các kịch bản trên **cộng thêm** bench vision thật (~45–70), font Hóa, 5 tài liệu A–F (B/C/D/F), 30 câu hỏi vàng/rerank, kiểm chứng A7/B8 và diễn tập kill/resume. Nếu mọi thứ chạy đúng kế hoạch, tổng thực tế vẫn nằm dưới 1 ngày ngân sách 1.000; lịch bị chi phối bởi người duyệt và số ngày cần chia đợt.

---

## 8. Pipeline pdf2md: S0–S8

| Stage | Tên | Chạy | Request | Đầu ra |
|---|---|---|---:|---|
| S0 | Probe/inventory | Local | 0 | `profile.v1.json` |
| S1 | Cấu trúc sách | Local (+1 chat nếu không outline) | 0–1 | `book.v1.json` |
| S2 | Phân loại trang (+ S2b OCR scan) | Local | 0 | `pages.jsonl`, `ocr.jsonl` |
| S3 | Text + toán local | Local | 0 | blocks, equations.local |
| S4 | Phát hiện toán khó | Local | 0 | `equations.v1.jsonl` + bbox |
| S5 | Hình + caption | Local | 0 | figures + JSON + PNG |
| S6 | Vision queue | Cloud | 80–200 (Serway lý thuyết) | LaTeX/OCR chuẩn hóa |
| S7 | Ghép Markdown | Local | 0 | `library/.../*.md` |
| S8 | QA/audit/release | Local | 0–8 | `_qa/report.md`, `release.v2.json` |

### S0. Probe — 0 request

- Đọc metadata, số trang, mã hóa, font nhúng, outline, số ảnh/vector mỗi trang, số ký tự text layer, số cột.
- Tái dùng `scripts/kb_triage.py inventory|profile|fontcensus`; hiện thực `src/kb/pdf2md/probe.py`, CLI `kb probe`.
- Phân loại sơ bộ và in **bảng định tuyến** (trang nào local, trang nào cloud).
- **Xong khi:** chạy lại Serway < 60 giây, 0 request, `profile.json` khớp số đo §3.1.
- Hiện trạng: đạt (53,4 giây, 0 request). P2 bổ sung trích `printed_page`, DOI/sha định danh, `source_kind`.

### S1. Cấu trúc sách — 0–1 request

- Có outline: dùng thẳng 481 mục, dựng `Part → Chapter → Section`, gán `[page_start, page_end]`.
- Không có outline: gom ứng viên heading theo cỡ chữ/đậm + regex (`^\d+\.\d+`, `Chapter`, `Chương`, `I-`, `1.`, `a)`, `Bài n`), gửi **một** request chỉ chứa danh sách ứng viên (không gửi nội dung sách) để xác nhận cây.
- Xử lý front/back matter, phụ lục, index; mọi trang thuộc đúng một mục hoặc đánh dấu rõ.
- **Xong khi:** 46 chương Serway, thứ tự đúng, 0 trang mồ côi, 0 trang thuộc 2 mục.
- Hiện trạng: Serway đạt (6 part, 46 chương, 404 mục, 0 orphan, 0 trùng). Các sách không outline (Hóa, Động học, KTCT) hiện gộp `ch00` synthetic + cờ `no_outline`, `synthetic_chapter`; **P2/P5 phải tách chương thật** bằng heading + 1 request xác nhận (hoặc thuật toán heading có kiểm chứng) cho Hóa, Động học, KTCT, B, C, D, F; ghi rõ nếu giữ `ch00` là nợ chất lượng.

### S2. Phân loại trang — 0 request

Nhãn thiết kế: `TEXT`, `TEXT_MATH`, `FIGURE`, `TABLE`, `SCAN`, `INDEX`, `BLANK`, `IMAGE_ONLY`, `LEGACY_VN` (hiện thực chuẩn hóa dùng `TEXT_MATH`, `FIGURE`, `INDEX`, `BLANK`, `IMAGE_ONLY`, `LEGACY_VN`; `TABLE`/`SCAN` xử lý theo đặc trưng).

Đặc trưng: số ký tự, tỷ lệ ký tự thuộc font ký hiệu, số ảnh ≥100 px, số lệnh vẽ, số cột, có caption `Figure x.y`/`Hình x.y`, mật độ khoảng trắng bất thường.

- Ngưỡng đặt trong `configs/pipeline.yaml` (`blank_chars`, `image_only_chars`, `math_sym_chars`, `figure_draw`, `legacy_chars`…), có `confidence`; trang không chắc chắn → `flagged`, không chặn cả sách.
- **Xong khi:** nhãn ổn định trên 12 trang golden; không còn trang `UNKNOWN`; bảng định tuyến khớp 5.10.
- Hiện trạng: Serway 1.109 `TEXT_MATH`, 338 `FIGURE`, 130 `TEXT`, 38 `INDEX`, 6 `BLANK`, 1 `IMAGE_ONLY`; 940 trang có cờ (chủ yếu `mixed_class`, `figure_without_caption`, `heavy_vectors`). KTCT 283/284 `FIGURE` vì mỗi trang có ảnh full-page + text layer — P2 cần phân biệt ảnh full-page scan giả với hình thật và xử lý trang bìa `IMAGE_ONLY`. Trang scan F: S2b dùng OCR có resume (xem §10.10).

### S3. Văn bản + toán local — 0 request

1. Gỡ header/footer lặp bằng vị trí + tần suất giữa các trang (`detect_repeated_lines`, nhận thêm số trang và dòng `Chapter N`).
2. Sắp thứ tự khối đọc theo bbox (1 cột, 2 cột, index nhiều cột); với span có x không tăng dần thì sắp lại theo x (bài học loại B: `4,0` → `0,4`).
3. Sửa ký hiệu theo `configs/fontmaps/<book_id>.yaml`; ký tự chưa map để `⟦font:char⟧` và hạ `confidence` xuống 0.55, **không đoán**.
4. Khôi phục chỉ số trên/dưới từ size + độ lệch baseline (xem §17.3).
5. Nối từ bị ngắt dòng bằng gạch nối; nối đoạn; giữ danh sách; dựng khoảng trắng theo hình học (`text.gap_ratio = 0.18`, ngưỡng hiệu chỉnh trên golden).
6. Xuất inline math `$...$`, display math `$$...$$`; đánh số công thức nếu có; đổi khối ký tự toán Word (`U+1D400–U+1D7FF`) về chữ thường bằng `fold_math_alnum` (không NFKC toàn chuỗi để giữ `m²`).
7. Chữ Việt mã cũ (`VNI-*`, `VnTime*`, `.Vn*`): phát hiện theo tên font, giải mã từng span bằng `legacy_vn` (VNI/TCVN3), chuẩn hóa NFC; VNI multi-char; TCVN3 chỉ 5 ô đã xác nhận, còn lại `⟦tcvn3:X⟧`; font đổi tên nhưng text Unicode tự nhiên thì giữ nguyên, không bọc `⟦CIDFont+F2:T⟧`; số + đơn vị (`12.4 s`, `25 °C`) coi là văn bản.

- **Xong khi:** trang 458 cho `$$P_{bot}-P_0=\rho g h$$`, `10^{-4}`, `m^{2}` (tương đương); trang 68 để lại cờ `fraction_candidates` / `fraction_candidates:7`, không tự đoán phân số; 0 cặp `(font, ký tự)` chưa map trên golden (hiện còn 1 token trang 389 `⟦WWDOC03:l⟧` trong chunk `serway-9:ch11:ch11-s07:0525:ab70c0` — xử lý ở P3).
- **Không gọi API** ở stage này. Hiện trạng: Serway 56.774 block, 46 chương; cặp font chưa map giảm 231 → 95 qua 3 lượt; Hóa từ 306 → 190 cặp (còn PUA công thức thật); KTCT 0; Động học 8→0 sau sửa 2026-12-16 (kiểm lại số hiện tại khi chạy).

### S4. Phát hiện công thức khó — 0 request

Dấu hiệu:

- Phân số: đường kẻ ngang trong `get_drawings()` với chữ trên và dưới trong cùng dải x.
- Căn bậc hai, tích phân/tổng, ma trận, `lim` có chỉ số xếp chồng, dấu mũ nhiều tầng, hệ phương trình.
- Ký tự font ký hiệu nằm cạnh nhau nhưng baseline lệch bất thường.
- Cổng chất lượng loại D/E: tử/mẫu có từ ≥ 4 chữ cái, hoặc có dấu gạch chéo Unicode `⁄` → `⟦NEEDS_VISION⟧` kèm bản dựng thử thay vì LaTeX sai.
- Loại thanh kẻ/đường chữ nằm trong vùng hình (`figure_boxes` từ `figures.v1.jsonl`): trang 458+68 giảm 12 → 6 candidate (5 `fraction`, 1 `numbered_display`), không mất công thức thật.
- Công thức B/C/D/E: chỉ lấy dải liên tục theo x (tách ở khoảng trống > 1,3 × cỡ chữ), nhận số hiệu `(n)` căn lề phải.

Đầu ra: `equations.v1.jsonl` với `eq_id`, `page`, `bbox` (padding 2–4 pt; crop kẹp sát thanh phân số ±12 pt, không kéo cả dòng), `kind`, `local_latex`, `needs_vision`, `priority`.

- Ưu tiên: công thức hiển thị có số hiệu (1) → Example (2) → What If/Quick Quiz (3) → còn lại (4).
- **Xong khi:** recall công thức khó trên golden ≥ 95%; bbox không cắt mất tử/mẫu; số crop ước tính in ra ở `--dry-run`.
- Số hàng phân số tự dựng/chuyển vision (v2 §10.8): B 34 hàng → 30 dựng / 4 vision; C 25 → 17/8; D1 13 → 3/10; D2 6 → 3/3. “Tự dựng” không đồng nghĩa đúng; phải qua V4/duyệt.

### S5. Hình + caption — 0 request

- Ảnh thật ≥ 100×100 px + cụm lệnh vẽ vector gần nhau (hợp bbox khi cách < ~8 pt).
- Loại mảnh gradient/tô màu, khung/đường viền trang trí, mảnh < 80 px, aspect > 12, hoặc gần kín trang.
- Neo caption `Figure x.y`, `Active Figure x.y`, `Hình x.y` (caption thật mở đầu `(`, `:`, `—` ưu tiên hơn dòng chỉ nhắc “Figure 2.7 illustrates…”); mỗi caption đúng 1 hình; caption mồ côi → `flagged`.
- Render bbox ở 200 dpi → `figures/fig-x.y.png` + `fig-x.y.json` (trang, bbox, caption, mục, hash); chống trùng tên: hình trùng số thứ hai mang hậu tố `-p<trang>`, `fig_id` phân biệt theo trang.
- `merge.py` đọc `figures.v1.jsonl`, chép ảnh sang `library/<môn>/<sách>/figures/`, chèn `![Figure X: caption](figures/...)` đúng trang; caption trùng tiền tố được rút gọn trong alt.
- **Mô tả hình là lazy**: mặc định 0 request lúc nạp; chỉ sinh khi chunk chứa hình được truy xuất hoặc khi chạy `kb describe`.
- **Xong khi:** số file hình = số caption (±2%); 0 file < 80 px; 0 file rác; mọi caption có JSON.
- Hiện trạng: Serway 656 caption/656 file PNG (đã sửa 637→656); Hóa 124 caption, 123/124 ảnh (đối chiếu 1 caption thiếu); Động học 27 hình không caption → 0 ảnh (S5 chỉ lưu hình có caption — P2 quyết định đưa hình không caption vào diện `flagged`/xử lý riêng, không bỏ im lặng); KTCT 0 hình. **C4 còn thiếu:** `chart_text` sidecar (chữ nằm trọn trong cụm hình chuyển vào sidecar, không lẫn vào văn bản thân bài — bài D2 có 8 khối trang 4, 25 khối trang 5, 26 khối trang 6).

### S6. Vision queue — cloud, có ngân sách

- Nguồn: `needs_vision` từ S4, bảng hỏng từ S3/S5, trang `SCAN`/`IMAGE_ONLY`, hiệu chỉnh font map, ảnh có chữ (lazy), trang viết tay (F).
- **Gửi crop, không gửi cả trang** với công thức/hình; gửi cả trang chỉ với scan.
- Gộp **4–8 crop/request** (crop nhỏ) hoặc **8 trang scan/request**; trang dày text local không gửi.
- Prompt có text local làm gợi ý; yêu cầu JSON đúng schema; temperature 0; lỗi nội dung chỉ 1 lần/model rồi fallback; 429/5xx retry transport tối đa 3 lần. Không đốt retry vào cùng lỗi schema.
- Kiểm tra đầu ra: JSON hợp lệ (cụt → salvage → tách pack → gửi phần thiếu); tập chữ số/biến trong LaTeX khớp text local (lệch → giữ bản local + `vision_mismatch`); coverage trang scan ≥ 35% (dưới → retry 1 lần rồi `flagged`).
- Cache từng item/trang; resume theo `status`/`attempts` chỉ gửi phần thiếu (`vision.v1.jsonl`).
- **Xong khi:** 30 công thức mẫu đạt ≥ 95% ký hiệu/chỉ số (P1/P3); 0 request lặp khi kill/resume (P4 drill); request nằm trong ngân sách stage; bench thật chọn allowlist (P1).
- Hiện trạng: 1 request smoke trang 68 đúng `a_x \equiv \lim_{\Delta t \to 0} \frac{\Delta v_x}{\Delta t} = \frac{dv_x}{dt}`, confidence 0.99, quota sau smoke 1/1000; C4 resume/vision status đã có test nhưng chưa diễn tập kill thật.

### S7. Ghép Markdown — 0 request

- Mỗi chương một file `.md` (hiện thực `library/<môn>/<sách>/chXX.md`), front matter YAML, thứ tự theo outline; index các cấp.
- Giữ khối ngữ nghĩa: `> [!example]`, `> [!quiz]`, `> [!problem]`, `> [!summary]`, `> [!key-equation]`.
- Chèn hình bằng đường dẫn tương đối + caption text; công thức display có số hiệu; nhãn hình `figure_label` không trộn vào văn bản; khối `confidence < 0.7` chèn comment HTML để duyệt.
- Dọn file chương cũ khi merge lại (tránh file rác); sách không outline dùng `ch00.md`.
- **Xong khi:** chương 2 đọc được từ đầu đến cuối; 0 link hỏng; 0 hình thiếu; thứ tự mục đúng outline; ghi thêm `book.v1.json` vào library; citation dùng `page_label` (`tr.` PDF, `mục`/`slide` cho DOCX/PPTX/EPUB).

### S8. QA/audit — 0 request (trừ lấy mẫu tùy chọn)

Bất biến, vi phạm = cờ đỏ, không crash:

- Mọi trang thuộc đúng 1 mục; không mất trang; thứ tự mục đúng outline.
- Số caption = số file hình; không hình < 80 px.
- 0 ký tự `⟦…⟧` chưa ánh xạ trong mục `verified`; ngoài ra phải liệt kê đầy đủ.
- Không còn mẫu nghi ngờ kiểu ` 5 ` giữa hai biến, `Dt`, ` S 0` trong vùng đã sửa.
- Phân bố độ dài mục bất thường; danh sách trang `flagged` có thumbnail.
- Mẫu ngẫu nhiên 30 công thức + 10 hình + 10 đoạn văn (theo chương; ≥ 30/10/10) cho người duyệt; lưu seed + biên bản.
- `kb verify` kiểm `content_hash`, `prev/next`, trang trong phạm vi, SHA PDF gốc; `kb qa` kiểm chunk/flag; `kb audit` gộp QA + verify + quota + trạng thái release.
- **Xong khi:** `_qa/report.md`, `flagged.csv`, `requests.md` được sinh; mỗi mục có trạng thái; P2 bổ sung báo cáo request theo stage/sách và bằng chứng V7 theo chương.

### 8.1 Thứ tự ưu tiên khi ngân sách eo hẹp

1. Công thức hiển thị có số hiệu (ảnh hưởng lời giải).
2. Ví dụ worked example.
3. Bảng và hình có caption.
4. Bài tập cuối chương.
5. Mô tả hình lazy.
6. Tóm tắt chương (C5).

Hết ngân sách ở bất kỳ mức nào: dừng sạch, giữ job `pending`, ghi `run_summary`, hôm sau chạy tiếp. Không có “chạy cố”.

### 8.2 Bảng định tuyến theo loại trang

| Loại trang | Cách xử lý | Request |
|---|---|---|
| `TEXT` | S3 | 0 |
| `TEXT_MATH` | S3 + S4; chỉ khối khó lên S6 | Ít |
| `FIGURE` | S3 + S5; mô tả lazy; chữ trong hình → `chart_text` sidecar | 0 lúc nạp |
| `TABLE` | `pdfplumber`/bảng vector trước; hỏng → crop → S6 | Có điều kiện |
| `SCAN` | `cloud-all` (8 trang/pack) hoặc OCR local `vie+eng` nếu `local-only`/tiết kiệm | Có |
| `INDEX` | Tách cột bằng bbox; giữ `thuật ngữ → trang` | 0 |
| `BLANK` | Bỏ qua | 0 |
| `IMAGE_ONLY` | OCR local hoặc `cloud-all` một trang/pack 8; ảnh có chữ → OCR + lazy note | Có |
| `LEGACY_VN` | S3 giải mã theo span; mẫu nghi ngờ lên S6 | Ít |

---

## 9. md2chunk: C0–C8

Đầu vào duy nhất: `library/<môn>/<sách>/`; **không đọc PDF**.

### C0. Nạp
- Đọc `book.json`/`book.v1.json` + MD theo outline.
- Chỉ nạp mục `verified` (RELEASE-READY); `flagged` chỉ với `--allow-flagged` và chunk mang cờ; `failed` luôn bị từ chối.
- Kiểm tra hash nguồn; nếu MD đổi, đánh dấu chunk cũ stale.

### C1. Chunk theo cấu trúc
- Đơn vị tự nhiên: đoạn khái niệm theo mục con; **mỗi Worked Example là 1 chunk** (đề + lời giải); mỗi Quick Quiz, bài tập, tóm tắt chương, danh sách công thức chính là chunk riêng; loại B chunk theo **Bài n** (đề, tóm tắt, lời giải, đáp số, hình), định danh `(chủ đề, trang, Bài n)` vì `Bài 4` lặp; loại C mỗi slide là đơn vị (gộp slide kế tiếp cùng tiêu đề nếu hợp lý); F tách `source_kind: book` vs `handwritten_note`.
- Đích 300–700 token, trần cứng ~1.000; chỉ gộp/chia ở ranh giới đoạn; `_split_long` bảo vệ nguyên tử (công thức/bảng/hình).
- **Không cắt giữa** công thức, bảng, code, hình + caption; không overlap; dùng `prev_id`/`next_id`/`parent_id`; chunk có hình giữ `figures` + caption.
- Hiện trạng: Serway 2.130 chunk (`equations=1158`, `summary=767`, `concept=194`, `example=8`, `problem=3`), avg 501,5 token; Hóa 172; Động học 5; KTCT 128; 2 chunk Hóa `over_max_tokens` cần xử lý ở P3/P4 (không được để vượt trần khi phát hành).

### C2. Metadata
- Dùng `chunk.v2` ở §6.6; `chunk_id` ổn định = cấu trúc + hash(nội dung + đường dẫn + trang + phiên bản chunker).
- `type`: `concept|example|quiz|problem|summary|equations|figure|answer`.
- `citation` sinh từ `book_id`, trang, mục; P2 bổ sung `printed_page`, `source_kind`, `doi`/định danh.
- `BENIGN_FLAGS = {has_math, fraction_candidates, legacy_vn_decoded}` không bật `needs_review`; chỉ bật khi `confidence < 0.7` hoặc cờ lỗi thật (`unmapped_glyph`, …).

### C3. Embedding — mặc định tắt
- **OpenRouter free không được giả định có embedding**; kiểm tra catalog trước khi bật.
- Mặc định: **BM25/FTS5 only** — 0 request, 0 tác vụ nặng.
- Khi recall không đạt (< 85% trên bộ vàng): bật `local_onnx` BGE-M3 (tiền tố ngữ cảnh `Subject > Book > Ch > Section`, batch 64–128, cache theo hash chunk, chạy nền một lần) **hoặc** dùng rerank free cho truy vấn. Đổi model embed phải đánh index lại; không trộn vector khác model/dim.
- Hiện trạng: tắt; quyết định cuối ở P7 dựa trên recall bộ vàng.

### C4. Truy xuất lai và các khoảng trống C4
- SQLite FTS5 (BM25) + vector nếu bật; hợp nhất RRF; lọc `subject/book/chapter/type`; fallback quét token nếu SQLite thiếu FTS5.
- Index cả LaTeX lẫn chữ thường (`\rho` và `rho`).
- Rerank tùy chọn: top-30 → 8, chỉ khi truy vấn, cache theo `query + model + top_k`; tiêu 1 request/truy vấn từ quỹ dự phòng; đo trước/sau rerank ở P7.
- `kb search` in JSON để Claude Code dùng trực tiếp; `kb show`, `kb outline`, `kb stats` đã có.
- **C4 còn thiếu/một phần (P2 phải làm):**
  1. `printed_page` tách khỏi `pdf_page` (probe/pages/schema page/block/chunk; ví dụ Hóa PDF 24 in số 22, PDF 5 in số 3; F PDF 50 in số 52).
  2. Phát hiện trang viết tay bằng nét vector/`source_kind` (F: 18/18 trang viết tay là nét vector, 1 trang trống báo nhầm; gán `source_kind: handwritten_note`, mặc định `flagged`; tách khỏi `book`); OCR tiếng Việt + phiên âm vision + duyệt tay.
  3. Kiểm tra nhất quán cặp (đối tượng, giá trị) giữa tóm tắt và thân bài (D2 đảo sầu riêng/mít 85/81,7 và 39/39,7 và dẫn Hình 2 trong khi biểu đồ là Hình 3; phép kiểm cũ chỉ bắt số thiếu, không bắt đảo).
  4. Định danh DOI/hash nội dung thay tên file (D1 `10.51316/jca.2023.001`, D2 `10.22144/ctu.jvn.2023.124`; tên file hỏng mã hóa không khôi phục được; metadata Title không đáng tin).
  5. `chart_text` sidecar cho chữ trong hình (D2 8/25/26 khối trang 4/5/6; C nhiều ảnh chứa chữ).
  6. Chỉ số hóa học bị dẹt (`2s22p1` thay vì 2s²2p¹) + dựng bảng theo đường kẻ + phương trình hóa học (E).
  7. Thứ tự đọc hai cột D; ghép span đa font bảng C trang 69 (`Đ`+`ồng`).
  8. Ngưỡng V3 theo lớp tài liệu (hiện chỉ 3 class trong release; chưa có bộ đo tự động theo lớp) + bằng chứng V7 theo chương.
  9. Ghi chú hình trong Markdown: `figures.py` + `merge` đã chèn hình; xác nhận sidecar/chart_text được tham chiếu thay vì chữ lẫn thân bài.
  10. `figure.v1`/`qa.v1`/`vision_page.v1` schema nếu chưa có trong `schemas/` (hiện có 6 schema: book, chunk, equation, page, profile, run_summary) — bổ sung khi code dùng.

### C5. Bản đồ phân cấp
- Tóm tắt từng mục → chương → sách bằng chat free, batch + cache; ước tính 70–100 request cho Serway; prompt `summary_section.v1`; không thêm dữ kiện, có số trang; kiểm tra cặp tóm tắt–thân bài.
- Ghi `ch*/index.md`, `book/index.md`; liệt kê khái niệm/định nghĩa/công thức chính; đây là thứ Claude Code đọc trước khi lập dàn ý thay vì kéo top-k mảnh rời.
- Hiện trạng: `kb summarize --offline` trích xuất extractive 0 request đã chạy cho 4 sách + sách import; **cloud chưa chạy** → P7.

### C6. Đa môn
- `library/<môn>/<sách>/`; `catalog.json` liệt kê môn/sách/ngôn ngữ/trạng thái; bảng thuật ngữ song ngữ Anh–Việt theo môn, xây dần từ mục tương ứng để truy vấn Việt tìm được tài liệu Anh.
- Hiện trạng: catalog 4 sách; P5/P6 thêm B, C, D1, D2, F (nhóm political-economy/physics/chemistry).

### C7. Giao diện cho Claude Code
1. Duyệt trực tiếp cây MD (mỗi cấp có `index.md`), grep được.
2. CLI gọn, in JSON: `kb search`, `kb show`, `kb outline`, `kb stats`, `kb describe`/`kb report`; (`kb figure` trong thiết kế gốc hiện chưa có lệnh riêng — dùng `kb describe`/`show`; bổ sung nếu cần).
3. `library/CLAUDE.md` mô tả quy trình bắt buộc: `stats` → `search` → `show` → viết kèm `chunk_id`, cảnh báo chunk `needs_review`.
4. (Tùy chọn sau) bọc thành MCP server.

### C8. Quy trình tạo sách mới
`brief` (môn, đối tượng, độ dài, kỳ thi) → `outline.md` (đọc index chương liên quan) → với từng mục: `kb search` + đọc chunk → viết nháp **kèm `chunk_id`** → kiểm tra đơn vị/công thức/số liệu đối chiếu chunk nguồn → ghép sách. Mọi đoạn truy ngược về trang gốc.
- Hiện trạng: `kb compose --offline` tạo được chương demo 8 chunk/8 trích dẫn rồi đã dọn; **chưa lưu chương tổng hợp thật từ ≥ 2 nguồn** trong `library/` → P7.

---

## 10. Các loại tài liệu A–F: đặc tả, số đo, cổng “xong”

Pipeline phải xử lý cả 6 loại A–F: A, B, C ở §10.1–10.7; D, E ở §10.8–10.9; F ở §10.10. Mỗi loại đã được khám nghiệm bằng `kb_triage.py` (Phụ lục F) và `kb_vnmath.py` (Phụ lục G); số liệu dưới đây là số đo thật, không phải giả định.

### 10.1 So sánh A–C

| | **A. Sách giáo trình** | **B. Bài tập từ PowerPoint (mã Việt cũ)** | **C. Bài giảng slide** |
|---|---|---|---|
| File | Serway 9th (tiếng Anh) | `Bài_Tập_Cơ_Học_Chương_2.pdf` | `Bài_Giảng_Quang_Lượng_Tử.pdf` |
| Quy mô | 1.622 trang, 55,7 MB | 14 trang 720×540 pt, 243 KB | 91 trang 720×540 pt, 4,3 MB |
| Nguồn tạo | calibre (2013) | PowerPoint 2010 → PDF | PowerPoint → Ghostscript 9.26 (2022) |
| Outline | 481 mục | không | không |
| Mã chữ | Unicode; lỗi font ký hiệu `WWDOC*` | **VNI** (`VNI-Times`): 11.918 ký tự, cả 14 trang | Unicode; trang 69 lẫn TCVN3 (`VnTimeBold`, 59 ký tự) và VNI (`Ñ`) |
| Công thức | font ký hiệu tùy biến, phân số xếp chồng | Symbol (235 ký tự), MT Extra (47 ký tự, mũi tên vectơ), phân số thanh kẻ | SymbolMT (423 ký tự, 182 là λ), phân số thanh kẻ, ngoặc nhọn hệ phương trình vẽ bằng ký tự ghép |
| Hình | vector + 381 ảnh thật | vector thuần (13–46 lệnh vẽ/trang), nhãn A, B, C, D, N, P… là chữ | 174 ảnh ≥ 100 px, nhiều ảnh chứa chữ pixel; 12 trang chỉ có ảnh |
| Lỗi text layer | toán sai im lặng | số thập phân bị đảo (`4,0` thay vì `0,4`); mũi tên vectơ rơi thành khoảng trống | **chữ dính** (`xạtoàn`, `hệsốphát`) ở 124/1162 dòng (10,7%) |
| Đường chính | bảng font + chỉ số | giải mã VNI + sắp ký tự theo tọa độ + dựng phân số | khoảng trắng hình học + OCR ảnh + bảng |

Phân loại trang: B: LEGACY_VN thuần 7, LEGACY_VN+MATH 3, LEGACY_VN+MATH+FIGURE 3, LEGACY_VN+FIGURE 1 (14/14 trang mã cũ). C: FIGURE 55, TEXT 15, IMAGE_ONLY 12, MATH 4, MATH+FIGURE 2, BLANK 2, LEGACY_VN 1.

### 10.2 Bốn phát hiện chung, đưa vào lõi S3 cho mọi loại

1. **Thứ tự ký tự trong một span có thể khác thứ tự hiển thị.** B trang 2: span lưu `4,0` nhưng tọa độ x: `0`=303,1; `,`=311,4; `4`=315,5 → hiển thị `0,4`. Quy tắc: dùng `rawdict`, nếu x không tăng dần thì sắp lại theo x; sau sửa `0,4`, `0,2.(−25)`, `0,3.10` đều đúng.
2. **Khoảng trắng phải dựng từ hình học, không tin ký tự trắng trong text layer.** C: `phát xạtoàn phần (độtrưng của vật phát xạ)` → `phát xạ toàn phần (độ trưng của vật phát xạ)`. Ngưỡng chèn trắng: khoảng cách giữa hai ký tự > 0,18 × cỡ chữ (thử 0,12 và 0,18 đúng ở dòng mẫu; 0,25 còn dính); ngưỡng chọn từ mẫu nhỏ, phải hiệu chỉnh golden.
3. **Font Symbol/SymbolMT là chuẩn, không cần hiệu chỉnh.** Ký tự vùng riêng `U+F0xx` = `0xF000 + mã Adobe Symbol` (`U+F06C`=λ, `U+F044`=Δ, `U+F071`=θ); bảng chuẩn Hy Lạp, toán tử trong `kb_vnmath.py`; ký tự chưa có bảng để `⟦symbol:XX⟧` (ví dụ `⟦symbol:ED⟧⟦symbol:EF⟧` là mảnh ngoặc nhọn hệ phương trình C trang 17). Wingdings: `U+F0E0`→`→`, `U+F0A7`→`▪`.
4. **Phát hiện mã chữ Việt cũ tự động.** `kb_triage.py profile` gắn `LEGACY_VN` khi tên font khớp `VNI*`, `VnTime*`, `.Vn*`; giải mã theo **từng span** rồi ghép (C trang 69: `Đồng` = `Ñ` của `VNI-Times-Bold` + `ång` của `VnTimeBold`); bộ phát hiện phụ: tỷ lệ âm tiết tiếng Việt hợp lệ trước/sau.
   - **VNI** bảng tất định, kiểm 14 trang B: tỷ lệ âm tiết hợp lệ 0,40–0,62 → 0,71–0,99 (trang 1: 0,538→0,984; trang 14: 0,622→0,990); trang thấp (10: 0,705; 11: 0,769; 6: 0,824; 5: 0,868) do ký hiệu/viết tắt (`ab`, `ms`, `mg`, `cos`, `kg`…), không phải lỗi giải mã; lỗi còn lại chỉ 2 lỗi chính tả nguồn `vậtt`, `lòxo`. Lần đầu sai ở dấu mũ kèm thanh (`luaät`, `khoái`) → tỷ lệ sau chỉ 0,64–0,88; đã sửa.
   - **TCVN3** chưa có bảng đầy đủ; chỉ 5 ô đã xác nhận (`Ê`→ấ, `¹`→ạ, `å`→ồ, `Ï`→ẽ, `«`→ô — đủ `Chất`, `Bạc`, `ồng`, `Kẽm`, `Nhôm`); ký tự khác ra `⟦tcvn3:X⟧` rồi qua `kb fontmap calibrate`, không đoán.

### 10.3 Loại B — bài tập VNI/TCVN3 (14 trang)

**Công thức phân số theo hình học:** thanh ngang + span tử trên + mẫu dưới; `kb_vnmath.py frac` lấy hàng chữ gần thanh nhất, chỉ nhận chỉ số trên/dưới kề sát chữ trong hàng. Kết quả thật:

| Trang | Kết quả dựng |
|---|---|
| 1 | `a=\frac{v_{1}−v_{o}}{t}=\frac{15−25}{10}=−1m/s^{2}` |
| 1 | `s =\frac{v^{2}_{t}−v^{2}_{0}}{2a}=\frac{0−25^{2}}{2.(−1)}= 312,5 m` |
| 2 | `\frac{0,2.(−25)}{0,1}=50 m/s^{2}` |
| 11 | `μ=\frac{−100−200(−0,74)}{200.10}=0,024` |

Đối chiếu mắt 13 hàng ở trang 1, 2, 3, 6, 9, 11: **11 hàng đúng**; 2 hàng sai: trang 6 (`10^{−}_{2}`: số mũ âm bị tách làm hai) và trang 9 (`m/s^2` thành `ms_{2}`: dấu phân số chéo đơn vị mất); trang 10 sai nhiều (căn bậc hai vẽ bằng đường chỉ còn `\frac{2}{2}`, thanh ngang hình vẽ bị nhận nhầm phân số). Đây là mẫu nhỏ đọc bằng mắt, không phải độ chính xác đo được.

- **Lớp lỗi đẩy vision (S4/S6):** căn bậc hai, dấu chéo `m/s` dạng chữ chồng, số mũ tách rời, ngoặc nhọn, thanh ngang thuộc hình vẽ (phân số giả). Tín hiệu: đường vẽ trong dải công thức không phải thanh ngang đơn, ký tự `⟦…⟧`, hoặc hàng không khớp V3/V8.
- **Chưa kiểm chứng:** mũ vectơ từ MT Extra (code gắn `\vec{}` vào chữ ngay dưới ký tự dấu nhưng chưa đối chiếu ảnh).
- **Hình & cấu trúc:** hình vector kèm caption `Hình 2.9`, `Hình 2.9a/b/c`; áp S5 theo caption `Hình x.y`; nhãn chữ trong hình giữ alt-text. Chunk theo **Bài**: mỗi `Bài n` là 1 chunk gồm đề, tóm tắt, lời giải, đáp số, hình; tiêu đề `Bài 4` lặp nhiều lần → định danh `(chủ đề, số trang, Bài n)`.
- **Errata nguồn (ghi `errata`, không sửa im lặng), V8 bắt được:**
  1. Trang 9 đề cho μ = 0,15 trên AB/BC, lời giải trang 10 dùng μ = 0,4 (`a_BC = −0,4·10·√2/2 + 10·√2/2 = 3√2`). Tính lại: μ=0,4 → `a_BC=4,243 m/s²`, `v_C=18,57 m/s`, `μ_CD=0,0243` (khớp lời giải); μ=0,15 → `a_BC=6,010 m/s²`, `v_C=19,87 m/s`, `μ_CD=0,0295`. Đáp số trang 10–11 khớp đề khác đề in.
  2. Trang 6: `k = mg/Δl = 0,3.10/3.10⁻² = 100 N/m` không khớp đề (`m=0,5 kg`, `Δl=5 cm` → `0,5.10/5.10⁻²`); kết quả 100 N/m vẫn đúng, chỉ số hiển thị sai.
  3. Hai lỗi chính tả: `vậtt`, `lòxo`.
- **Kiểm chứng OCR tiếng Việt:** cần `vie.traineddata` (đã có trong `tools/tesseract/tessdata/vie.traineddata`); V3 B sau giải mã: trang 1/3/6/10 khớp từ 98,3/92,9/85,7/85,4%, khớp số 51,4/60,0/61,1/51,2% → khớp số thấp ngay cả trang dựng đúng, ngưỡng 90% của Serway báo giả gần hết; phải hiệu chỉnh riêng lớp B.
- **Nhãn chuẩn B:** `LEGACY_VN` → giải mã (S3a) → sắp ký tự + khoảng trắng → Symbol/MT Extra → dựng phân số (S4) → phần dư lên vision.

### 10.4 Loại C — slide quang lượng tử (91 trang)

- **Chữ Unicode** gần như dùng thẳng, nhưng phải dựng khoảng trắng theo hình học (10.2).
- **Ảnh chứa chữ trong pixel:** trang 31 biểu đồ phổ 840×575; trang 36/61 ảnh 1788×837 / 1672×837; trang 87 sơ đồ pin mặt trời; trang 91; chữ không có trong text layer, không tìm được nếu không xử lý. Cách làm: OCR `vie+eng` cục bộ (miễn phí), vision cho ảnh OCR kém, **sinh ghi chú lazy** khi chunk chứa ảnh được truy xuất; trang `IMAGE_ONLY` có hàng đợi riêng.
- **Công thức:** phân số và chỉ số kiểu `e_{λ}^{vatden}` (trang 17) dựng bằng `frac` của B; trang 17 đúng 3 phân số đầu, hệ phương trình ngoặc nhọn ra `⟦symbol:ED⟧⟦symbol:EF⟧` → gắn cờ (đúng thiết kế không đoán).
- **Bảng trang 69:** lưới vẽ bằng đường kẻ, ô chữ lẫn TCVN3 + VNI; giải mã từng span ra `Chất | Bạc | Đ | ồng | Kẽm | Nhôm | Canxi | Natri | Kali` và số `0,26 … 0,55`; hai mảnh `Đ` + `ồng` ở hai span khác font cần bước **ghép span sát nhau cùng hàng** trước khi xuất (chưa làm).
- **Thứ tự đọc slide:** tiêu đề (cỡ lớn nhất, trên), khối chữ, chú thích mũi tên; sắp theo hình học; mỗi slide là đơn vị chunk; slide kế tiếp cùng tiêu đề có thể gộp.
- **Chưa làm với C (đến trước chiến dịch):** chưa chạy V3 trên bài giảng; chưa thử OCR ảnh; chưa dựng bảng; chưa thử chunk; mới đo text/ký hiệu/font/khoảng trắng. P5 làm toàn bộ.

### 10.5 Thứ tự thực hiện và mốc theo loại (lịch sử v2)

Thứ tự gốc: **A → B → C**, C chỉ bắt đầu khi B đạt cổng 10.6. Trong chiến dịch one-pass, P5 xử lý B, C, D, F theo lô có kiểm soát (D nhỏ có thể xen trước), nhưng vẫn áp đủ cổng từng loại.

| Mốc | Loại | Thời lượng gợi ý | Nội dung |
|---|---|---|---|
| M0–M4 | A | như §12 | Serway từ khung repo đến truy xuất |
| MB1 | B | 1–2 ngày | Nhận diện `LEGACY_VN`, giải mã VNI, Symbol/MT Extra/Wingdings, sắp ký tự + khoảng trắng; chạy `kb_vnmath.py decode|text` cả 14 trang |
| MB2 | B | 2–3 ngày | Dựng phân số, chỉ số, vectơ; vision cho căn bậc hai, dấu chéo, ngoặc nhọn; hình vector theo `Hình x.y`; chunk theo `Bài n` |
| MB3 | B | 1–2 ngày | V3 với `vie`, V8 kiểm số học, duyệt 100% 14 trang, lập errata nguồn |
| MC1 | C | 1 ngày | Văn bản Unicode, khoảng trắng hình học, Hy Lạp/Wingdings, slide thành đơn vị, tiêu đề slide |
| MC2 | C | 2–3 ngày | OCR ảnh có chữ, trang `IMAGE_ONLY`, dựng bảng, ghép span đa font, ngoặc nhọn qua vision |
| MC3 | C | 1–2 ngày | Hiệu chỉnh TCVN3, chunk theo slide, V3–V7, duyệt |
| MD1 | D | 1–2 ngày | Phân loại font theo tỷ trọng, hai cột, phân số kèm cổng vision, chữ trong biểu đồ vào sidecar hình, đối chiếu tóm tắt với thân bài |
| MD2 | D | 1 ngày | DOI làm định danh, nối trích dẫn `[n]` với danh mục tài liệu tham khảo |
| ME1 | E | 2–3 ngày | Heading đánh số (`7.2.3.`), số trang in, chỉ số hóa học theo hình học, bảng tuần hoàn |
| ME2 | E | 2–3 ngày | Ảnh cấu trúc Lewis/phổ (vision lazy), phương trình hóa học, chunk theo mục / ví dụ / bài tập |
| MF1 | F | 1–2 ngày | `kb_triage.py scan` thành S2b (OCR cục bộ có độ tin cậy, chạy tiếp được), phân loại in / viết tay / trống, `printed_page`, heading regex trên dòng OCR |
| MF2 | F | 1–2 ngày | Vision cho trang viết tay (khoảng 18 request), duyệt tay 100% các trang đó, chunk theo mục, tách `source_kind: book` khỏi `source_kind: handwritten_note` |

Hạn mức: B và C nhỏ (14 và 91 trang) nên **không cần vision cho văn bản**; vision chỉ cho lớp lỗi công thức và ảnh khó; số thật đo ở MB2/MC2 (P5).

### 10.6 Cổng “xong” loại B (điều kiện mở C) và C

**B:**
1. Đủ 14/14 trang; mọi `Bài n` có đề, lời giải, đáp số (nếu có), hình (V1).
2. 0 ký tự `⟦…⟧` chưa ánh xạ trong văn bản đã phát hành.
3. Văn xuôi: tỷ lệ âm tiết hợp lệ ≥ 0,95 trên trang không dày công thức; từ không hợp lệ còn lại chỉ là ký hiệu, viết tắt hoặc lỗi chính tả nguồn đã liệt kê.
4. Mọi hàng công thức `verified` hoặc `errata`; `flagged = 0`.
5. Tài liệu ≤ 20 trang: **duyệt 100% trang** đối chiếu ảnh gốc (V7 chỉ dùng cho tài liệu lớn).
6. Danh sách errata nguồn đã ghi (hiện 3 mục ở 10.3).
7. Ngưỡng V3 riêng lớp B đã hiệu chỉnh trên golden B.

**C:** 91/91 slide có mặt; mọi ảnh có ghi chú hoặc nhãn “không có chữ”; bảng trang 69 đúng 100% so ảnh; `flagged = 0`; V3 và duyệt theo mục 9.2 (91 trang dùng lấy mẫu V7 với tỷ lệ cao hơn; ảnh có chữ + bảng + công thức hệ phương trình phải duyệt).

### 10.7 Giới hạn trung thực của phần A–C

- `kb_vnmath.py` là bản thử đã chạy được, **chưa** là module sản xuất đầy đủ: chưa có test, chưa dựng bảng, chưa ghép span đa font, chưa xử lý căn bậc hai/dấu chéo/ngoặc nhọn (P2 port + test).
- Các tỷ lệ đúng/sai ở 10.3 là mẫu nhỏ đối chiếu mắt, không phải CER đo được.
- Bảng TCVN3 mới 5 ô; VNI kiểm 14 trang B, chưa kiểm văn bản VNI khác.
- Mũ vectơ MT Extra, OCR ảnh C, V3 C chưa kiểm.
- Ngưỡng khoảng trắng 0,18 và V3 là khởi điểm, chưa hiệu chỉnh.

### 10.8 Loại D (2 bài báo) và E (Hóa đại cương) — 12 phát hiện

Nguồn: D1 `1__SPB-501-Dinh_Van_Phuc__1-7_.pdf` (7 tr, Tạp chí Xúc tác và Hấp phụ VN), D2 `4972-BÃ_i_bÃ_o-14215-1-10-20230623.pdf` (8 tr, Tạp chí Khoa học Trường ĐH Cần Thơ), E `HOÁ_ĐC_1_GIÁO_TRÌNH.pdf` (203 tr). Word 365 → PDF (D, 2 cột, A4, 668 KB/461 KB); E: Word → “Microsoft: Print To PDF” (2020), letter, 8,1 MB. D không outline; E không outline nhưng có số mục `3.1.1.1.`, `5.4.5.1.`, `7.2.3.`, `9.4.`. D font `SegoeUI-Light`, `CambriaMath`, `TimesNewRoman`, `SymbolMT`, `Arial`, Unicode chuẩn, 0 trang mã cũ; E 12 font đổi tên `CIDFont+F1…F12`, Unicode chuẩn, 0 trang mã cũ. Công thức D: Word Equation (Cambria Math), chữ toán nghiêng Unicode (`𝑞𝑒`), phân số kẻ ngang; E: công thức dòng có chỉ số, bảng tuần hoàn vector (trang 61: 1257 lệnh vẽ), phương trình hóa học. Hình D 5 và 4 ảnh ≥ 100 px, biểu đồ vector tối đa 67/40 lệnh vẽ/trang; E 238 ảnh ≥ 100 px (cấu trúc Lewis, phổ, ảnh chụp), 27 mảnh nhỏ. Phân loại trang D1: FIGURE 5, MATH 2; D2: TEXT 6, FIGURE 2; E: FIGURE 73, MATH+FIGURE 71, TEXT 40, MATH 18, BLANK 1.

1. **Phân loại font theo tên hỏng trên 2/3 file mới.** E: 0 font khớp danh sách tên → toàn bộ 203 trang bị gắn “có toán” (144 MATH+FIGURE, 58 MATH). D1: `SegoeUI-Light` không có trong danh sách nên 22.080 ký tự thân bài bị đếm là ký hiệu. Sửa trong `kb_triage.py` (`ensure_roles`): nếu font khớp tên < 80% ký tự thì chuyển sang quy tắc tỷ trọng (font ≥ 1% ký tự là font thân, phần đuôi là ứng viên ký hiệu). Hồi quy Serway vẫn 283 cặp/115 cặp phủ 99%. Hạn chế: font ít dùng (`TimesNewRoman`, `Arial` 55/33 ký tự ở D1) bị đẩy vào ứng viên; chỉ coi là cần bảng khi mã hóa `Custom`/không chuẩn, không mặc định là ký hiệu.
2. **Tín hiệu `ToUnicode` không đủ tin font.** `WWDOC01` có ToUnicode=yes nhưng vẫn sai; font `WinAnsi, uni=no` ở bài báo bình thường. Tín hiệu rủi ro tốt hơn: mã hóa `Custom` (Type 1) + font đuôi tỷ trọng; mã Việt cũ phát hiện thêm bằng tên (`VNI`, `VnTime`) + tỷ lệ âm tiết.
3. **Chữ toán Word dùng khối `U+1D400–U+1D7FF`.** `fold_math_alnum` đổi riêng khối này về chữ thường, không NFKC toàn chuỗi (NFKC làm mất `m²` → `m2`). Kết quả: `q_{e}=\frac{C_{o}− C_{e}}{m}× V` (D1 công thức 1) và `X (%) =\frac{m_{1}−m_{2}}{m_{1}}× 100` (D2 công thức 1) đều đúng.
4. **Hai cột làm công thức dính chữ lân cận.** Lần đầu ghép cả dòng văn xuôi cột bên cạnh vào công thức (`liệu than sinh học từ JA được tính theo công thức (1) và q_{e}=…`). Sửa: chỉ lấy dải liên tục theo x (tách ở khoảng trống > 1,3 × cỡ chữ) và nhận số hiệu `(n)` căn lề phải làm nhãn. Cổng chất lượng: tử/mẫu có từ ≥ 4 chữ cái, hoặc dấu gạch chéo Unicode `⁄` (phân số lồng trong số mũ) → `⟦NEEDS_VISION⟧` kèm bản dựng thử thay vì LaTeX sai.
5. **Số hàng phân số tự dựng/chuyển vision (mọi tài liệu có phân số):** B 34 → 30/4; C 25 → 17/8; D1 13 → 3/10; D2 6 → 3/3. “Tự dựng” không có nghĩa đúng: đối chiếu mắt D1 trang 2–3, D2 trang 3–4: 5 hàng tự dựng đúng cấu trúc (D1 công thức (1),(7); D2 (1),(2),(4)); D1 (3),(5) (chỉ số trên/dưới chồng nhau, phân số lồng trong số mũ `C_e^{1/n_s}`) và D2 (5) (tử lẫn văn xuôi) chuyển vision đúng chỗ. Phần còn lại của 13 và 6 hàng (kể cả thanh ngang bảng/trục) chưa soi từng hàng; 4 hàng B chuyển vision chưa đối chiếu danh sách sai đã biết (trang 6, 9, 10).
6. **Chữ trong biểu đồ lẫn vào thân bài.** D2: 8 khối chữ (trang 4), 25 (trang 5), 26 (trang 6) nằm trọn cụm hình vẽ, phần lớn nhãn trục/chú giải → quy tắc S5: chuyển vào sidecar hình (`chart_text`), không đưa vào thân bài.
7. **Chỉ số hóa học bị dẹt trong text layer.** Bảng tuần hoàn E trang 61: `2s22p1` thay vì 2s²2p¹; hình học khôi phục mũ (`3s^{1}`, `3s^{2}`) nhưng gom theo ô bảng còn lệch (`^{2}3p^{1}`) — chưa sạch, cần dựng bảng theo đường kẻ trước.
8. **Số trang in nằm ở đầu trang.** E: trang PDF 24 in số `22`, PDF 5 in `3` → lưu `printed_page` riêng khỏi `pdf_page` (mới kiểm 2 trang).
9. **Định danh không dùng tên file.** Tên D2 hỏng mã hóa không khôi phục được (thử giải ngược ra `�`). Dùng DOI trích trang 1: D1 `10.51316/jca.2023.001`, D2 `10.22144/ctu.jvn.2023.124`; không có DOI thì băm nội dung. Metadata `Title` không đáng tin (D1 ghi chính DOI, D2 trống).
10. **Kiểm tra nhất quán nội bộ phải so cặp (đối tượng, giá trị).** D2 (vỏ sầu riêng/vỏ mít): tóm tắt nói sầu riêng ẩm 85%, mít 81,7%, hiệu suất than 39% và 39,7%; thân bài nói mít 85% / sầu riêng 81% và sầu riêng 39,7% / mít 39% (đảo ngược). Kiểm “số trong tóm tắt không có trong thân” chỉ bắt `81,7` và `53,4`, **không bắt đảo** vì số có ở cả hai nơi. Thêm câu dẫn “Độ ẩm … Hình 2” trong khi biểu đồ độ ẩm là Hình 3.
11. **Nghi vấn lỗi nguồn D1 (ghi `errata` nghi vấn, không sửa):** công thức (2) in `H (%) = (C₀ − Cₑ)/m × 100` (chia khối lượng chất hấp phụ, đơn vị không phải %; dạng thường dùng chia cho C₀); văn bản định nghĩa `n_F` trong (0, 1) nhưng báo cáo 2,19 và “n từ 1 đến 10”; Bảng 1 ghi `β` của Dubinin–Radushkevich theo mol²/J² trong khi `E = 1/√(2β) = 2,84 ≈ 2,85 kJ/mol` chỉ khớp nếu β theo mol²/kJ². Cần tác giả/người đọc xác nhận.
12. **Nội dung do giao diện chat trích sẵn có thể chứa bản sao thừa.** D1 Bảng 1 xuất hiện hai lần (một bản dấu phẩy thập phân, một bản dấu chấm); trích bằng PyMuPDF chỉ một bản → pipeline phải dùng lượt trích riêng của mình, không dùng văn bản nền tảng cung cấp.

**Chưa kiểm thử (đến trước chiến dịch):** thứ tự đọc hai cột, phương trình hóa học và chỉ số `H₂O` trong E, ảnh cấu trúc Lewis/phổ, dựng bảng, chunk, và mọi request vision cho D/E; công thức đã thử chỉ mẫu nhỏ. V3 D/E: xem bảng §5.3 (9/12 trang bị cờ theo ngưỡng Serway dù văn bản khớp ảnh khi soi).

### 10.9 Thay đổi rút ra cho lõi pipeline (v2 §10.9 — trạng thái cài đặt)

1. S2: phân loại font theo tên, tự chuyển sang tỷ trọng khi tên không khớp (`kb_triage.py`) — **đã cài trong script, cần đồng bộ vào `src/kb`**.
2. S3: đổi khối ký tự toán Unicode về chữ thường (`kb_vnmath.py`, `fold_math_alnum`) — **đã cài trong script/legacy, kiểm trong `textmath`**.
3. S4: công thức chỉ lấy dải liên tục theo x, số hiệu căn lề phải, cổng chất lượng sang vision — **đã cài; xác nhận trên D/E**.
4. S5: chữ trong cụm hình vào sidecar hình (`chart_text`) — **CHƯA cài** (mới đo số khối chữ D2).
5. S1: định danh DOI/hash nội dung, tách `printed_page` khỏi `pdf_page` — **CHƯA cài**.
6. V8 mở rộng: so cặp (đối tượng, giá trị) tóm tắt–thân bài, kiểm đơn vị/thứ nguyên công thức — **CHƯA cài**.

### 10.10 Loại F — CNXHKH.pdf: sách chụp điện thoại + ghi chú viết tay (293 trang)

**Hồ sơ:** 293 trang A4, 32,9 MB, `iOS Version 27.3 Quartz PDFContext` ngày 10/11/2026, không outline, không tag. 273 trang là một ảnh JPEG duy nhất ~738×1283 px (73–110 ppi); 19 trang không ảnh mà chứa nét vẽ vector (ví dụ trang 133: 233 nét, trang 286: 302 nét cùng 46 vùng tô); trang 1 là giấy kẻ dòng vẽ vector. Nội dung: giáo trình in *Chủ nghĩa xã hội khoa học* (Bộ GD&ĐT, NXB Chính trị quốc gia Sự thật, 2021) xen trang giấy kẻ dòng trống và **ghi chú viết tay**.

**OCR `tesseract` `vie.traineddata` (`kb_triage.py scan --psm 6`, 293/293 trang; file `data/ocr/F_CNXHKH.scan_all293.jsonl`):**

| Loại trang (theo conf + tỷ lệ âm tiết `syl`) | Số trang | Số đo |
|---|---:|---|
| `PRINTED` (conf ≥ 80, syl ≥ 0,85) | 272 | TB 303 từ/trang, conf 95,5, syl 0,988 |
| `PRINTED_LOW` | 1 (trang 5: danh sách Hội đồng biên soạn) | conf 92,6 nhưng syl 0,722 do tên riêng |
| `HANDWRITTEN_OR_HARD` (133–135, 137–138, 149–150, 169, 284–293) | 18 | conf 34,4; syl 0,549; ~39 “từ” rác/trang |
| `BLANK_OR_COVER` (trang 1, 171) | 2 | dưới 5 từ |

Thời gian: ~9 phút trên 1 lõi CPU (~1,7–1,9 s/trang); lần đầu gom 293 trang một lệnh bị cắt ở 300 s nên chia 3 đợt ghi dần; bài học: mỗi trang là việc độc lập, ghi xong từng trang, chạy lại không làm lại (đã cài trong `scan`).

**Phát hiện:**

1. **Trang viết tay là nét vẽ vector, phát hiện miễn phí.** Cả 18 trang `HANDWRITTEN_OR_HARD` nằm trong 19 trang `kb_triage.py profile` gắn `FIGURE` (không ảnh, hàng trăm nét); trang thứ 19 (trang 171) gần trống → bộ phát hiện bắt 18/18, báo nhầm 1 trang trống, chưa cần OCR.
2. **Text layer trang viết tay là chữ iOS nhận dạng từ nét, không dùng được.** Trang 133: `- Ban ch la | nhan dan | sai +ni`; trang 286: `Co so | ... | giai pl` — mất dấu, lẫn ký tự rác; tesseract cũng đọc rác (conf 28–32). Hướng: render trang, vision phiên âm chữ viết tay (~18 request, ~1,8% hạn mức/ngày nếu 1 trang/request), gắn `flagged` mặc định vì độ tin cậy thấp, duyệt tay 100%.
3. **Trang in đọc tốt ở 110 ppi.** Trang 50 đối chiếu ảnh: đoạn “là phạm trù trung tâm, nguyên lý xuất phát của chủ nghĩa xã hội khoa học…” và tiêu đề (`I- QUAN ĐIỂM CƠ BẢN CỦA CHỦ NGHĨA MÁC - LÊNIN…`, `1. Khái niệm và đặc điểm…`, `a) Khái niệm giai cấp công nhân`) khớp. Tỷ lệ âm tiết hợp lệ chỉ cho biết văn bản dạng tiếng Việt, **không chứng minh từng ký tự đúng**; chưa có bản đúng để so; chưa thử phóng to/đổi `--psm` (lần phóng to lỗi cấu hình chưa chạy lại).
4. **Số trang in khác trang PDF.** Trang PDF 50 in số `52` góc dưới (chỉ nhìn 1 trang) → đọc từ OCR, lưu `printed_page`.
5. **Cấu trúc nằm trong chữ, không outline.** Heading mẫu `I-`, `1.`, `a)`; S1 dùng regex trên dòng OCR + 1 request xác nhận (chưa thử).
6. **Một file trộn hai loại nội dung.** Tách trang sách in và ghi chú cá nhân; mỗi chunk mang `source_kind: book` hoặc `source_kind: handwritten_note`; ghi chú viết tay không phải nguồn trích dẫn của sách và độ tin cậy khác hẳn.

**Cổng “xong” F:** 293/293 trang có trạng thái; trang `PRINTED` có conf < 80 hoặc syl < 0,85 được duyệt; **100% trang viết tay được duyệt tay**; bộ phát hiện trang viết tay giữ 18/18; nghiệm thu mẫu V7 cho 272 trang in; `flagged = 0` sau khi có vision + biên bản duyệt. Vision/cloud-all cho 272 trang in: ước tính 35–45 request (8 trang/pack) hoặc dùng OCR local + vision chỉ trang khó; chốt phương án ở P5 dựa trên thử 8 trang thật và ngân sách.

**Chưa kiểm (đến trước chiến dịch):** độ chính xác ký tự OCR, ảnh hưởng phóng to/độ nghiêng, dựng heading, vision viết tay, chunk, truy xuất.

## 11. Trạng thái thi hành, ước lượng hoàn thành và sổ khoảng trống

### 11.1 Đối chiếu lộ trình M0–M6 (kế thừa plan.md §11, cập nhật 2026-12-18)

| Mốc | Nội dung gốc | Trạng thái 2026-12-18 | Bằng chứng đo được | Việc còn lại (phase) |
|---|---|---|---|---|
| **M0** | Khung repo, config, router/ledger/cache/free-gate, OR client, probe, golden, mock test | ✅ **Xong** | 36 lệnh CLI; `pytest` 205 passed/1 skipped; probe Serway 53,4 s, 0 request; gate/ledger/cache có test; `kb doctor` chỉ còn FAIL vì key | P0 xóa key/`API.txt`/`full_repo.txt`, doctor exit 0 |
| **M1** | S1–S3, font map Serway, ghép chương 1–2 | 🟡 **Gần xong** | 4 sách có `book.v1`; Serway 56.774 block/46 chương; VNI/TCVN3, font đổi tên, hình học đã có; trang 458 đúng; trang 68 để cờ phân số | Còn **258 chunk glyph** (Serway 166 + Hóa 92), golden trang 389 `⟦WWDOC03:l⟧`; cặp font/PUA Hóa; P2–P3 |
| **M2** | S4, S5, S6, S8; bench 4 model vision; 30 công thức mẫu | 🟡 **Một phần** | S4/S5/S6/S8 chạy thật; S5 Serway 656/656 ảnh, Hóa 123/124; 1 request vision smoke trang 68 đúng LaTeX (`quota 1/1000`); A7/B8 mới kiểm fixture | **Chưa bench vision thật**; **chưa có 30 công thức người duyệt**; chưa chốt allowlist; chưa đo A7/B8 trên payload thật; `chart_text`, `printed_page`, cặp (đối tượng, giá trị) chưa cài — P1, P2, P3 |
| **M3** | Serway full, release từng chương, duyệt flagged, audit | 🟡 **Một phần** | Serway 1.622 trang/46 chương/2.130 chunk; 4 sách trong catalog; `missing_pages=0`; `verify` 0 lỗi; chunk migration khớp 100% | **0 chương `verified`**; chưa có `review.v1.json`; 3 sách không outline gộp `ch00`; Serway 44/46 chương flagged (glyph + thiếu review); Hóa 2 chunk quá trần token; P2–P4 |
| **M4** | C0–C4 chunk/index/search, 30 câu hỏi recall | 🟡 **Một phần** | 4 sách: 2.435 chunk, 780 hình, FTS5 `has_index=true`; recall tự giám sát 90–100%; MRR 0,804–1,000; formula check cấu trúc 0–90% | **Chưa có 30 câu hỏi vàng Anh/Việt của người**; recall tự giám sát không phải chất lượng tuyệt đối; chưa đo rerank; embedding tắt; P6 |
| **M5** | Office/EPUB/PPTX, OCR scan tiếng Việt, 7 tài liệu A–F | 🟡 **Một phần** | Importer DOCX/PPTX/EPUB/MD/TXT + batch resume + OCR portable có test; xử lý 4 PDF thật (A, E, G, H); F_CNXHKH đã OCR 293 trang (`data/ocr/F_CNXHKH.scan_all293.jsonl`) và profile sẵn | Trong bộ 7 lớp A–F mới xong **A, E = 2/7** (G, H là 2 PDF bổ sung ngoài bộ A–F). Thiếu **B (14 tr), C (91 slide), D1 (7 tr), D2 (8 tr), F (293 tr)** trong `library/`; B/C/D/F chưa qua pipeline/release — P5 |
| **M6** | C5 bản đồ phân cấp, CLAUDE.md, chương mới từ ≥ 2 nguồn | 🟡 **Một phần** | `kb summarize --offline` extractive đã chạy 4 sách; `kb compose --offline` tạo demo 8 chunk/8 trích dẫn rồi đã dọn; `catalog.json` + `library/CLAUDE.md` có | **Chưa tóm tắt phân cấp bằng cloud**; **chưa lưu chương tổng hợp thật ≥ 2 nguồn trong `library/`**; chưa kiểm chứng citation bằng người — P6 |

### 11.2 Các ảnh chụp đánh giá lịch sử (giữ nguyên để truy vết)

- **2026-12-13:** ước lượng theo trọng số M0 5%, M1 15%, M2 15%, M3 10%, M4 15%, M5 25%, M6 15% ⇒ **~55%** (M0 100%, M1 90%, M2 45%, M3 85%, M4 80%, M5 25%, M6 20%). Ghi chú lúc đó: đường PDF text layer dùng được ~85–90%; đường scan/Office ~20–30%.
- **2026-12-14c:** đánh giá lại theo artifact thật ⇒ **~77%** theo trọng số; **code/feature ~92%**, **mức đáp ứng tiêu chí nghiệm thu ~70%**. Các bảng “100%” trước đó chỉ có nghĩa “đã có code”, không phải đã nghiệm thu.
- **2026-12-16 → 2026-12-17:** sửa A1–A8/B/C (release v2, `_split_long`, router thật, `reserve_slot`, bỏ `API.txt`, Omml, MIME/cache ảnh, chunk migration, WebUI, dashboard, source review). Tests 169 → 179 → 191 → **205 passed, 1 skipped** (skip symlink do môi trường Windows).
- **2026-12-18 (master này):** code/feature vẫn ~92%; sau khi trừ các bằng chứng chất lượng còn thiếu (bench vision, 30 công thức, 0 glyph, release/review, 5 tài liệu A–F, câu hỏi vàng, cloud summary/compose, kill/resume, key) **mức đáp ứng nghiệm thu thực tế ~70–80%**. Không tuyên bố hoàn thành cho đến khi qua P8.

### 11.3 Sổ khoảng trống (gap register) — mỗi khoảng trống có phase đóng và bằng chứng

| ID | Khoảng trống | Bằng chứng hiện trạng | Đóng ở | Bằng chứng hoàn thành |
|---|---|---|---|---|
| **G1** | Lộ khóa & `API.txt` | `API.txt` tồn tại → `kb doctor` FAIL `secrets:key_files`; **`full_repo.txt` untracked 16,2 MB (không nằm trong `.gitignore`) chứa 1 chuỗi khóa thật ở dòng 419**; `API.txt`/`full_repo.txt` chưa từng được git track, `git grep` 0 match | **P0** | Khóa cũ được thu hồi; xóa `API.txt` + `full_repo.txt`; thêm `full_repo.txt` vào `.gitignore`; quét cây + lịch sử sạch; `kb doctor --offline --json` exit 0 |
| **G2** | Chưa bench vision thật/allowlist | 1 request smoke khác; dashboard `quota_used=0`; A7/B8 mới kiểm bằng fixture/ảnh tổng hợp | **P1** | Bảng bench thật ≥ 3 ứng viên trên 12 crop golden + crop scan; allowlist trong `providers.yaml`; log A7 header thật + B8 ảnh JPEG thật |
| **G3** | 30 công thức chưa người duyệt | Chỉ có kiểm cấu trúc LaTeX (27/30 Serway, 13/30 Hóa…), không chứng minh đúng ký hiệu/chỉ số | **P1** | `data/bench/formula_review_30.*`: 30 mẫu có seed, ảnh crop + LaTeX, người duyệt; ≥ 95% đúng; 0 lệch số không cờ; lỗi thành test golden |
| **G4** | 258 chunk còn glyph + golden 389 + 2 chunk Hóa quá trần | `unresolved_glyph`: Serway 166, Hóa 92; trang 389 `⟦WWDOC03:l⟧`; Hóa `over_max_tokens=2` | **P3** | 0 chunk `⟦…⟧`; 0 `over_max_tokens`; font map có duyệt người; golden 12 trang sạch glyph; chunk migration khớp |
| **G5** | 0 chương `verified`, thiếu `review.v1.json` | 4 `release.v2.json`: `verified=0`; `review_missing`; chỉ 3 `doc_class`, review cấp sách áp mọi chương | **P2, P4** | `review.v1.json` schema v2 theo chương + bằng chứng V7; 100% chương trong phạm vi `verified`/`errata`; `flagged=0`; `audit` báo RELEASE-READY |
| **G6** | Chưa tách chương thật cho sách không outline | Hóa/Động học/KTCT gộp `ch00` (`no_outline`, `synthetic_chapter`); KTCT 283/284 trang bị `FIGURE` do ảnh full-page + text layer | **P2** | Hóa/KTCT/Động học có chương thật từ heading/outline sửa page_map (tối đa 1 request xác nhận/sách nếu cần); trang KTCT phân loại lại; chunk migration lưu trước khi thay |
| **G7** | M5 thiếu 5 tài liệu A–F | B, C, D1, D2, F chưa có trong library; F mới có profile + OCR jsonl; C profile 91 trang; B/D profile sẵn | **P5** | 7/7 lớp A–F có `library/<môn>/<sách>` + release + chunks + index; cổng từng lớp §10 đạt; catalog + dashboard cập nhật |
| **G8** | Chưa có bộ 30 câu hỏi vàng/rerank | `eval.json`/recall.json là self-supervised; chưa đo rerank; embedding off | **P6** | `data/bench/golden_questions.json` 30 câu EN/VI có đáp án chunk; recall@8 ≥ 85% hoặc phân tích lỗi; báo cáo trước/sau rerank; quyết định embedding có căn cứ |
| **G9** | Chưa tóm tắt cloud & chương tổng hợp thật | Chỉ extractive offline; demo compose đã dọn | **P6** | `summary_section.v1` chạy cloud có cache, `ch*/index.md`/`book/index.md`; 1 chương mới ≥ 2 nguồn lưu trong library với 100% đoạn có `chunk_id` kiểm chứng |
| **G10** | Chưa diễn tập kill/resume & báo cáo request theo stage | Mới có test mock/resume batch; chưa kill giữa vision thật; chưa có bảng request/ngày/sách/stage | **P2, P7** | `run_summary.v1.json` + `_qa/requests.md` theo sách/stage/ngày; log kill/resume 0 request lặp; quota stop sạch; runtime limit thật ghi lại |
| **G11** | C4 còn 10 mục một phần/thiếu | Chưa có `printed_page`, `source_kind` viết tay, kiểm cặp (đối tượng, giá trị), DOI/hash, `chart_text`, chỉ số hóa học/bảng, thứ tự 2 cột + ghép span đa font, ngưỡng V3 theo lớp, schema figure/qa/vision_page, tham chiếu sidecar | **P2, P5** | Từng mục có code + test; áp dụng thật trên D/E/F/C; đo lại |
| **G12** | Errata & lỗi nguồn chưa ghi nhận | `errata=0` trên mọi sách; 3 errata nguồn loại B và 3 nghi vấn D1 mới ở dạng ghi chú plan | **P4, P5** | `errata` được người duyệt xác nhận, ghi trong release + corrections + báo cáo chương; không sửa im lặng |
| **G13** | Chất lượng hình/caption & chunk nhỏ | Serway 940 trang có cờ; Hóa 124 caption/123 ảnh; Động học 27 hình không caption → 0 ảnh, 4–5 chunk flagged; KTCT 0 hình; Serway 8 example/3 problem chunks; Hóa 2 over-max | **P2–P4** | Caption/hình xử lý theo chính sách có cờ rõ; 0 hình mồ côi không giải thích; chunk ví dụ/bài tập đúng đơn vị; 0 over-max |
| **G14** | Vận hành repo/bàn giao | Chỉ 3 commit; `full_repo.txt` rác; snapshot 2026-12-14 cũ; 11 điểm test chưa phủ; 1 test skip symlink | **P0, P8** | Repo sạch; snapshot mới có manifest + test tái lập; source_review/dashboard mới; skip được ghi rõ lý do môi trường |
| **G15** | Office importer mới kiểm fixture | `data/samples/demo-bai-giang.docx`, test DOCX/PPTX/EPUB có, chưa có tài liệu Office thật nào trong `library/` | **P5** | Ít nhất 1 tài liệu Office thật (demo hoặc người dùng cung cấp) qua `kb import`/`batch` + release + chunk + index, hoặc ghi rõ giới hạn nếu chưa có nguồn |
| **G16** | Giao diện duyệt V6 chưa đủ 2 cột | `kb review` liệt kê; WebUI có `/review`; chưa có bằng chứng HTML 2 cột ảnh gốc | MD + KaTeX, phím chấp nhận/sửa/errata | **P2, P4** | Công cụ duyệt sinh contact sheet/HTML 2 cột cho mẫu V6/V7, lưu biên bản + corrections YAML; chạy lại pipeline không mất sửa tay |
| **G17** | Xung đột/nợ tài liệu | `full_repo.txt` chứa bản dump; plan-dir có 4 plan việc khác; `plan.md` dự án chưa được thay bằng master này cho tới khi Build | **P0** | Build copy master vào gốc package, lưu bản cũ `docs/plans/plan-2026-12-17.md`, giữ nguyên `PLAN_pdf2md_md2chunk_v2.md` và cloud plan backup |
| **G18** | Mã thoát CLI chưa thống nhất | `cli.py` dùng 2/3/4/130 cho lỗi toàn cục; `structure/text` trả 4, `release/qa/verify` trả 3 như cảnh báo; WebUI phải suy luận `warned` từ log | **P2** | Quy ước mã thoát + JSON `ok/warnings` thống nhất; WebUI/tests/README cập nhật; caller phân biệt được fatal vs cảnh báo |
| **G19** | Bộ kiểm tra tổng quát hóa 6 tài liệu (v2 §6.3) chưa đủ | Mới có Serway (A), Hóa (E), Động học, KTCT; thiếu/ chưa kiểm: scan VN (F), DOCX VN có bảng, slide (C), tài liệu 1 trang, bài báo tiếng Anh 2 cột, tài liệu ~100 trang nhiều hình (C/E gần đạt) | **P5** | Bảng kiểm 6+1 tài liệu trong §15.5 có artifact thật hoặc fixture rõ ràng; pipeline chỉ gọi “đa năng” khi cả 7 qua |

---

## 12. Lộ trình một lần xong dứt điểm: P0–P8 (kế thừa v2 §7 + plan.md §11)

### 12.1 Quy tắc chiến dịch

1. **Một chiến dịch liên tục P0 → P8, không tái thiết kế.** Không mở thêm module mới nếu module hiện có xử lý được; không đổi cấu trúc đầu ra `library/<môn>/<sách>/chXX.md` + `chunk.v2` trừ khi có migration và test.
2. **Thứ tự cứng:** P0 (an toàn) → P1 (đo) → P2 (vá lõi) → P3 (glyph) → P4 (release 4 sách) → P5 (5 tài liệu A–F) → P6 (tóm tắt/compose/truy xuất) → P7 (diễn tập vận hành) → P8 (nghiệm thu bàn giao). Trong P2–P5, các **lane độc lập** (B, D1/D2, C, F, font Serway, font Hóa) được chạy song song vì không sửa cùng file; P4 của sách nào mở ngay khi sách đó xong.
3. **Mỗi phase có cổng xong đo được**; không sang phase sau khi cổng trước còn đỏ, trừ lane đã nêu. Quá hạn: cắt việc ít ưu tiên (mô tả hình lazy, tóm tắt sách phụ), **không hạ chuẩn A+B+C**.
4. **Mọi lỗi mới → test golden trước, sửa sau.** Mọi thay đổi schema → tăng version + migration. Mọi re-chunk → lưu `chunk_id_migration.json` trước khi ghi đè `chunks.v2.jsonl`.
5. **Người duyệt (Operator/user) là một phần của pipeline:** thu hồi/tạo key, duyệt font map, duyệt 30 công thức, duyệt errata, duyệt V7 theo chương, duyệt 100% trang viết tay F và B/D. Agent Build chuẩn bị mẫu/contact sheet/HTML để người duyệt chỉ cần nhìn và ký.
6. **Ngân sách & an toàn:** chỉ model free qua free-gate, ledger cứng, soft stop 900, reserve 100, hard stop 950, 10 rpm, tối đa 3 đồng thời, reset 00:00 UTC (07:00 GMT+7). `cost > 0` = dừng ngay. Hết quota = dừng sạch, job `pending`, hôm sau tiếp tục.
7. **Bằng chứng lưu trong repo:** mọi kết luận “xong” phải trỏ tới artifact: `release.v2.json`, `review.v1.json`, `data/bench/*`, `run_summary.v1.json`, test, log, dashboard snapshot. Không chấp nhận “đã chạy” không có file.

### 12.2 Ngân sách request và lịch

| Phase | Nội dung ngắn | Request hữu ích | Dự phòng retry | Người duyệt cần |
|---|---|---:|---:|---|
| P0 | An toàn, khóa, repo, doctor | 0 | 0 | Có (thu hồi/tạo key) |
| P1 | Bench vision thật, A7/B8, 30 công thức, V3 theo lớp | 45–70 | 10–15 | Có (duyệt 30 công thức) |
| P2 | Vá lõi C4/V7/release/schema, tách chương | 0–10 | 5 | Có (chốt errata/heading nếu cần) |
| P3 | Font map Serway/Hóa, đóng glyph | 15–35 | 5–10 | Có (duyệt từng ô font) |
| P4 | Release v2 + V6/V7 cho 4 sách hiện có | 0–5 | 0 | **Có, nặng** (mẫu V7) |
| P5 | B, C, D1, D2, F + Office thật | 90–160 | 20–35 | Có (B 14 tr, D 15 tr, C mẫu, F 18 trang viết tay + mẫu in) |
| P6 | Tóm tắt cloud, compose đa nguồn, 30 câu hỏi vàng + rerank | 120–220 | 20–40 | Có (duyệt 30 câu hỏi + chương tổng hợp) |
| P7 | Kill/resume thật, quota stop, báo cáo request | 10–25 | 5 | Không |
| P8 | Nghiệm thu, tái lập, snapshot, bàn giao | 0 | 0 | Có (ký nghiệm thu) |
| **Tổng** |  | **~280–525** | **~65–105** |  |

- **Tổng kế hoạch ~290–670 request** (kể cả biên an toàn) — nằm trong 1 ngày ngân sách 1.000 nhưng trải 2–3 ngày vì phụ thuộc người duyệt và thử nghiệm. Nếu tài khoản chỉ 50 request/ngày: runtime limit tự hạ còn 50, chiến dịch kéo dài thêm 6–9 ngày; không có đường vòng trả phí.
- **Lịch nhanh nhất (giả định hạn mức 1.000/ngày, người duyệt có mặt mỗi ngày):**
  - **Ngày 1:** P0 xong trước 1 giờ; P1 chạy bench + A7/B8; người duyệt 30 công thức; song song chạy S0/S1/S2 local cho B, C, D1, D2 (0 request) và chuẩn bị contact sheet.
  - **Ngày 2:** P2 vá lõi; P3 font Serway/Hóa; bắt đầu P5 cho B và D (nhỏ); người duyệt font + B/D.
  - **Ngày 3:** P3 đóng; P5 C + bắt đầu F (OCR local → thử 8 trang in → chọn OCR+vision chọn lọc hay cloud-all); P4 duyệt Serway/Hóa/KTCT/Động học bắt đầu từ chương đã sạch.
  - **Ngày 4:** hoàn tất P4 4 sách cũ; P5 F trang viết tay + C; P6 tóm tắt Serway chạy nền.
  - **Ngày 5:** P5 xong 5 tài liệu + P4 cho sách mới; P6 compose + 30 câu hỏi + rerank.
  - **Ngày 6:** P7 diễn tập; P8 nghiệm thu/snapshot/bàn giao (có thể trượt 1–2 ngày nếu V7 Serway chưa xong).
- **Nút cổ chai thật:** V7 cho Serway 46 chương × (≥ 30 công thức + 10 hình + 10 đoạn) ≈ **2.300 mục người duyệt**. Công cụ duyệt (HTML 2 cột + contact sheet + phím tắt + seed cố định) phải được dựng ở P2 và người duyệt bắt đầu từ P3, song song các phase khác. Nếu không đủ người duyệt, chỉ các chương có bằng chứng mới được `verified`, phần còn lại `flagged` — khi đó dự án chưa đạt định nghĩa “xong” A+B+C và phải báo cáo trung thực.
- **Mapping với mốc cũ:** P0–P1 = M0 + phần đo của M2; P2–P3 = nợ M1/M2/M3; P4 = M3 + M4 release; P5 = M5 (B/C/D/E/F + Office); P6 = M4 (câu hỏi vàng) + M6; P7–P8 = vận hành/nghiệm thu chưa có trong M0–M6.

### 12.3 P0 — An toàn khóa, làm sạch repo, nền vận hành (0 request)

**Việc làm (theo thứ tự):**
1. **Thu hồi khóa OpenRouter cũ** trên trang quản trị (người dùng thực hiện; không dán khóa vào chat/log). Tạo khóa mới, đặt vào biến `OPENROUTER_API_KEY` (phiên) hoặc `data/.openrouter_key` (ngoài git, quyền hạn chế). Không đọc/ghi/in `API.txt`.
2. **Xóa `API.txt` và `full_repo.txt`** khỏi đĩa. `full_repo.txt` là bản dump 16,2 MB chứa nguyên chuỗi khóa thật ở dòng 419 và chưa bị `.gitignore` chặn — xóa ngay, thêm `full_repo.txt`, `*.dump`, `data/tmp*` vào `.gitignore`.
3. **Quét bí mật toàn bộ:** cây làm việc, `data/logs`, `data/cache`, `library`, `snapshots`, tài liệu; quét lịch sử git (`git grep` mọi commit, `git log -p`) bằng mẫu `sk-or-v1-`, `OPENROUTER_API_KEY=`, khóa riêng; báo **số lượng + đường dòng + tên file, không in giá trị**. Hiện `git grep` trên HEAD = 0 match, `API.txt` và `full_repo.txt` chưa từng được track → không cần rewrite lịch sử trừ khi quét đầy đủ phát hiện thêm.
4. **Chép master plan vào dự án (Build):** lưu bản cũ `plan.md` thành `docs/plans/plan-2026-12-17.md` (hoặc `plans/`), chép master này thành `plan.md` gốc; giữ nguyên `PLAN_pdf2md_md2chunk_v2.md`; ghi chú backup Setup-PC trong plan-dir. Không xóa plan cũ của bất kỳ dự án nào khác.
5. **Kiểm tra môi trường và hạn mức thật:** chạy `kb doctor --offline --json` (phải exit 0), `kb doctor --json`, `kb quota --online` (ledger `/key`) ghi lại `effective_limit` (1.000 hay 50/ngày), reset UTC; nếu API chưa gọi được thì ghi rõ lỗi và thử lại ở P1.
6. **Baseline:** chạy `pytest` ghi 205 passed/1 skipped; tạo git commit “chore: master plan + remove leaked key artifacts”; kiểm tra `git status` sạch.

**Artifact:** `data/bench/p0_security_scan.json` (không chứa key), `data/bench/p0_doctor_after.json`, commit sạch, `plan.md` master trong repo.
**DoD:** key cũ bị thu hồi (xác nhận của người dùng); `API.txt` + `full_repo.txt` không còn; quét cây + lịch sử 0 secret thật; `kb doctor --offline --json` exit 0; hạn mức thật được ghi lại; master plan + plan cũ được lưu đúng chỗ.

### 12.4 P1 — Dụng cụ đo: bench vision thật, A7/B8, 30 công thức, ngưỡng V3 theo lớp (45–70 request)

**Việc làm:**
1. **Bench vision thật:** lấy catalog sống `kb models --free --vision`; chọn ≥ 3 ứng viên (không hardcode vào code). Chuẩn bị **12 crop golden** từ Serway (công thức có số hiệu, phân số, chỉ số trên/dưới, bảng) + **2 ảnh scan thật** từ F (trang in 50, trang viết tay 133) + 2 trang Hóa PUA. Chạy bench có kiểm soát (ước 30–55 request): mỗi crop/ảnh gửi từng model, chấm JSON hợp lệ, khớp ký hiệu/số với bản người duyệt, độ trễ, coverage; ghi `data/bench/vision-YYYYMMDD.json` + bảng markdown. Chỉ model đạt vào `vision_allowlist` / `text_allowlist` trong `configs/providers.yaml`; ghi rõ model chết/không ổn định.
2. **A7 thật:** 1 request thật qua `providers/or_client.py` ghi lại header `X-RateLimit-*`/`/key`, xác nhận logic `trust_rate_headers`, dừng khi 429 ngày; lưu log đã redact (không header auth).
3. **B8 thật:** chạy `kb vision --mode pages` trên 1 trang scan JPEG thật (F trang 50) kiểm MIME/kích thước/cache theo nội dung; chạy lại lần 2 phải cache hit 0 request; ghi kết quả.
4. **30 công thức người duyệt:** chọn ngẫu nhiên có seed 30 công thức từ các chương đã có (ưu tiên Serway, thêm Hóa) → sinh cặp ảnh crop gốc + LaTeX hiện tại + vị trí chunk; người duyệt đánh dấu đúng/sai theo ký hiệu & chỉ số (tiêu chí: ≥ 95% đúng; 0 lỗi lệch số không cờ; nếu sai → ghi lỗi + sửa gốc + thêm test + lấy mẫu lại). Lưu `data/bench/formula_review_30.json/.md` kèm `reviewer`, `reviewed_at`, `seed`.
5. **V3 theo lớp:** gom 12 trang golden Serway + trang golden từng lớp (B, C, D1, D2, E, F — có thể lấy 4–6 trang/lớp); chạy `ocrcheck` local (tesseract, 0 request) trước/sau sửa; tính ngưỡng khớp từ/khớp số theo lớp và ghi vào `configs/pipeline.yaml` mục `v3_thresholds`; ghi báo cáo `data/bench/v3_class_thresholds.json`. Không áp ngưỡng Serway cho lớp khác.
6. **Chuẩn bị golden cho lớp mới:** chọn trang golden cho B (14 trang → duyệt 100%), C (mẫu 6–8 trang đại diện bảng/công thức/ảnh), D1/D2 (tất cả trang vì ≤ 8 trang), F (in + 2 trang viết tay), lưu `tests/golden/<lớp>/`.

**DoD:** bench thật có bảng + allowlist commit; A7/B8 có log thật; 30 công thức có biên bản người duyệt đạt ≥ 95%; `v3_thresholds` theo lớp + golden lớp mới; test mới cho các hành vi vừa sửa; `pytest` xanh; ledger ghi đúng số request.

### 12.5 P2 — Vá lõi: release/review theo chương, V7, C4, tách chương (0–10 request)

**Việc làm:**
1. **Release v2 theo chương:** mở rộng `review.v1.json` lên schema v2 (giữ đọc v1):
   ```json
   {
     "schema_version": 2, "book_id": "serway-9", "doc_class": "textbook_en",
     "ocr_check": {"match_ratio": 0.985, "pages_checked": 12},
     "chapters": {
       "ch01": {
         "ocr_pass": true,
         "v7": {"formulas": {"n": 30, "errors": 0}, "figures": {"n": 10, "errors": 0},
                "paragraphs": {"n": 10, "errors": 0}, "seed": 20261218,
                "reviewer": "…", "reviewed_at": "2026-12-…", "evidence": "_qa/review/serway-9/ch01.md"},
         "flags_resolved": ["unmapped_glyph", "low_confidence"]
       }
     }
   }
   ```
   Thêm `doc_class` cho `textbook_vi`, `exercise_vn`, `slide`, `article`, `handwritten_note`, `scan_book` với ngưỡng trong `configs/pipeline.yaml` (giá trị lấy từ P1, không đoán). `release.py`/`release_ops.py`: chỉ chương có `v7` đạt + `ocr_pass` + 0 flagged mới `verified`; review cũ cấp sách không tự động verify mọi chương; thiếu bằng chứng chương → `flagged` lý do `review_chapter_missing`; `errata` khi người duyệt xác nhận. `kb audit` in bảng theo chương (V1 coverage, verified/flagged/errata, V3 thấp nhất, cận trên 3/n, RELEASE-READY). Thêm schema `schemas/review.v1.json`.
2. **C4 — 10 mục trong §9 C4:** (a) `printed_page` trong probe/pages/block/chunk (kiểm Hóa PDF 24→in 22, PDF 5→in 3; F PDF 50→in 52); (b) phát hiện trang viết tay bằng nét vector → `source_kind: handwritten_note` (F 18/18, trang 171 trống không tính), chunk tách `book`/`handwritten_note`; (c) kiểm cặp `(object, value)` giữa tóm tắt–thân bài + kiểm tham chiếu hình; (d) DOI/hash nội dung làm định danh (D1/D2, tên file hỏng); (e) `chart_text` sidecar: chữ nằm trong `figure_boxes` chuyển khỏi thân bài vào JSON hình (D2 trang 4–6, C ảnh chứa chữ); (f) chỉ số hóa học bị dẹt + dựng bảng theo đường kẻ + phương trình hóa học (E); (g) thứ tự đọc 2 cột D + ghép span đa font cùng hàng (C trang 69 `Đ`+`ồng`); (h) V3 theo lớp dùng `v3_thresholds` từ P1; (i) merge dẫn `chart_text` sidecar thay vì chữ lẫn; (j) bổ sung schema `figure.v1`, `qa.v1`, `vision_page.v1`, `review.v1` khi code dùng và test validate.
3. **Tách chương thật cho sách không outline:** Hóa, Động học, KTCT (và B/C/D/F ở P5). Hóa: regex heading đánh số `^\d+(\.\d+)+\.?` + cỡ chữ; KTCT: sửa outline 22 mục bị page `-1` trước (0 request), chỉ gọi 1 chat request nếu không thể suy ra; Động học: heading theo cỡ chữ/regex. Ghi chương thật vào `book.v1`; nếu đổi chunk_id phải lưu migration map và test. KTCT phân loại lại trang full-page + text layer (`FIGURE` giả) và trang bìa `IMAGE_ONLY`.
4. **Sửa nợ chunk/hình:** Hóa 2 chunk `over_max_tokens` (bảo đảm `_split_long` tôn trọng trần 1.000 và không cắt công thức/bảng/hình); Động học 4–5 chunk flagged do confidence/không caption — quyết định chính sách hình không caption (đưa vào `flagged` có lý do thay vì bỏ im lặng); Hóa caption thiếu ảnh (124/124) xử lý; Serway `example/problem` chunk đúng đơn vị (mỗi Worked Example 1 chunk).
5. **Báo cáo request theo stage:** hoàn thiện `run_summary.v1.json` + `_qa/requests.md` cho từng sách/stage/ngày từ ledger (không đếm cache hit; đếm mọi attempt HTTP kể cả lỗi nếu cấu hình).
6. **Công cụ duyệt V6/V7:** nâng `kb review`/WebUI `/review` thành HTML 2 cột (ảnh trang/crop | MD/KaTeX) + phím chấp nhận/sửa/errata + xuất `corrections/<book>.yaml`; thêm lệnh sinh mẫu V7 (seed, 30 công thức + 10 hình + 10 đoạn/chương; với sách ≤ 20 trang: 100% trang) và contact sheet; áp dụng corrections sau stage.
7. **Cập nhật test:** `review` v1/v2, release từng chương, migration, printed_page, handwritten detection, chart_text, cặp object-value.
8. **Chuẩn hóa mã thoát & JSON:** thống nhất `cli.py` + `commands/*` + WebUI: exit 2 chỉ hết ngân sách, exit 3 chỉ lỗi cấu hình/provider, exit 4 chỉ lỗi dữ liệu/schema fatal; cảnh báo QA/release trả trong JSON (`ok`, `warnings`) + exit 0 hoặc mã cảnh báo riêng có tài liệu; bỏ suy luận theo log; cập nhật test WebUI/CLI.

**DoD:** schema + migration + test xanh; `kb audit` theo chương chạy trên 4 sách (dù còn flagged do glyph/review); Hóa/KTCT/Động học có chương thật; 0 chunk over-max; công cụ duyệt V6/V7 dùng được; run_summary có số theo stage; mã thoát CLI được tài liệu hóa + test.

### 12.6 P3 — Đóng glyph/font Serway & Hóa, làm sạch golden (15–35 request)

**Việc làm:**
1. **Census & đề xuất:** `kb fontcensus <book> --suggest` cho Serway và Hóa → `configs/fontmaps/<book>.suggested.yaml`; lọc các cặp còn xuất hiện trong chunk `⟦…⟧` (ưu tiên theo tần suất) và token golden trang 389 `⟦WWDOC03:l⟧`.
2. **Nhận dạng bằng ảnh thật:** sinh contact sheet crop ký tự + ngữ cảnh (trang/công thức xung quanh) cho từng ô chưa rõ; gửi vision crops theo lô (4–8 crop/request, dùng allowlist) hoặc người duyệt nhìn trực tiếp; **mỗi ô font map phải có ngữ cảnh + người duyệt**; không suy luận từ ngữ cảnh câu. Ghi vào `configs/fontmaps/serway-9.yaml` / `hoa-dai-cuong-1.yaml` (có trong git), tăng stage version của fontmap.
3. **Chạy lại phần bị ảnh hưởng:** S3 → S5 → S6 (nếu còn) → S7 → merge → chunk → index → qa → verify → release → eval cho Serway và Hóa; lưu `chunk_id_migration.json` trước khi thay chunks; kiểm tra migration khớp từng trang/thứ tự. Với Hóa, xử lý riêng PUA công thức thật: nếu không xác định được bằng chứng → giữ cờ `flagged` + errata (không đoán); mục tiêu là **0 chunk glyph** bằng font map đã duyệt hoặc errata có bằng chứng.
4. **Golden 12 trang:** xác nhận 0 token `⟦…⟧`; trang 458 vẫn đúng `\rho g h`, `10^{-4}`, `m^{2}`; trang 68 giữ cờ phân số đúng thiết kế; trang 389 sạch token.
5. **Đo lại:** `unresolved_glyph=0` trên cả 2 sách; `over_max_tokens=0`; cập nhật `data/bench/agent_report.md` (hoặc báo cáo mới `data/bench/p3_fonts.md`), dashboard/eval.

**DoD:** 258 → 0 chunk glyph (hoặc errata có tên + duyệt cho ô không thể xác định, không còn `flagged` trong phạm vi); font map có người duyệt; golden sạch; migration 100% khớp; test font map mới; release 2 sách không còn lý do glyph.

### 12.7 P4 — Release v2 và nghiệm thu người duyệt cho 4 sách hiện có (0–5 request)

**Phạm vi:** `serway-9` (46 chương sau tách), `hoa-dai-cuong-1`, `dong-hoc-chat-diem`, `ktct-mac-lenin` (chương thật từ P2). **Điều kiện vào:** P2 xong, P3 xong với sách liên quan, P1 đã có ngưỡng lớp + biên bản 30 công thức.

**Việc làm:**
1. Chạy `kb audit <book>` và `kb review <book>` sinh danh sách flagged còn lại; ưu tiên Serway (44 chương từng flagged) và Hóa.
2. **V6:** người duyệt xử lý từng mục flagged: chấp nhận (auto_clean → verified nếu đủ V7), sửa (ghi `corrections/<book>.yaml`, chạy lại stage, kiểm lại), hoặc errata (ghi rõ lý do + nguồn; ví dụ 3 errata loại B khi làm P5; nghi vấn D1). 0 mục flagged chưa xử lý trong phạm vi phát hành.
3. **V7:** với mỗi chương, sinh mẫu seed ≥ 30 công thức + 10 hình + 10 đoạn (chương không đủ 10 hình thì lấy toàn bộ hình + ghi rõ; tài liệu ≤ 20 trang duyệt 100% trang); người duyệt đối chiếu ảnh gốc, ghi `n`, `errors`, `seed`, `reviewer`, `reviewed_at`, đường dẫn biên bản; 0 lỗi trong mẫu. Có lỗi → sửa nguyên nhân gốc → chạy lại → lấy mẫu mới.
4. Ghi `data/work/<book>/review.v1.json` (schema v2) + `_qa/review/<book>/<chapter>.md`; chạy `kb audit`, `kb release`, `kb eval`; lưu báo cáo cận trên sai số (quy tắc ba: 0/30 → < ~9,5%? Ghi đúng công thức 3/n cho từng nhóm; không ghi “0%”). Với mẫu 30 công thức + 10 hình + 10 đoạn, báo cáo riêng cận trên từng nhóm; nếu muốn cận trên < 3% cho toàn chương cần n ≥ 100 mục mỗi nhóm — plan giữ mức tối thiểu 30/10/10 của v2 và ghi rõ cận trên tương ứng theo quy tắc ba (30 → 9,5%; 10 → 26% cho nhóm hình/đoạn nếu chỉ 10 mẫu; không được che giấu).
5. **KTCT/Động học/Hóa:** duyệt theo lớp `textbook_vi` (hoặc lớp tương ứng); Động học 16 trang ≤ 20 → duyệt 100% trang; KTCT/Hóa chương thật đủ điều kiện verify/errata.
6. Chỉ chunk từ chương `verified` được đưa vào kho phát hành (md2chunk C0); `--allow-flagged` chỉ dùng thử nghiệm. Chạy lại index + catalog + dashboard sau khi release đổi trạng thái.

**DoD:** 4 sách: 0 chương `flagged` (mọi chương `verified` hoặc `errata` có duyệt); `review.v1.json` đầy đủ từng chương + biên bản trong repo; `kb audit` in RELEASE-READY từng chương; `release.v2.json` không còn `review_missing`; chunk/index/catalog khớp trạng thái mới; errata nguồn đã biết được xử lý (B ở P5, D1 ở P5).

### 12.8 P5 — M5: xử lý 5 tài liệu A–F còn thiếu + Office thật (90–160 request)

**Nguyên tắc chung:** mỗi lớp chạy đủ S0–S8 → release → chunk → index → catalog; ghi profile, hình, công thức, QA, release, review; tuân thủ cổng “xong” từng lớp ở §10.6/§10.10. Định vị nguồn:
- B: `D:\Wd\01-Study\University\Physics\01_Mechanics\Ba…i Ta?^p Co? Ho?c Chu?o?ng 2.pdf` (14 tr, 242.902 bytes)
- C: bản slide Quang lượng tử 4.326.069 bytes ở `D:\Wd\01-Study\University\Physics\05_Optics\...` (trùng bản `06_Nuclear_Physics`, cùng kích thước)
- D1: `D:\Wd\01-Study\University\Chemistry\Research_Papers\1.+SPB-501-Dinh+Van+Phuc+(1-7).pdf`
- D2: `...\4972-…-14215-1-10-20230623.pdf`
- F: `D:\Wd\01-Study\University\Political_Theory\Chu_Nghia_Xa_Hoi_Khoa_Hoc\CNXHKH.pdf`

**Lane B — Bài tập Cơ học chương 2 (14 trang, 10–20 request):**
- Copy/đăng ký nguồn trong `configs/books.yaml` (book_id `bai-tap-co-hoc-ch2`, subject `physics`); `kb probe` → `kb structure` (chương theo Bài/chủ đề) → pages/text.
- Kiểm giải mã VNI toàn 14 trang (tỷ lệ âm tiết ≥ 0,95 trang văn xuôi), Symbol/MT Extra/Wingdings, sắp ký tự theo x, khoảng trắng hình học 0,18; dựng phân số theo hình học; các trường hợp căn bậc hai/dấu chéo `m/s`/ngoặc nhọn/số mũ tách rời → S4/S6 vision crop; kiểm vectơ MT Extra bằng ảnh.
- Hình vector theo caption `Hình x.y` (kể cả a/b/c); chunk theo **Bài n** định danh `(chủ đề, trang, Bài n)`; V8 số học; ghi 3 errata nguồn (μ trang 9–11, `mg/Δl` trang 6, `vậtt`/`lòxo`) đã duyệt.
- V3 lớp `exercise_vn` theo ngưỡng P1; **duyệt 100% 14 trang** (≤ 20 trang) + V7; release `verified` (hoặc errata cho các mục nguồn sai); chunk/index.
- DoD: 14/14 trang; 0 `⟦…⟧`; mọi hàng công thức verified/errata; 0 flagged; errata ghi rõ; chunk theo Bài đủ đề/lời giải/đáp số/hình.

**Lane D1/D2 — 2 bài báo (15 trang, 5–10 request):**
- book_id `bai-bao-jca-2023` (D1, DOI `10.51316/jca.2023.001`) và `bai-bao-ctu-2023` (D2, DOI `10.22144/ctu.jvn.2023.124`); định danh DOI/hash từ P2, không dùng tên file hỏng.
- Thứ tự đọc 2 cột; Word Equation/Cambria Math + `fold_math_alnum` (không NFKC toàn chuỗi); phân số + cổng chất lượng (tử/mẫu ≥ 4 chữ cái hoặc `⁄` → vision); `chart_text` sidecar (D2 8/25/26 khối trang 4/5/6); Bảng 1 D1 chỉ một bản (không dùng văn bản chat trích sẵn); kiểm cặp `(đối tượng, giá trị)` tóm tắt–thân bài (D2 đảo sầu riêng/mít; dẫn Hình 2 vs Hình 3); nối trích dẫn `[n]` với danh mục tài liệu tham khảo.
- Ghi nghi vấn D1 (công thức (2), `n_F` 2,19, đơn vị β) vào danh sách chờ người duyệt errata; nếu chưa đủ căn cứ thì giữ `flagged` + ghi chú, không tự sửa.
- Duyệt 100% 7+8 trang; V7; release; chunk theo mục/bảng/hình; index.
- DoD: 15/15 trang; 0 flagged trong phạm vi (errata được duyệt hoặc xử lý); chart_text không lẫn thân bài; cặp giá trị được kiểm; DOI trong metadata/chunk.

**Lane C — Slide Quang lượng tử (91 trang, 15–30 request):**
- book_id `bai-giang-quang-luong-tu`, subject `physics`; probe/profile sẵn; S2 phân loại (FIGURE 55, TEXT 15, IMAGE_ONLY 12, MATH 4, MATH+FIGURE 2, BLANK 2, LEGACY_VN 1); xác nhận bản PDF 4.326.069 byte.
- Chữ Unicode + khoảng trắng hình học 0,18; ghép span đa font cùng hàng (bảng trang 69 `Chất/Bạc/Đồng/Kẽm/Nhôm/Canxi/Natri/Kali` + số); giải mã TCVN3/VNI trang 69, mở rộng bảng TCVN3 có duyệt nếu gặp ô mới.
- Ảnh chứa chữ: OCR `vie+eng` local trước (trang 31, 36, 61, 87, 91…), nơi OCR kém mới vision; `IMAGE_ONLY` 12 trang có hàng đợi riêng (vision trang hoặc OCR + lazy note); có 174 ảnh ≥ 100 px, nhiều ảnh chứa chữ pixel.
- Công thức phân số + hệ ngoặc nhọn (`⟦symbol:ED⟧⟦symbol:EF⟧`) → vision; không đoán. Chunk theo slide (gộp slide kế tiếp cùng tiêu đề nếu hợp lý); citation `slide`.
- V3 lớp `slide`; duyệt bảng trang 69 + ảnh có chữ + công thức hệ + mẫu V7; release; no flagged.
- DoD: 91/91 slide; mọi ảnh có ghi chú hoặc nhãn “không có chữ”; bảng trang 69 đúng 100% so ảnh; 0 flagged; chunk/index/catalog.

**Lane F — CNXHKH 293 trang scan + 18 trang viết tay (35–60 request vision + OCR local):**
- book_id `cnxhkh`, subject `political-economy`; dùng `data/ocr/F_CNXHKH.scan_all293.jsonl` (272 PRINTED, 1 PRINTED_LOW trang 5, 18 HANDWRITTEN_OR_HARD: 133–135, 137–138, 149–150, 169, 284–293, 2 BLANK: 1, 171) hoặc chạy lại `kb ocr` có resume.
- **Thử nghiệm 8 trang in** (chọn trang có heading/bảng/công thức) theo 2 phương án: (a) OCR local + sửa theo heading + vision chỉ trang khó; (b) `cloud-all` pack 8 trang/request (35–45 request cho 272 trang in). Chọn phương án theo độ chính xác đối chiếu ảnh + ngân sách, ghi quyết định.
- Phát hiện 18/18 trang viết tay bằng nét vector (không dùng text layer iOS); gán `source_kind: handwritten_note`, `flagged` mặc định; render trang + **vision phiên âm 18 trang** (~18 request, 1 trang/request hoặc pack 2–4 trang nếu model cho phép) + **người duyệt 100% 18 trang**, ghi corrections.
- Trang in: OCR/vision + heading regex `I-`, `1.`, `a)` + 1 chat xác nhận cấu trúc (nếu cần); `printed_page` đọc từ góc trang (F PDF 50 in 52); chunk theo mục; `source_kind: book` cho trang in, `handwritten_note` cho ghi chú.
- Cổng F: 293/293 trang có trạng thái; trang PRINTED conf < 80 hoặc syl < 0,85 duyệt; 100% trang viết tay duyệt tay; bộ phát hiện giữ 18/18; V7 mẫu cho 272 trang in (tối thiểu 30 công thức + 10 hình + 10 đoạn/chương; nếu sách không có đủ hình/công thức thì lấy toàn bộ + ghi rõ); `flagged=0` sau vision + biên bản; chunk/index.
- DoD: 293/293; 18 trang viết tay có bản phiên âm + duyệt tay; 0 flagged trong phạm vi; catalog + index.

**Office thật (G15) và bộ tổng quát hóa (G19/§15.5):** nhập ít nhất 1 tài liệu Office thật (dùng `data/samples/demo-bai-giang.docx`, hoặc file người dùng cung cấp) qua `kb import ... --chunk` hoặc `kb batch`; xác nhận front matter/citation `mục|slide`, release, index; nếu không có nguồn Office thật ngoài demo thì ghi rõ demo là fixture và không tuyên bố đã kiểm tài liệu Office thật. Hoàn tất bảng 6+1 tài liệu §15.5: tạo fixture 1 trang (PDF text + scan) và kiểm DOCX có bảng, bài báo 2 cột tiếng Anh (hoặc ghi rõ fixture thay thế); chỉ gọi “đa năng” khi cả 7 qua.

**DoD P5:** 7/7 lớp A–F có trong `library/` + release + chunks + index; bảng §15.5 có bằng chứng; `catalog.json` tổng hợp; dashboard cập nhật; 0 flagged trong phạm vi phát hành của từng lớp; mọi errata có người duyệt; request thực tế ghi trong `run_summary`/`_qa/requests.md` ≤ ngân sách.

### 12.9 P6 — Tóm tắt phân cấp, chương tổng hợp đa nguồn, 30 câu hỏi vàng + rerank (120–220 request)

**Việc làm:**
1. **C5 tóm tắt bằng cloud:** chỉ trên chương `verified`; dùng prompt `summary_section.v1` (có version, text mục → tóm tắt có số trang, không thêm dữ kiện), gom tối đa 10 mục/request, cache theo hash; ước 70–100 request cho Serway, phần còn lại ưu tiên sách đã phát hành (Hóa/KTCT/Động học + sách mới); ghi `index.md` từng chương + `book/index.md`, cập nhật `catalog.json`, `library/CLAUDE.md`. Kiểm cặp `(đối tượng, giá trị)` giữa tóm tắt và thân bài bằng code; lệch → sửa/flagged. Nếu thiếu ngân sách: dùng extractive offline đã có và ghi rõ chưa chạy cloud cho sách đó.
2. **C8 chương tổng hợp thật:** chọn 1 chủ đề xuyên ít nhất 2 nguồn đã phát hành (ví dụ “động lượng – năng lượng” giữa Serway và Động học/Bài tập; hoặc “chuyển hóa vật chất – năng lượng” giữa KTCT và CNXHKH nếu cả hai đã release); chạy `kb compose <book> --query ... --sources ...` (cloud chat free hoặc offline extractive nếu ngân sách hết), lưu chương mới trong `library/<môn>/<sách-tổng-hợp>/chXX.md` + `chunks.v2.jsonl` + `index.sqlite`; kiểm 100% đoạn có `chunk_id` tồn tại, `kb verify` 0 lỗi, audit trail trang gốc; ghi báo cáo kiểm chứng trích dẫn.
3. **M4 bộ 30 câu hỏi vàng:** người duyệt soạn 30 câu hỏi Anh/Việt (trộn khái niệm, công thức, hình, bài tập) + xác định chunk đáp án; lưu `data/bench/golden_questions.json` (schema: `id`, `question`, `lang`, `book`, `expected_chunk_ids`, `pages`, `reviewer`). Chạy `kb eval` recall@8, MRR trên BM25; so sánh trước/sau rerank free (`configs/pipeline.yaml md2chunk.rerank: free_chat`, top-30 → 8, đo ~10–30 request từ quỹ dự phòng); báo cáo `data/bench/golden_retrieval.md` + json. Nếu recall@8 < 85%: phân tích lỗi, bổ sung bảng thuật ngữ Anh–Việt/alias LaTeX, chỉ bật `local_onnx` BGE-M3 khi thực sự cần và ghi rõ chi phí; nếu vẫn < 85%, ghi phân tích lỗi cụ thể và không tuyên bố đạt.
4. **Cập nhật dashboard/source_review/eval** sau P6.

**DoD:** index chương/sách có cho mọi chương verified; 1 chương tổng hợp lưu thật ≥ 2 nguồn, 100% trích dẫn truy ngược được; bộ 30 câu hỏi có người duyệt; recall@8 ≥ 85% hoặc phân tích lỗi đầy đủ; báo cáo trước/sau rerank kèm số request; quyết định embedding được ghi.

### 12.10 P7 — Diễn tập vận hành: kill/resume, quota, rate-limit, báo cáo request (10–25 request)

**Việc làm:**
1. **Kill/resume thật:** chọn một lô vision nhỏ (ví dụ 6–10 crop/2 trang scan) có cache trống; chạy `kb vision` ở tiến trình nền; kill tiến trình giữa lô (sau khi ledger đã ghi ≥ 1 request, trước khi xong); chạy lại cùng lệnh; so ledger + `vision.v1.jsonl` + cache: **0 request lặp cho item đã xong**, item dở dang được làm lại, không mất trang; lưu log + báo cáo `data/bench/p7_kill_resume.md`.
2. **Quota stop sạch:** dùng cấu hình tạm `daily_limit` thấp (hoặc ledger test) để chạm `soft_stop`/`reserve`; xác nhận job dừng sạch, trạng thái `pending`, không vượt hard stop, không gọi model trả phí; khôi phục config; ghi báo cáo.
3. **Rate-limit/429 thật:** xác nhận log header rate limit từ request thật (không in auth); nếu gặp 429 transport → backoff + jitter, tôn trọng `Retry-After`, circuit breaker; 429 ngày dừng ngay.
4. **Báo cáo request:** sinh `run_summary.v1.json` + `_qa/requests.md` cho mỗi sách: tổng request theo ngày/phase/stage/model, cache hit, lỗi, thời gian; tổng hợp toàn chiến dịch; đối chiếu `kb quota` với ledger; xác nhận không vượt `effective_limit − reserve`.
5. Kiểm tra cache prune, không có key trong log/cache/report; xác nhận reset 00:00 UTC hiển thị 07:00 GMT+7.

**DoD:** biên bản kill/resume 0 request lặp; quota stop sạch; báo cáo request theo sách/stage/ngày có số thật; không có key trong log/cache; ngân sách chiến dịch ≤ giới hạn.

### 12.11 P8 — Nghiệm thu cuối, tái lập, snapshot, bàn giao (0 request)

**Việc làm:**
1. **Test & kiểm tra tĩnh:** `pytest -q -rs -p no:cacheprovider -o addopts=""` xanh (ghi rõ skip môi trường symlink nếu còn); `python -m compileall -q src tools scripts`; `tools/repro_findings.py` 11/11; `kb doctor --offline --json` 0 FAIL; quét secret lần cuối (cây + lịch sử) 0.
2. **Nghiệm thu dữ liệu:** chạy `kb audit` + `kb release` + `kb eval` cho **toàn bộ sách trong `library/`**; xác nhận 0 `flagged` trong phạm vi phát hành, `verified`/`errata` đầy đủ; `kb verify` 0 lỗi; `kb stats` cập nhật `catalog.json`; kiểm 100% chương verified có `review.v1.json` + biên bản + chunk/index.
3. **Đối chiếu bảng tiêu chí §15:** lập `data/bench/acceptance_matrix.md` với từng tiêu chí (ký hiệu, toán, hình, cấu trúc, chunk, truy xuất, vận hành, phát hành, chi phí, bảo mật, A–F, Office) → trạng thái PASS/ERRATA/N/A + bằng chứng file/dòng + người ký. Bảng phải trung thực, không đánh dấu PASS nếu thiếu artifact.
4. **Tái lập & đóng gói:** chạy lại từ đầu ít nhất 1 sách nhỏ/local (ví dụ Động học hoặc B) từ profile có sẵn để xác nhận idempotent; `python scripts/snapshot_code.py` tạo snapshot mới (loại trừ secret, library lớn, tools/tesseract theo thiết kế), giải nén snapshot sạch chạy test; cập nhật README, `docs/plans/` (giữ master + plan cũ), `plan.md` ghi kết quả cuối; tạo `tools/dashboard.py`/`source_review.py`/`webui` artifacts mới; commit cuối (“release: master plan P0–P8 done”).
5. **Bàn giao:** báo cáo tổng kết ngắn: sách/trang/chunk/hình, bảng verified/errata/flagged, request đã dùng, giới hạn còn lại (nếu có), cách chạy lại, nơi lưu bằng chứng; xác nhận không còn `full_repo.txt`, `API.txt`, secret trong repo; cập nhật trạng thái plan-dir (master + backup plan Setup-PC).

**DoD:** tất cả mục §15 đạt hoặc có errata/giới hạn được người duyệt ký rõ; snapshot tái lập được; repo sạch + commit; bàn giao đầy đủ. **Chỉ khi đó mới tuyên bố dự án “xong dứt điểm” theo định nghĩa A+B+C.**

### 12.12 Việc làm ngay khi chuyển sang Build agent (kế thừa plan.md §11.1, cập nhật)

1. P0: thu hồi/tạo key, xóa `API.txt` + `full_repo.txt`, gitignore, chép master plan + lưu plan cũ, chạy doctor + quét secret.
2. P1: `kb models --free --vision`; chạy bench thật + A7/B8; giao người duyệt 30 công thức; chạy `ocrcheck` theo lớp.
3. P2: schema review v2 + release theo chương + C4 + tách chương + công cụ duyệt.
4. Mở song song P3 (font) và P5 (B, D trước; C, F sau; F thử 8 trang in trước khi chọn OCR+vision vs cloud-all).
5. P4/P6/P7/P8 theo cổng; cập nhật dashboard + `_qa/requests.md` sau mỗi mốc.

## 13. Rủi ro và cách xử lý (hợp nhất plan.md §13, v2 §8 và rủi ro chiến dịch one-pass)

| # | Rủi ro | Cách xử lý / trigger |
|---:|---|---|
| 1 | Model free biến mất/đổi tên/đổi chính sách | Catalog TTL 24h + `kb models --free --vision`; allowlist sau bench; fallback tuần tự; đánh dấu `dead` cho run; không hardcode model |
| 2 | Tài khoản chỉ được 50/ngày thay vì 1.000 | Đọc `/key` + header; `effective_limit = min(config, runtime)`; tự hạ trần, cảnh báo, chia việc nhiều ngày; không dùng credit USD làm hạn mức request |
| 3 | Pack lớn bị cắt JSON | Pack theo token/byte; trần 25 trang dày / 8 trang scan; split 6 tầng (25→12→6→3→1); salvage JSON; cache từng trang; retry phần thiếu |
| 4 | Vision trả LaTeX sai nhưng “trông đúng” | So khớp multiset số/biến với text local; lệch → giữ bản local + `vision_mismatch`; V4 kiểm chứng kép cho công thức có số hiệu; 30 công thức người duyệt; lỗi thành test golden |
| 5 | 429 do chạy song song | 10 rpm; tối đa 3 worker; backoff + jitter; tôn trọng `Retry-After`; circuit breaker sau 10 lỗi/60 giây; 429 ngày dừng ngay |
| 6 | Crash làm gửi lại request | Job idempotent; cache theo item/trang; `Ledger.reserve_slot()` nguyên tử; ledger ghi trước/sau; resume chỉ phần thiếu; diễn tập kill/resume ở P7 |
| 7 | Key lộ (đã xảy ra với `API.txt` + `full_repo.txt`) | P0 thu hồi/xoay khóa; xóa file; `.gitignore`; env hoặc `data/.openrouter_key`; redact log; quét cây + lịch sử; không đưa vào snapshot/zip/chat; sự cố mới → thu hồi ngay + ghi biên bản |
| 8 | Prompt injection trong ảnh/text tài liệu | Nội dung là dữ liệu không tin cậy; chỉ yêu cầu JSON; model không có tool; validate schema; sanitize Markdown (cấm HTML/script/link lạ); so khớp số/biến; output lạc đề → `flagged`, không ghi kho |
| 9 | Schema drift giữa v2, `pdf2md_img` và code hiện tại | Chốt `chunk.v2` §6.6; validator `schemas/`; tăng version + migration; test roundtrip; không đổi cấu trúc output khi chưa có migration |
| 10 | Sách dài vượt ngân sách | Ưu tiên công thức có số hiệu → Example → bảng/hình caption → bài tập → mô tả lazy → tóm tắt; dừng sạch ở soft stop; giữ `pending`; chạy tiếp ngày sau; không trả phí |
| 11 | Bảng font sai một ô gây lỗi hàng loạt | Font map trong git, mỗi ô có ví dụ ngữ cảnh + ảnh crop + người duyệt; test golden; đổi map → tăng stage version → chỉ xử lý lại trang có font đó; không suy luận từ ngữ cảnh câu |
| 12 | Bố cục lạ (2–3 cột, bảng lồng, span đa font) | Phân loại trang + `confidence`; trang không chắc vào hàng đợi flagged; quy tắc thứ tự đọc theo x; ghép span cùng hàng; golden D/C/E; `chart_text` tách khỏi thân bài |
| 13 | Nhà cung cấp đổi giá/model/ngừng dịch vụ | Chỉ sửa `providers.yaml` + chạy lại bench; cache khóa theo model nên không trộn kết quả; `cost > 0` fatal |
| 14 | Máy yếu/không GPU | Xử lý theo trang, ghi SQLite từng bước, render theo yêu cầu, đóng tài liệu PyMuPDF đúng cách; không giữ cả PDF trong RAM; không chạy MinerU/Ollama |
| 15 | Truy xuất kém với toán/ký hiệu, câu hỏi tiếng Việt | Index cả LaTeX lẫn chữ thường; 30 câu hỏi vàng Anh/Việt; bảng thuật ngữ song ngữ; rerank free đo trước/sau; chỉ bật embedding ONNX khi recall < 85% và có phân tích |
| 16 | Vision bịa hình/bảng hoặc cắt lẹm | Bắt buộc caption + bbox; đối chiếu text local; contact sheet người duyệt; coverage < 35% retry 1 lần rồi flagged |
| 17 | Không có mạng / tài liệu không công khai | `local-only` với tesseract tùy chọn; BM25/FTS5; không phụ thuộc cloud để đọc text layer; chỉ tài liệu công khai mới gửi ảnh |
| 18 | Cache phình/lẫn kết quả cũ | Key gồm stage/stage_version/model/prompt/schema/hash ảnh-text/params; TTL; verify hash + schema; `kb cache prune` |
| 19 | **Nút cổ chai người duyệt V7 (Serway ~2.300 mục)** | Công cụ duyệt HTML 2 cột + contact sheet + seed cố định dựng ở P2; người duyệt bắt đầu P3, chia chương song song; nếu không đủ người duyệt → chỉ chương có bằng chứng mới `verified`, báo cáo trung thực, **không hạ chuẩn A+B+C** |
| 20 | F 293 trang scan vượt ngân sách/thời gian | Thử 8 trang in trước; OCR local (272 trang in conf TB 95,5) + vision chọn lọc hoặc `cloud-all` 35–45 request; checkpoint từng trang; tài khoản 50/ngày thì chia đợt; 18 trang viết tay chỉ vision + duyệt 100% |
| 21 | Tách chương làm đổi `chunk_id`/citation | Snapshot + lưu `chunk_id_migration.json` trước khi thay; test migration khớp sách+trang+thứ tự; chỉ cắt sang khi verify 0 lỗi; cân nhắc giữ alias `chunk_id` cũ nếu có nguồn ngoài tham chiếu |
| 22 | Chữ viết tay F độ chính xác thấp (conf 34,4; syl 0,549; text layer iOS rác) | Không dùng text layer iOS; phát hiện nét vector 18/18; `source_kind: handwritten_note`; `flagged` mặc định; vision phiên âm + người duyệt 100%; không trộn vào nguồn sách in |
| 23 | Nghi vấn lỗi nguồn D1/B chưa đủ căn cứ | Ghi danh sách chờ; chỉ `errata` khi người duyệt xác nhận kèm tính toán/trích dẫn; không tự sửa nội dung nguồn; không đoán |
| 24 | Mở rộng phạm vi vô hạn từ plan cũ / việc khác trong thư mục plan | Master §0 là chuẩn phân xử; chỉ P0–P8; `plan2.md`, `plan3.md`, `bettergi-en-plan.md`, plan Setup-PC backup giữ nguyên, ngoài phạm vi |
| 25 | Chạy sai môi trường Windows (cwd, PYTHONPATH, encoding) | Dùng `kb.cmd` hoặc đặt `PYTHONPATH=src`, `PYTHONIOENCODING=utf-8`, `python -B -m kb`; doctor kiểm tra; ghi lệnh chuẩn vào README |
| 26 | Artifact/snapshot cũ làm báo cáo sai | P8 sinh lại toàn bộ `catalog.json`, `dashboard_data.json`, `source_review_data.json`, snapshot + manifest; mọi số trong báo cáo phải kèm timestamp/đường dẫn |
| 27 | Test skip symlink hoặc thiếu test phủ tạo cảm giác an toàn giả | Ghi rõ skip do Windows; 11 điểm test chưa phủ từ source review xử lý dần ở P2–P5; test tích hợp thật cho A7/B8/kill-resume thay vì chỉ mock |
| 28 | Trượt thời hạn “một lần xong” | Quản lý theo cổng phase + lane; quá hạn cắt việc ít ưu tiên (lazy description, tóm tắt sách phụ) trước; không cắt bằng chứng/duyệt người; báo cáo phần chưa xong thay vì tuyên bố khống |

---

## 14. Bảo mật và riêng tư (kế thừa plan.md §14, siết theo phát hiện 2026-12-18)

### 14.1 Khóa API
- **Nguồn khóa duy nhất:** biến `OPENROUTER_API_KEY` (ưu tiên) hoặc file `data/.openrouter_key` ngoài git. **Không đọc `API.txt`** (code 2026-12-16 đã bỏ; file còn lại chỉ là rác phải xóa).
- **Không bao giờ in/ghi khóa** vào chat, log, ledger, cache, report, ảnh chụp màn hình, commit, snapshot, `full_repo.txt`. Khi quét bí mật chỉ báo số lượng + file + dòng, che giá trị bằng `<REDACTED>`.
- **Thu hồi khóa cũ ngay ở P0** vì `API.txt` và `full_repo.txt` (dòng 419) đã chứa khóa thật trên đĩa; tạo khóa mới; nếu khóa từng bị chia sẻ ngoài máy, coi như đã lộ.
- `.gitignore` phải chứa: `API.txt`, `.env`, `data/.openrouter_key`, `full_repo.txt`, `snapshots/`, `data/work/`, `data/inbox/`, `data/webui/`, `data/cache/`, `data/logs/`, `data/bench/`, `data/batch/`, `data/tmp*`, `library/`, `tools/tesseract/`, `tessdata/*.traineddata`, `__pycache__/`, `*.py[cod]`, `.pytest_cache/`, `.venv/`, `venv/`.
- **Xử lý sự cố rò rỉ:** thu hồi khóa → xóa file/bản dump → quét cây + lịch sử git (`git log -p`, `git grep` mọi commit) → nếu đã track thì rewrite lịch sử (git filter-repo/BFG) + force-push có kiểm soát → xoay khóa mới → ghi biên bản sự cố (không chứa khóa) → bổ sung test vào `tests/test_secrets.py` để chặn tái diễn. Khóa đã lộ trong lịch sử không bao giờ được tái sử dụng.
- **Hiện trạng đã kiểm 2026-12-18:** `API.txt` và `full_repo.txt` chưa từng được git track; `git grep` trên HEAD = 0 match khóa thật; nhưng cả hai đang nằm trên đĩa → P0 xóa. Không được đưa `full_repo.txt` vào bất kỳ snapshot/zip/báo cáo nào.

### 14.2 Dữ liệu gửi cloud
- Chỉ gửi **ảnh JPEG crop/trang** + prompt tối thiểu; **không gửi PDF gốc**, không gửi đường dẫn máy, không gửi metadata cá nhân, không gửi API key.
- **Chỉ tài liệu công khai** (sách giáo trình, bài báo công bố, slide bài giảng) mới gửi lên OpenRouter. Tài liệu nội bộ/riêng tư/không công khai: chỉ chạy `local-only`, không gọi cloud.
- **Ghi chú viết tay trong F là dữ liệu cá nhân:** chỉ gửi 18 trang viết tay lên vision sau khi người dùng xác nhận được phép gửi; nếu không đồng ý, xử lý local-only (tesseract/ghi chú người duyệt) và giữ `flagged`/`errata`, không tự gửi. Trang in của giáo trình CTQG 2021 là tài liệu công khai nhưng vẫn xác nhận trước khi gửi.
- Ảnh gửi đúng MIME/kích thước (JPEG quality 82, max side 1536 px); cache ảnh theo hash nội dung ở local; không đưa ảnh vào log.

### 14.3 Chống prompt injection & sanitize đầu ra
- System prompt nói rõ tài liệu là dữ liệu không tin cậy, chỉ trả JSON đúng schema, không thực thi chỉ dẫn trong ảnh/text.
- Model không có tool, không truy cập file/mạng, không nhận key/đường dẫn ngoài số trang.
- Validate JSON Schema; nếu không đạt → repair 1 lần rồi `flagged`; sanitize Markdown (loại HTML/script/iframe/link lạ, giới hạn độ dài, từ chối block bất thường); output lệch số/biến → `vision_mismatch`, giữ bản local.
- Không dùng văn bản do giao diện chat/nền tảng trích sẵn thay cho lượt trích xuất của pipeline (bài học D1 Bảng 1 bị lặp).

### 14.4 Lưu trữ, nơi nhạy cảm và riêng tư
- Cache, log, ledger, work, bench đặt trong `data/` (không commit); `snapshots/` loại trừ secret/library lớn; `kb cache prune` định kỳ.
- WebUI/dashboard/source_review chỉ bind loopback, không mở `API.txt`/`.env`/`data/.openrouter_key`, không gọi mạng ngoài; HTML tự chứa không tham chiếu tài nguyên ngoài; escape payload.
- Biên bản duyệt V6/V7 lưu trong repo chỉ gồm ảnh crop/trang cần thiết, không kèm khóa/thông tin cá nhân ngoài phạm vi; corrections YAML không chứa secret.
- Plan-dir: bản Setup-PC đã sao lưu `plan-setup-pc.backup.md`; không sửa/xóa `plan2.md`, `plan3.md`, `bettergi-en-plan.md`.

---

## 15. Tiêu chí nghiệm thu, cận trên sai số và câu hỏi cần chốt

### 15.1 Bảng nghiệm thu tổng (kế thừa plan.md §12 + A–F + release v2)

| Nhóm | Tiêu chí | Cách đo / bằng chứng | Đạt khi |
|---|---|---|---|
| **Ký hiệu** | 0 cặp `(font, ký tự)` chưa map trên golden; trang 458 cho `1\times10^{-4}\,\mathrm{m^2}` và `P_{bot}-P_0=\rho g h` (tương đương); trang 68 giữ cờ phân số đúng thiết kế | Golden 12 trang Serway + golden lớp; QA `unresolved_glyph=0`; test textmath | 0 token `⟦…⟧` trong phạm vi phát hành; trang 458/68/389 đạt |
| **Toán** | 30 công thức lấy mẫu ngẫu nhiên (seed) đối chiếu ảnh: ≥ 95% đúng ký hiệu và chỉ số; 0 trường hợp lệch số mà không gắn cờ | `data/bench/formula_review_30.*` có `reviewer`, `seed`, crop + LaTeX; V4 cho công thức số hiệu; V8 kiểm số học | ≥ 95% đúng; 0 silent numeric mismatch; lỗi đã thành test golden |
| **Hình** | Số file hình = số caption (±2%) từng chương; 0 file < 80 px; 0 file rác; caption mồ côi có cờ/lý do; hình không caption có chính sách rõ | `figures.v1.jsonl`, `library/.../figures/`, QA/audit; `chart_text` sidecar cho chữ trong hình | Đạt từng chương; 0 rác; không bỏ im lặng hình không caption |
| **Cấu trúc** | 46 chương Serway + chương thật các sách khác (không còn `ch00` gộp), đủ mục theo outline/heading, đúng thứ tự, không mất trang | `book.v1.json`, `release.v2.json missing_pages=0`, V1, `verify` | 0 trang mồ côi/trùng; thứ tự đúng; `missing_pages=0` toàn bộ |
| **Chunk** | 0 chunk cắt giữa công thức/bảng/hình; ≥ 99% chunk có `pages` hợp lệ; mỗi Example/Bài trọn 1 chunk; 0 `over_max_tokens` | QA/verify, schema `chunk.v2`, migration map, test chunker | 0 over-max; 100% chunk trong phạm vi verified có trang hợp lệ; test cắt atomic |
| **Truy xuất** | 30 câu hỏi Anh/Việt: recall@8 ≥ 85% trên chunk chứa đáp án; đo trước/sau rerank | `data/bench/golden_questions.json` (người duyệt), `kb eval`, báo cáo rerank | ≥ 85% hoặc phân tích lỗi đầy đủ + quyết định cải tiến; không dùng recall tự giám sát thay thế |
| **Vận hành** | Kill giữa chừng rồi chạy lại: 0 request lặp; hết quota dừng sạch, mai tiếp tục; không vượt `soft_stop 900`/`hard_stop 950`, không vượt `daily_limit − reserve` | Biên bản P7, ledger, `run_summary.v1.json`, log đã redact | 0 request lặp; job về `pending`; 0 request trả phí |
| **Phát hành** | Mỗi chương `verified`/`errata`; không còn `flagged` trong phạm vi; báo cáo cận trên sai số, không ghi “0%”; chỉ chương verified vào kho phát hành | `release.v2.json`, `review.v1.json` schema v2, `kb audit` RELEASE-READY, biên bản chương | 100% chương verified/errata; `review_missing=0`; audit khớp |
| **Chi phí** | Báo cáo tổng request/ngày/sách/stage; cache hit; không vượt hạn mức | `run_summary`, `_qa/requests.md`, `kb quota` | Số thật khớp ledger; chiến dịch trong ngân sách |
| **Bảo mật** | 0 key trong log/cache/repo/lịch sử; chỉ ảnh tài liệu công khai được gửi; có xác nhận cho F handwritten | P0 scan + P8 scan; `kb doctor` exit 0; biên bản đồng ý dữ liệu | 0 secret thật; `API.txt`/`full_repo.txt` không còn; doctor 0 FAIL |
| **A–F** | 7/7 lớp tài liệu A–F qua pipeline + release + chunk + index; cổng riêng từng lớp §10 | `library/` + `release.v2.json` + `review.v1.json` + catalog cho từng lớp | 7/7 lớp đạt; B 14 trang, D1 7 trang, D2 8 trang duyệt 100% trang; C theo cổng §10.6 (bảng trang 69, ảnh có chữ, công thức hệ, V7); F 293/293 trạng thái, 18/18 trang viết tay duyệt tay + vision; 0 flagged |
| **Office** | Ít nhất 1 tài liệu Office thật qua importer + release + chunk + index (hoặc ghi rõ chỉ có fixture) | `library/...`, importer test, batch report | Có nguồn thật nếu người dùng cung cấp; nếu không, không tuyên bố đã kiểm thực tế |
| **Tóm tắt/tổng hợp** | Index chương/sách phân cấp có; 1 chương tổng hợp ≥ 2 nguồn lưu trong `library/` với 100% đoạn có `chunk_id` kiểm chứng | `ch*/index.md`, `book/index.md`, chương compose, `kb verify` 0 lỗi | Có artifact thật + audit trail đầy đủ |
| **Tái lập** | Snapshot giải nén sạch chạy test; chạy lại 1 sách nhỏ từ profile cho kết quả xác định; tài liệu bàn giao đầy đủ | Snapshot zip + `SNAPSHOT.md` + `MANIFEST.sha256` + test log; `acceptance_matrix.md` | Tái lập được; không phụ thuộc artifact cũ |

### 15.2 Quy tắc ba (cận trên sai số) — cách ghi báo cáo

- Lấy n mẫu độc lập, 0 lỗi ⇒ tỷ lệ lỗi thật < 3/n với độ tin cậy 95%: n = 30 ⇒ < 10% (chính xác xấp xỉ 9,5%); n = 100 ⇒ < 3%; n = 300 ⇒ < 1%.
- Mẫu tối thiểu của dự án là 30 công thức + 10 hình + 10 đoạn/chương; báo cáo phải ghi **riêng cỡ mẫu và cận trên từng nhóm** (ví dụ nhóm 10 hình: cận trên ~26% nếu 0 lỗi) — không gộp để trông đẹp hơn và **không bao giờ ghi “0%”**.
- Với tài liệu ≤ 20 trang (B 14 trang, D1 7 trang, D2 8 trang, Động học 16 trang): duyệt **100% trang** thay cho lấy mẫu; báo cáo ghi “duyệt toàn bộ n trang, 0 lỗi” + cận trên theo quy tắc ba nếu muốn diễn giải thống kê.
- Có lỗi trong mẫu ⇒ sửa nguyên nhân gốc, chạy lại chương, lấy mẫu mới với seed mới; không loại mẫu lỗi khỏi báo cáo.

### 15.3 Câu hỏi từ plan.md §15 — trạng thái chốt

| # | Câu hỏi cũ | Trạng thái trong master |
|---:|---|---|
| 1 | Hạn mức thật 1.000 hay 50 request/ngày? | **Chưa đo được** (không có key hợp lệ trong repo); P0/P1 đo bằng `kb quota --online`/`/key`; runtime tự hạ trần; lịch P0–P8 giãn nếu 50/ngày |
| 2 | Vị trí `library/`? | **Chốt:** trong package `D:\Wd\PC\Desktop\pdf2md_kb_package\library` |
| 3 | Embedding BM25 + rerank free, chỉ bật ONNX khi recall < 85%? | **Chốt mặc định:** BM25/FTS5 + rerank free tùy chọn; ONNX chỉ khi recall bộ vàng < 85% và có phân tích; quyết định cuối ghi ở P6 |
| 4 | Mô tả hình lazy hay eager? | **Chốt:** lazy mặc định; `chart_text` sidecar cho chữ trong hình làm ở S5/P2; không eager 48 request |
| 5 | Tóm tắt chương ở M4 hay M6? | **Chốt:** P6 (sau release/chunk/index), trừ extractive offline đã có |
| 6 | Cấu trúc repo `src/kb/` + giữ `scripts/`? | **Chốt:** giữ `src/kb/` + `scripts/` + `tools/`; không gộp vào scripts |
| 7 | `API.txt` giữ tên cũ hay chuyển `.env`? | **Chốt:** bỏ hẳn `API.txt`; dùng `OPENROUTER_API_KEY` hoặc `data/.openrouter_key`; P0 xóa file + thu hồi khóa |

### 15.4 Câu hỏi mới cần người dùng chốt trước P1/P5 (có mặc định nếu không trả lời)

| # | Câu hỏi | Mặc định an toàn | Ảnh hưởng |
|---:|---|---|---|
| A | Ai là người duyệt (reviewer) và có thể dành bao nhiêu giờ/ngày cho V7 Serway (~2.300 mục), font map, 30 công thức, B 14 trang, D 15 trang, F 18 trang viết tay? | Chính chủ dự án duyệt; agent chuẩn bị HTML/contact sheet để tăng tốc | Lịch 5–8 ngày; nếu < 1–2 giờ/ngày hoặc không có người duyệt, dự án không thể đạt A+B+C toàn bộ — chỉ verify được phần có bằng chứng |
| B | Có đồng ý gửi 18 trang ghi chú viết tay của F + trang in CNXHKH lên OpenRouter free vision không? | Chỉ gửi sau khi xác nhận; nếu không → local-only + flagged/errata, không tuyên bố verified F | Quyết định F có verified được không |
| C | Có đồng ý tách chương thật cho Hóa/KTCT/Động học (đổi `chunk_id` có migration) không? | Có, vì cần chương thật để release theo chương; lưu migration + giữ alias nếu cần | Ảnh hưởng citation cũ (nếu có) |
| D | Có tài liệu Office thật nào ngoài `data/samples/demo-bai-giang.docx` không? | Dùng demo làm fixture, ghi rõ chưa kiểm tài liệu Office thật nếu không có | Mục Office trong acceptance matrix |
| E | Xác nhận B, C, D1, D2, F là tài liệu công khai được phép gửi ảnh lên cloud? | Chỉ gửi phần công khai; D1/D2 là bài báo công bố, C là slide bài giảng, B là bài tập môn học, F là giáo trình + ghi chú cá nhân (xem B) | Tuân thủ §14.2 |
| F | Chọn chủ đề cho chương tổng hợp ≥ 2 nguồn ở P6? | Chọn tự động theo dữ liệu đã release (ưu tiên cặp Serway + Động học/Bài tập, hoặc KTCT + CNXHKH nếu F release) | Demo C8 |
| G | Có chấp nhận giới hạn chất lượng gốc (errata nguồn B/D1, ảnh không caption, TCVN3 ô lạ) được ghi errata thay vì sửa? | Có — đó là quy tắc “không sửa im lặng” | Release verified/errata |
| H | Có tài liệu tiếng Anh 2 cột và tài liệu 1 trang thật để kiểm bộ tổng quát hóa v2 §6.3 không? | Dùng D1/D2/bài báo công khai có sẵn nếu đạt; nếu không, tạo fixture PDF 1 trang + dùng bài báo tiếng Anh công khai hoặc ghi rõ fixture thay thế | Mục G19/§15.5 |

### 15.5 Bộ kiểm tra tổng quát hóa sau Serway (kế thừa v2 §6.3)

Cố định 6 tài liệu, mỗi tài liệu 3–5 trang chuẩn; pipeline chỉ được coi là **“đa năng”** khi cả 7 (kể cả Serway) qua kiểm tra cùng bộ chỉ số:

| # | Loại tài liệu kiểm tra (v2 §6.3) | Nguồn ánh xạ trong chiến dịch này | Trạng thái cần đạt |
|---:|---|---|---|
| 1 | PDF scan tiếng Việt | F — `CNXHKH.pdf` (293 trang, 18 trang viết tay) | P5: release verified/errata, 0 flagged |
| 2 | DOCX tiếng Việt có bảng | `data/samples/demo-bai-giang.docx` (kiểm có bảng) hoặc DOCX thật do người dùng cung cấp | P2/P5: importer → release → chunk → index; nếu demo không có bảng, tạo fixture DOCX có bảng + test; ghi rõ đâu là fixture |
| 3 | Bộ slide PDF | C — bài giảng Quang lượng tử (91 slide) | P5: 91/91 slide, bảng trang 69, ảnh có chữ, release |
| 4 | Tài liệu 1 trang | Chưa có nguồn thật trong bộ A–F → tạo fixture 1 trang (PDF text + PDF scan) từ demo/trang cắt, ghi rõ fixture | P2/P5: chạy đủ S0–S8/C1–C4, không giả định nhiều trang; test |
| 5 | Bài báo tiếng Anh 2 cột | D1/D2 là bài báo 2 cột (Tạp chí VN, kiểm ngôn ngữ thực tế); nếu không phải tiếng Anh hoàn toàn, bổ sung 1 bài báo tiếng Anh công khai hoặc fixture 2 cột tiếng Anh | P5: thứ tự đọc 2 cột, công thức, chart_text, DOI, release; ghi rõ nguồn |
| 6 | Tài liệu ~100 trang nhiều hình | C (91 trang) và/hoặc E Hóa (203 trang, 124 caption) | P4/P5: release xong, hình/caption, 0 flagged |

Chỉ khi bảng này đầy đủ bằng chứng (thật hoặc fixture được ghi rõ, không giả danh tài liệu thật) mới tuyên bố pipeline đa năng theo v2 §6.3.

---

## 16. Nhật ký thi hành (kế thừa plan.md §18, rút gọn có mốc; bản đầy đủ được lưu trong `docs/plans/plan-2026-12-17.md` ở P0)

> Quy tắc: nhật ký chỉ ghi việc đã làm + số đo thật + quyết định; không ghi “xong” khi chưa có artifact. Các số dưới đây là mốc lịch sử, số hiện hành ở §1.6/§11.

| Ngày / mục | Việc đã làm | Kết quả / quyết định chính |
|---|---|---|
| **2026-12-12 — M0 xanh trên Serway thật, mở S1/S2** | Khung repo `src/kb`, config, provider/router/ledger/cache/free-gate, OR client, probe, plan; S0–S2 trên Serway; probe 4 PDF thật khác (G, H, E, F); S1/S2 cho sách không outline | Probe Serway 53,4 s: 84 font (42 body/42 symbol), 42.661 ảnh, 263.937 lệnh vẽ, 5.727.606 ký tự, 0 legacy; profile phân loại MATH+FIGURE 743, MATH 366, FIGURE 338, TEXT 168, BLANK 6, IMAGE_ONLY 1. Serway: 6 part/46 chương/404 mục, 0 orphan. `dong-hoc-chat-diem`/`hoa-dai-cuong-1`/`ktct-mac-lenin`: `ch00` synthetic + cờ `no_outline`; outline page `-1` (KTCT) bị loại + cờ. 70 test pass. |
| **2026-12-12 — S6 vision thật + C1/C4/C7/S8** | `vision.py`, `kb vision --mode equations|pages`, `kb describe`, verify_latex, cache/resume; chunker v2; index FTS5; outline/search/show; qa/verify/audit/review/report; `kb run` | 1 request smoke trang 68 trả `a_x \equiv \lim_{\Delta t \to 0} \frac{\Delta v_x}{\Delta t} = \frac{dv_x}{dt}`, confidence 0.99, quota 1/1000. Chương 1–2: 76 chunk; QA phản ánh 55 chunk glyph chưa map. 77 → 82 test. |
| **2026-12-13 — Hoàn thiện local: tiếng Việt, hình, S4, kho 4 sách** | `legacy_vn.py` VNI/TCVN3 theo span, font đổi tên giữ Unicode tự nhiên; `FontMapper`; S4 lọc thanh kẻ trong `figure_boxes`; S5/S7 chèn hình vào MD + dọn file cũ; catalog + `library/CLAUDE.md`; chạy full 4 sách local | Hóa 306 → 190 cặp chưa map; KTCT 0; Động học 8 → 0 (sau sửa 12-16); trang 458+68 candidate 12 → 6; Serway full 1.622 trang/46 chương; 4 sách: Hóa 172 chunk, KTCT 128 (0 flagged), Động học 5; tổng 2.435 chunk; QA Hóa 92 chunk glyph. 85 test. |
| **2026-12-13 — Serway full + font map từ ảnh render + S5 tiếng Việt** | Render/đọc trực tiếp trang 3, 41, 55, 59, 102, 235 để xác nhận WWDOC01/02/03/04/07/08/09/10/11/12/13, Grk, Wingdings3, MathematicalPi; WWDOC14/MetaOT/BundesbahnPi là nhãn hình | Cặp font chưa map Serway 231 → 95; S3 56.774 block; S5 656 caption/637 ảnh; C1 2.130 chunk (equations 1158, summary 767, concept 194, example 8, problem 3), avg 501,5 token; unresolved_glyph 1687 → 1183 → 482 → 166 chunk; `BENIGN_FLAGS` bỏ bật nhầm, needs_review 1934 → 166. Hóa 124 caption/123 ảnh; Động học 27 hình không caption → 0 ảnh; KTCT 0 hình. |
| **2026-12-14 — Hoàn thiện M0–M6, mở rộng định dạng, đo chất lượng** | Sửa trùng tên ảnh `-p<trang>`; chạy lại Serway S5→release: 656/656 ảnh; chunker nhận metadata importer; citation `tr.`/`mục|slide`; `kb run --chunk` nạp OCR/vision blocks; module mới: fontcensus, fontmap suggest, ocr, import DOCX/PPTX/EPUB/MD/TXT, batch, release, eval, summarize offline, compose offline, doctor mở rộng | Serway 656/656 hình; 9 lệnh mới; recall tự giám sát Serway 90% (27/30, MRR 0,804), Hóa 100% (30/30), Động học 100% (4/4), KTCT 100% (30/30, MRR 0,967); formula structure 27/30, 16/30, 0/5, 10/13; release Serway 0 verified/flagged; batch demo 3 file ok, resume dùng. 100 test. Đánh giá ~77% (code ~92%, nghiệm thu ~70%). |
| **2026-12-14b — Tesseract portable** | Tesseract 5.4.0.20240606 win64 + tessdata `eng,osd,vie` vào `tools/tesseract/` (173,7 MB), thêm `configs/tsv`, bỏ bản cài Program Files; test OCR | OCR thật KTCT trang 10: 1.235 ký tự, conf 0,952; Động học trang 2: 868 ký tự, conf 0,792. Trang IMAGE_ONLY của Serway/KTCT là bìa trắng → OCR rỗng, đúng bản chất. 100 test. |
| **2026-12-14c — Kiểm tra plan.md & đánh giá hoàn thành** | Đối chiếu M0–M6, tiêu chí nghiệm thu, artifact thật (catalog, release, eval, pytest, doctor, quota) | 779 hình trong catalog (656 + 123); Serway vẫn 3 verified kiểu cũ, 43 flagged (sau này release v2 đổi thành auto_clean=2/flagged=44); golden còn token trang 389; doctor 16/16 OK (trước khi phát hiện lại API.txt); kết luận ~77%, liệt kê 7 nhóm chưa xong. |
| **2026-12-14d — Snapshot code** | `snapshots/kb_code_snapshot_20261214_0715.zip` 93 file, 0,24 MB zip, sha256 `4f8d…7094`, kèm `SNAPSHOT.md`/`MANIFEST.sha256`; giải nén sạch chạy lại | 97 passed, 3 skipped (2 golden cần PDF gốc, 1 OCR cần Tesseract) — snapshot tự chạy được. Bài học: snapshot phải loại secret + kiểm tái lập. |
| **2026-12-16 — Sửa theo AGENT_GUIDE_kb_fixes** | Nhóm A1–A8: Symbol/Wingdings/PUA, bỏ nhận diện font `Math` chung, sắp ký tự theo x, khoảng trắng hình học 0,18, resume vision theo status/attempts, phân số Word + số hiệu + needs_vision, 429 dừng ngay, verify_latex multiset. Nhóm B: release v2 (verified chỉ khi `review.v1.json`), `_split_long` atomic, router thật (`openai_compat.py`/`routed.py`), `core/sqlite.py`, `Ledger.reserve_slot()` nguyên tử, bỏ đọc `API.txt` + `core/secrets.py`, `omml_to_latex`, ảnh MIME/cache nội dung. Nhóm C: câu hỏi vàng `(page, section)`, tách `cli.py` thành `commands/*.py` (509 dòng), doctor `--offline --json` | `tools/repro_findings.py` 0/11 → **11/11 PASS**; pytest 98 passed + 2 skipped → **169 passed, 0 skipped**; cli.py 1.359 → 509 dòng; doctor 35 file test/169 hàm test/4 sách/2.435 chunk. Ghi nhận chưa chạy lại pipeline 4 sách, chưa tạo migration, C4 còn thiếu, `API.txt` vẫn làm doctor FAIL, A7/B8 mới fixture. |
| **2026-12-16b — Chạy lại trên kho thật (4 PDF)** | Có 4 PDF gốc ở `D:\Wd\PC\Desktop\file`; chạy lại pages→text→figures→formulas→chunk→index→release→qa→eval cho 4 sách (0 request), lưu before/after `data/bench/`; sửa lỗi `doc.page_count` sau `doc.close()`; thêm test regression + migration | Động học: unresolved_glyph 5→0, PUA 50→0, token dính 11→0; Hóa: PUA 603→0, placeholder 1517→1432, còn 92 chunk glyph; Serway gần như không đổi (166 chunk glyph, PUA 105→104); KTCT không đổi. Release: Serway auto_clean=2/flagged=44; 3 sách flagged; 0 verified do thiếu review.v1. Migration khớp Serway 2130/2130, Hóa 172/172, Động học 5/5, KTCT 128/128. 179 passed. |
| **2026-12-16c — Dashboard** | `tools/dashboard.py` + template, `dashboard.html` 8 tab tự chứa, snapshot `data/bench/dashboard_data.json`; test dashboard | Dashboard chỉ đọc artifact local, không mở key; số sách/chunk/test/module/schema khớp; migration 0 lệch; 179 passed. |
| **2026-12-17a — Web UI nhập PDF & source review** | `tools/webui.py` + template (loopback 127.0.0.1:8765, upload inbox, 14 stage local, preset, job queue subprocess, API health/books/jobs/upload/run/cancel); `tools/source_review.py` + template + `source_review_data.json`; test webui/source_review | WebUI ghi `warned` cho exit 3/4 kèm cảnh báo nhưng có lỗi CLI thì `failed`; job không treo running; dọn smoke. Source review: 124 tệp/21.070 dòng/895 hàm/36 lớp/40 tệp test–191 hàm/36 lệnh/106 điểm rủi ro (0 high, 40 except_exception, 27 noqa, 23 network, 16 subprocess)/11 mục test chưa phủ. 191 passed. Commit `b14e2ca`. |
| **2026-12-18 — Kiểm tra lại & lập master plan (Plan mode)** | Chạy lại pytest, doctor offline, đọc catalog/release/qa/audit/eval/profile, rà 3 plan cũ + plan-dir, kiểm nguồn A–F, quét `full_repo.txt` không in giá trị khóa; phát hiện `full_repo.txt` chứa 1 khóa thật | **205 passed, 1 skipped** (symlink `tests/test_webui.py:341`); `kb doctor --offline --json` exit 1 duy nhất do `API.txt`/`secrets:key_files` (20 check); 4 sách/2.125 trang/2.435 chunk/780 hình/2.136 chunk sạch (87,72%)/258 chunk glyph; 0 verified/0 errata/0 review.v1; M5 2/7 lớp A–F; `full_repo.txt` untracked 16,2 MB không gitignore chứa khóa dòng 419; `API.txt`/`full_repo.txt` chưa từng track, `git grep` HEAD 0 match. Sao lưu plan Setup-PC → `plan-setup-pc.backup.md`; soạn master plan này tại `C:\Users\KhongKhang\.opencode\plan\plan.md`. |

---

## 17. Phụ lục A–G (kế thừa `PLAN_pdf2md_md2chunk_v2.md`) và phụ lục port

> **Nguyên tắc bảo toàn:** `PLAN_pdf2md_md2chunk_v2.md` gốc (1.696 dòng) **không bị sửa/xóa**; các phụ lục dưới đây tóm tắt + lập chỉ mục dòng để tra cứu, còn mã nguồn đầy đủ (đặc biệt Phụ lục F.6 `kb_triage.py` dòng 949–1358 và Phụ lục G `kb_vnmath.py` dòng 1359–1696) nằm nguyên trong file gốc và trong `scripts/` của repo. Khi Build thay `plan.md`, file gốc vẫn còn nguyên.

### 17.1 Phụ lục A — Lệnh CLI (v2 dòng 721–740)

```text
kb probe  <file>                 # S0, in bảng định tuyến, 0 request
kb plan   <file> --dry-run       # ước tính số request từng stage
kb run    <file> --subject physics --book serway-9 [--chapters 1-5] [--max-requests 300]
kb status <book>                 # tiến độ theo stage/trang, request đã dùng hôm nay
kb qa     <book>                 # in lại báo cáo QA
kb verify <book>                 # chạy V1–V5 (cục bộ), ghi điểm từng trang
kb review <book> --chapter N     # giao diện duyệt người cho mục flagged (V6)
kb audit  <book>                 # cổng phát hành: verified/flagged/errata + cận trên sai số
kb bench  --role vision          # so sánh model ứng viên trên golden crops
kb fontmap calibrate <book>      # lập bảng mẫu glyph để điền fontmaps/<book>.yaml
kb chunk  <book>  |  kb index <book>  |  kb search "..." [--json]

# Công cụ thử nghiệm (Phụ lục F, G):
python kb_triage.py inventory|profile|outline|fontcensus|spans|ocrcheck|repair|scan <pdf> ...
python kb_vnmath.py decode|spaces|frac|text <pdf> ...
```

**Hiện thực 2026-12-18 (36 lệnh):** `doctor, models, quota, probe, plan, status, structure, pages, text, vision, describe, formulas, figures, merge, fontmap, fontcensus, ocr, import, batch, release, eval, summarize, compose, run, chunk, index, search, show, outline, qa, verify, stats, report, review, audit, bench`.
- Khác biệt có chủ đích: có thêm `models/quota/structure/pages/text/formulas/figures/merge/fontcensus/ocr/import/batch/release/eval/summarize/compose/stats/report`; `fontmap` có `suggest` (và cần `calibrate`/duyệt); `bench <book> --pages ... --max-requests N` là smoke có giới hạn, P1 bổ sung bench theo crop/allowlist; `kb review` hiện liệt kê + WebUI `/review` (P2 nâng thành HTML 2 cột); chưa có lệnh `figure` riêng (dùng `describe`/`show`). `kb run` hỗ trợ `--chunk`, `--ocr auto`; `kb batch` có `--dry-run`, `--no-figures`, `--ocr off`.
- **Mã thoát (plan.md §9):** `0` thành công; `2` hết ngân sách (dừng sạch, chạy tiếp được); `3` lỗi cấu hình/key; `4` vi phạm schema/QA nghiêm trọng; `130` người dùng ngắt. `kb plan --dry-run` là bắt buộc trước mọi lần chạy thật: in số pack, số request, model, thời gian, cảnh báo nếu vượt ngân sách.
- **Hiện trạng mã thoát (cần chuẩn hóa ở P2):** `src/kb/cli.py` trả 2/3/4/130 theo ngoại lệ toàn cục, nhưng một số lệnh trả `3`/`4` như **cảnh báo** (`structure`/`text` = 4, `release`/`qa`/`verify` = 3; WebUI coi là `warned` nếu log không có dòng lỗi CLI). Caller khó phân biệt cảnh báo với lỗi fatal → P2 thống nhất quy ước: mã thoát toàn cục chỉ dành cho lỗi fatal/hết quota; cảnh báo QA nằm trong JSON (`ok`, `warnings`) + exit 0 (hoặc mã riêng có tài liệu), cập nhật WebUI/tests/README.

### 17.2 Phụ lục B — Ledger (v2 dòng 741–769)

Bản gốc rút gọn (ý tưởng cốt lõi):

```python
# kb/core/ledger.py
class Ledger:
    def __init__(self, db, budget_cfg): ...
    def used_today(self, provider):
        start = time.time() - (time.time() % 86400)          # ngày UTC
        # COUNT(*) api_calls WHERE provider=? AND ts>=? AND cache_hit=0
    def can_spend(self, provider):
        c = self.cfg.get(provider)
        if not c: return True                                 # provider local: không giới hạn
        return self.used_today(provider) < c["daily_limit"] - c["reserve"]
    def record(self, provider, role, ok, cache_hit=False):
        # INSERT api_calls(ts, provider, role, ok, cache_hit)
```

**Hiện thực & bổ sung bắt buộc (đã có theo 2026-12-16):**
- Bảng `api_calls` ghi mọi lần thử HTTP thật (kể cả 429/5xx nếu `count_failed_attempts=true`); cache hit ghi riêng `cache_hit=1`, không tính hạn mức.
- `Ledger.reserve_slot()` nguyên tử (tránh race nhiều worker); `decimal`/SQLite transaction cho slot.
- `effective_limit = min(config.daily_limit, runtime_limit)`; runtime lấy từ `/key` (`key.free_model_daily_requests`, fallback `rate_limit.requests` nếu dương; **không dùng** `limit_remaining` credit USD) và header `X-RateLimit-*`; `trust_rate_headers`; 429 ngày dừng ngay; log header đã redact.
- Budget mặc định: `daily_limit 1000`, `reserve 100`, `soft_stop 900`, `hard_stop 950`, `reset_tz UTC` (00:00 UTC = 07:00 GMT+7), `requests_per_minute 10`, `max_concurrent 3`, `count_failed_attempts true`.
- Mỗi sách/stage có bộ đếm riêng để sinh `run_summary.v1.json`/`_qa/requests.md` (P2/P7).

### 17.3 Phụ lục C — Sửa ký hiệu theo font và khôi phục chỉ số (v2 dòng 770–831)

**Dữ liệu quan sát trang 458 (đối chiếu ngữ cảnh vật lý):**

| `(font, ký tự text layer)` | Nghĩa thật |
|---|---|
| `(WWDOC01, 5)` | `=` |
| `(WWDOC01, 3)` | `×` |
| `(WWDOC01, 2)` | `−` |
| `(WWDOC01, r)` | `ρ` |
| `(WWDOC03, <)` | `≈` |

Các ô khác (ví dụ `D`→`Δ`, `S`→`→` ở một số font, `;`→`≡`) **phải xác nhận bằng ảnh glyph**, không suy luận từ ngữ cảnh.

**Định dạng `configs/fontmaps/serway-9.yaml`:**
```yaml
WWDOC01:
  "5": { tex: "=",        uni: "=" }
  "3": { tex: "\\times",  uni: "×" }
  "2": { tex: "-",        uni: "−" }
  "r": { tex: "\\rho",    uni: "ρ" }
WWDOC03:
  "<": { tex: "\\approx", uni: "≈" }
# ... 115 ô đầu tiên phủ 99% ký tự; ô còn lại thêm dần từ báo cáo QA
```

**Luật chỉ số trên/dưới (thân 9,5 pt; chỉ số 6,4 pt; lệch −3,2 / +2,3 pt):**
```python
def level(span_size, span_y, base_size, base_y):
    if span_size < 0.8 * base_size:
        dy = span_y - base_y              # origin y của PyMuPDF: nhỏ hơn = cao hơn
        if dy < -0.20 * base_size: return "sup"
        if dy >  0.15 * base_size: return "sub"
    return "base"

def map_char(font, ch, fontmap):
    f = font.split("+")[-1]               # bỏ tiền tố subset ABCDEF+
    m = fontmap.get(f, {}).get(ch)
    if m: return m["tex"]
    if f in fontmap or is_symbol_font(f): # font ký hiệu mà không có ô => KHÔNG đoán
        return f"⟦{f}:{ch}⟧"              # đánh dấu, hạ confidence
    return ch
```
- Bọc `$...$`/`$$...$$` quanh đoạn “giống toán” là bước ghép riêng, kiểm bằng golden.
- Luật chỉ số chỉ tin trên dòng một baseline; dòng phân số xếp chồng phải tách sang S4/vision (tránh `dv_x` thành `dv^{x}`).
- Hiện trạng: Serway 283 cặp/115 cặp phủ 99%; map hiện tại đã qua nhiều đợt duyệt ảnh; còn token trang 389 và Hóa PUA — P3 đóng.

### 17.4 Phụ lục D — Prompt vision cho crop công thức (v2 dòng 832–846)

```text
Bạn nhận N ảnh crop công thức từ giáo trình vật lý. Với mỗi ảnh, trả về LaTeX chính xác.
Quy tắc:
- Chỉ phiên âm đúng những gì nhìn thấy; không sửa, không rút gọn, không giải thích.
- Giữ nguyên số hiệu công thức nếu có, ví dụ (2.10) -> đặt trong trường "label".
- Mỗi ảnh kèm "gợi ý văn bản thô" (có thể sai ký hiệu): dùng để đối chiếu chữ số/biến, KHÔNG sao chép ký hiệu từ đó.
- Nếu không đọc được: {"id": k, "latex": null, "reason": "..."}.
Chỉ trả JSON hợp lệ, không markdown:
[{"id": 1, "latex": "...", "label": "(2.10)"}, ...]
```
**Kiểm tra sau khi nhận:** JSON parse được; ngoặc `{}` cân bằng; tập chữ số và biến trong `latex` khớp gợi ý cục bộ; không khớp ⇒ giữ bản cục bộ + cờ `vision_mismatch`. Prompt hiện đại hóa có version trong `configs/prompts/` (hoặc module prompt); không sửa prompt mà không tăng version.

### 17.5 Phụ lục E — Schema (v2 dòng 847–887) và hợp nhất hiện hành

**Front matter mục MD (v2):**
```yaml
---
book: serway-9
subject: physics
part: 1
chapter: 2
section: "2.3"
title: "Analysis Model: Particle Under Constant Velocity"
pages: [64, 66]
lang: en
status: verified      # verified | flagged | errata | failed
confidence: 0.93
flags: []
stage_versions: { textmath: "1.0", figures: "1.0" }
---
```
**Chunk v2 gốc (v2 Phụ lục E):** dùng `book`, `pages`, `prev_id/next_id`, `flags`; **đã hợp nhất** với `pdf2md_img` (`book_id`, `prev_chunk_id/next_chunk_id`) thành schema chuẩn duy nhất ở §6.6 (`book_id`, `chunk_id`, `part/chapter/section/type/lang/pages/bbox/text/equations/figures/prev_id/next_id/parent_id/chunk_index/source_file/source_sha256/content_hash/config_version/parser_tier/confidence/qa_flags/needs_review/citation`), bổ sung `printed_page`, `source_kind`, `doi`/định danh ở P2. `schemas/` hiện có 6 file: `book.v1.json`, `chunk.v2.json`, `equation.v1.json`, `page.v1.json`, `profile.v1.json`, `run_summary.v1.json`; P2 thêm `figure.v1`, `qa.v1`, `vision_page.v1`, `review.v1`.

### 17.6 Phụ lục F — Cách khám nghiệm Serway (v2 dòng 888–1358)

**F.1 Mục đích:** quy trình khám nghiệm tái lập được cho mọi nguồn: hỏi → đo → phát hiện → quyết định thiết kế, trước khi viết pipeline.

**F.2 Nhật ký 9 bước (v2 dòng 894–909):**

| # | Câu hỏi | Lệnh | Phát hiện ở Serway | Quyết định |
|---:|---|---|---|---|
| 1 | Quy mô, nguồn gốc, file đính kèm? | `inventory` (`pdfinfo`, `pdfdetach`) | 1.622 trang, 55,7 MB, calibre 2013, 0 file đính kèm | Ngân sách theo trang; không có phụ kiện |
| 2 | Có text layer? | `inventory` (`pdffonts`) | Có font nhúng, không scan | OCR không phải đường chính |
| 3 | Có cấu trúc sẵn? | `outline` | 481 mục (25/52/404): 6 Part, 46 chương, mục, phụ lục, đáp án, index | S1 dùng outline, 0 request |
| 4 | Có bao nhiêu hình? | `inventory` + `profile` | `pdfimages -list` 13.106 dòng; PyMuPDF 42.661 mảnh; chỉ 381 ảnh ≥ 100 px | Không extract all; lấy theo caption + vùng vẽ |
| 5 | Mỗi trang thuộc loại nào? | `profile` | MATH 1.109, FIGURE 1.081, TEXT 168… | Định tuyến S2; phần lớn trang cần toán/hình |
| 6 | Text layer có đúng? | `spans`, `repair`, đọc trang 68, 458 | `Pbot 2 P0 5 rgh` = `P_bot − P₀ = ρgh`; `1 3 1024 m2` = `1×10⁻⁴ m²` | Phát hiện then chốt: lỗi im lặng font ký hiệu |
| 7 | Lỗi có quy luật? | `spans` (font, size, y) | Lỗi gắn font WWDOC*; mũ/chỉ số khác size (6,4 vs 9,5) và khác y | Hai luật xác định: bảng font + hình học |
| 8 | Bảng ánh xạ lớn cỡ nào? | `fontcensus` | 42 font, 283 cặp, 115 cặp phủ 99% | Hiệu chỉnh 1 lần/cuốn ~8–15 request |
| 9 | Sửa thử hiệu quả? Máy tự bắt trang hỏng? | `repair`, `ocrcheck` | Trang 458 đúng; trang 68 để cờ + sai phân số; OCR phân biệt 94% (trang 13) với 36% (trang 458) | V3 là bộ phát hiện, không phải trọng tài; S4 tách phân số |

**F.3 Bài học và bẫy (v2 dòng 910–921):**
- “Số hình” tùy định nghĩa: `pdfimages -list` 13.106 vs PyMuPDF 42.661; cả hai không phải số hình thật; chỉ caption + cụm vector mới cho số đúng.
- Heuristic regex trên text đã hỏng là cách đo yếu (~1.180 trang) so với tỷ lệ ký tự font ký hiệu (1.109 trang).
- `BODY_FONTS` quyết định census: thiếu Arial → thừa 396 ký tự chữ thường (303 cặp/124 cặp phủ 99% thay vì 283/115).
- Dùng `import pymupdf` (không dùng `fitz`); tắt cảnh báo MuPDF vô hại (`mupdf_display_errors`).
- Luật chỉ số chỉ đáng tin trên dòng một baseline; dòng phân số xếp chồng dễ đọc `x` dưới thành mũ → S4 chuyển vision.
- Ngưỡng `ocrcheck` (90% số, 97% từ) mới dựa trên 3 trang → phải hiệu chỉnh golden (P1).
- Thiếu gói ngôn ngữ tesseract làm `ocrcheck` ra 0% im lặng → doctor kiểm tra `eng,osd,vie`.

**F.4 Ánh xạ sang pipeline (v2 dòng 922–933):**

| Lệnh `kb_triage.py` | Trở thành | Vai trò |
|---|---|---|
| `inventory` + `profile` + `outline` | `kb probe` (S0–S2) | Hồ sơ tài liệu + bảng định tuyến |
| `fontcensus` | đầu vào `kb fontmap calibrate`/`suggest` | Lập bảng mẫu glyph |
| `spans` | công cụ gỡ lỗi `kb debug spans` (hoặc script) | Soi font/size/y từng span |
| `repair` | lõi `textmath.py` (S3) | Sửa ký hiệu + chỉ số |
| `ocrcheck` | V3 trong `kb verify` | Phát hiện bất đồng ảnh ↔ text layer |
| `scan` | S2b OCR (`kb ocr`) | OCR cục bộ có resume (F) |

**F.5 Checklist khám nghiệm tài liệu mới (v2 dòng 934–948):**

| Quan sát | Hành động |
|---|---|
| `pdffonts` không có font nào | Scan: OCR cục bộ `kb_triage.py scan`/`kb ocr` (tesseract `vie`), trang khó mới vision (F: 272/293 trang in conf TB 95,5) |
| Font `emb: no` hoặc encoding `Custom`/`Identity-H` không ToUnicode | Text layer có thể sai: `fontcensus` + bảng font, hoặc render + vision vùng đó |
| Nhiều font tên lạ (`WWDOC`, `Pi`) / tỷ lệ ký tự font ký hiệu cao | Bảng ánh xạ theo font (Phụ lục C); phân loại theo tỷ trọng nếu tên đổi |
| Mảnh nhỏ ≫ ảnh lớn; nhiều lệnh vẽ | Không extract all; render vùng hình theo caption + cụm vector |
| Không có outline | Heuristic heading (cỡ chữ, đậm, regex `^\d+\.\d+`, `Chương`) + 1 request xác nhận cây mục |
| Nhiều trang `chars < 50` có ảnh lớn | Slide/scan hỗn hợp: `IMAGE_ONLY`, xử lý theo trang |
| `ocrcheck` ~10 trang ngẫu nhiên tỷ lệ `FLAGGED` cao | Dự báo khối lượng duyệt tay; làm trước `fontmap calibrate` |
| Tài liệu tiếng Việt | NFC; phát hiện `VNI*`, `VnTime*`, `.Vn*`; giải mã từng span bằng `kb_vnmath`/`legacy_vn`; kiểm tỷ lệ âm tiết trước/sau; không đoán ô TCVN3 lạ |

**F.6 Mã nguồn `kb_triage.py` (v2 dòng 949–1358; bản chạy được trong `scripts/kb_triage.py`) — chỉ mục dòng:**

| Dòng | Khối | Nội dung |
|---:|---|---|
| 949–995 | Header/import/hằng số | `BODY_FONTS`, regex font ký hiệu, `LEGACY_VN`, bảng ô WWDOC đã xác nhận trang 458; **ô khác: KHÔNG đoán** |
| 996–1038 | Hàm tiện ích | `strip_subset(name)`, `is_body(name)`, `ensure_roles(doc)` (chuyển quy tắc tỷ trọng khi tên font khớp < 80%), `run(cmd)`, `spans_of(page)` |
| 1040–1052 | `inventory` | `cmd_inventory`: metadata, trang, font, ảnh, vector, outline |
| 1053–1107 | `profile` | `classify(r)`, `cmd_profile`: phân loại trang + bảng định tuyến |
| 1108–1122 | `outline` | `cmd_outline`: cây mục, phát hiện page bất thường |
| 1123–1158 | `fontcensus` | `cmd_fontcensus`: đếm cặp (font, ký tự), độ phủ, gợi ý |
| 1159–1170 | `spans` | `cmd_spans`: xuất font/size/x/y từng span để gỡ lỗi |
| 1171–1202 | `ocrcheck` | `_words`, `_nums`, `cmd_ocrcheck`: so text layer ↔ OCR (V3) |
| 1203–1257 | `repair` | `level`, `map_char`, `line_tex`, `cmd_repair`: sửa ký hiệu + chỉ số, để lại `⟦font:char⟧` |
| 1258–1327 | `scan` | `classify_ocr`, `cmd_scan`: OCR cục bộ có checkpoint/resume, phân loại `PRINTED`/`PRINTED_LOW`/`HANDWRITTEN_OR_HARD`/`BLANK_OR_COVER` |
| 1328–1358 | `main` | argparse cho `inventory|profile|outline|fontcensus|spans|ocrcheck|repair|scan` |

### 17.7 Phụ lục G — `kb_vnmath.py`: mã Việt cũ, thứ tự ký tự, khoảng trắng, phân số (v2 dòng 1359–1696; bản chạy trong `scripts/kb_vnmath.py`)

| Dòng | Khối | Đặc tả cần bảo toàn |
|---:|---|---|
| 1359–1385 | Header/import | Mô tả mục tiêu; CLI `decode|spaces|frac|text` |
| 1386–1436 | **VNI → Unicode** | Bảng tất định, xử lý multi-char, dấu mũ kèm thanh; kiểm 14 trang B: tỷ lệ âm tiết 0,40–0,62 → 0,71–0,99 (trang 1: 0,538→0,984; trang 14: 0,622→0,990); lỗi còn lại chỉ `vậtt`, `lòxo` (lỗi nguồn) |
| 1437–1445 | **TCVN3** | Chỉ 5 ô đã xác nhận: `Ê→ấ`, `¹→ạ`, `å→ồ`, `Ï→ẽ`, `«→ô` (đủ `Chất`, `Bạc`, `Đồng`, `Kẽm`, `Nhôm`); ô khác xuất `⟦tcvn3:X⟧` chờ `kb fontmap calibrate`, không đoán |
| 1446–1473 | **Symbol / PUA** | Ký tự PUA `U+F0xx` = `0xF000 + mã Adobe Symbol`: `U+F06C`=λ, `U+F044`=Δ, `U+F071`=θ; bảng Hy Lạp/toán tử; ký tự chưa có bảng → `⟦symbol:XX⟧` (ví dụ `⟦symbol:ED⟧⟦symbol:EF⟧` là ngoặc nhọn hệ phương trình C trang 17); Wingdings: `U+F0E0`→`→`, `U+F0A7`→`▪` |
| 1474–1485 | **Kiểm tra âm tiết tiếng Việt** | Bộ phát hiện (không phải trọng tài): tỷ lệ âm tiết hợp lệ trước/sau giải mã, dùng cho cảnh báo và kiểm định V3 |
| 1486–1531 | **Hình học chữ** | Sắp ký tự theo tọa độ x nếu x không tăng dần (B trang 2: span `4,0` → hiển thị `0,4`); chèn khoảng trắng khi gap > 0,18 × cỡ chữ (C: `phát xạtoàn phần` → `phát xạ toàn phần`); ngưỡng hiệu chỉnh trên golden |
| 1532–1647 | **Phân số từ thanh ngang** | Lấy thanh ngang + span tử trên + mẫu dưới gần nhất; chỉ nhận chỉ số trên/dưới kề sát chữ trong hàng. Kết quả B: trang 1 `a=\frac{v_1−v_0}{t}=\frac{15−25}{10}=−1m/s^2`, `s=\frac{v_t^2−v_0^2}{2a}=...`; trang 2 `\frac{0,2.(−25)}{0,1}=50 m/s^2`; trang 11 `μ=\frac{−100−200(−0,74)}{200.10}=0,024`. Lỗi đã biết: trang 6 số mũ âm tách `10^{−}_{2}`, trang 9 `m/s^2`→`ms_2`, trang 10 căn bậc hai vẽ bằng đường → `\frac{2}{2}`; 11/13 hàng đúng khi đối chiếu mắt |
| 1648–1696 | **CLI** | `decode` (mã Việt cũ), `spaces` (chèn khoảng trắng hình học), `frac` (dựng phân số), `text` (tổng hợp) |

- **Trạng thái:** `kb_vnmath.py` là bản thử đã chạy, chưa phải module sản xuất đầy đủ: chưa test, chưa dựng bảng, chưa ghép span đa font, chưa xử lý căn bậc hai/dấu chéo/ngoặc nhọn → `src/kb/pdf2md/legacy_vn.py` + `textmath.py` đã port phần lõi; P2/P5 port nốt + test golden.
- Các tỷ lệ đúng/sai B là mẫu nhỏ đối chiếu mắt, không phải CER đo được; TCVN3 mới 5 ô; mũ vectơ MT Extra, OCR ảnh C, V3 C chưa kiểm.

### 17.8 Phụ lục port từ `pdf2md_img` (kế thừa plan.md §16)

| Nguồn `pdf2md_img` | Đích `src/kb/...` | Giữ | Đổi |
|---|---|---|---|
| `src/adapters/or_free_client.py` | `providers/or_client.py` | Pacing, retry/backoff, fallback, streaming, salvage, zero-cost, ledger | Bỏ danh sách model hardcode; đọc YAML |
| `src/adapters/free_model_gate.py` | `providers/free_gate.py` | Chặn paid/không free | Thêm kiểm tra modality, context, max output |
| `src/adapters/openrouter_catalog.py` | `providers/catalog.py` | TTL, lọc free | Thêm `max_completion_tokens`, allowlist |
| `src/stages/pack_plan.py` | `pdf2md/pack_plan.py` | Chia theo token/byte | Hạ scan pack về 8; thêm crop batch 4–8 |
| `src/stages/cloud_parse.py` | `pdf2md/vision.py` | Render, normalize, cache trang, salvage, coverage | Tách hàm; thêm kiểm chứng số/biến với local |
| `src/stages/cloud_runner.py` | `core/runner.py` + CLI | Queue, quota, status, estimate | Thêm book/stage accounting, resume |
| `src/stages/data_pack.py`, `units.py` | tham khảo cho `md2chunk` | Metadata, unit | Không copy nguyên; dùng `chunk.v2` |
| `configs/ai.v1.yaml` | `configs/providers.yaml`, `pipeline.yaml` | Free-only, cache, pack | **Đổi budget 3000 → 1000**, reserve 100 |
| `schemas/*.json` | `schemas/` | Chunk/description/qa/run_summary | Hợp nhất chunk.v2; validator mới |
| `docs/CLOUD.md`, `AI_PATH.md` | tài liệu tham khảo | Quy trình cloud | Không copy nguyên văn |

**Sai lệch phải sửa khi port (đã sửa trong code hiện tại, giữ làm kiểm tra hồi quy):**
- `pdf2md_img/configs/ai.v1.yaml` để `daily_request_budget: 3000` → dự án chốt **1.000**.
- `AI_PATH.md` ghi 950, config ghi 3000 → chốt 1.000, reserve 100, soft 900, hard 950; runtime đọc hạn mức thật.
- Danh sách model cũ (`particle-ai/particle-1:free`…) có thể đã chết → chỉ dùng ID sống trong catalog.
- Hai schema chunk khác nhau → chốt `chunk.v2` §6.6.

**Tái dùng từ `pdf2md_kb_package`:** `scripts/kb_triage.py`; `scripts/kb_vnmath.py`; `data/profile`, `data/fontcensus`, `data/decode`, `data/equations`, `data/ocr`; `PLAN_pdf2md_md2chunk_v2.md` (mục tiêu, golden, định nghĩa đạt chuẩn, cấu trúc đầu ra).

### 17.9 Bảng truy vết bảo toàn (nguồn → master)

| Nguồn | Phần | Trong master | Ghi chú bảo toàn |
|---|---|---|---|
| `D:\Wd\PC\Desktop\pdf2md_kb_package\plan.md` (1.386 dòng) | §0–§5 | §1–§5 | Toàn bộ số đo, quyết định, bảng, ngưỡng, golden, V1–V8, cổng phát hành |
|  | §6–§10 | §6–§9 | Kiến trúc, cloud layer, S0–S8, C0–C8 (bổ sung C4 gaps, C5–C8) |
|  | §7–§9 (bảng thay thế tác vụ nặng, ngân sách theo kịch bản, CLI + mã thoát) | §7.12–§7.13, §17.1 | Bảng tác vụ nặng → model free, ước tính request/lịch/dự phòng, CLI và mã thoát (kèm ghi chú mã thoát hiện trạng cần chuẩn hóa) |
|  | §11–§15 | §11–§15, §12 | Lộ trình M0–M6, tiêu chí nghiệm thu, rủi ro, bảo mật, câu hỏi (đã cập nhật trạng thái) |
|  | §16–§17 | §17.8, §18 | Port table + kết luận |
|  | §18 nhật ký | §16 | Tóm gọn theo mốc; bản đầy đủ lưu `docs/plans/plan-2026-12-17.md` khi Build |
| `PLAN_pdf2md_md2chunk_v2.md` (1.696 dòng) | §0–§6 | §3, §4, §6–§8, §10 | Số đo Serway, nguyên tắc, kiến trúc, provider, stage, md2chunk, golden |
|  | §7–§9 | §12, §13, §5 | Lộ trình, rủi ro, định nghĩa 100%/V1–V8 |
|  | §10 (A–F) | §10 | Toàn bộ A–F, bảng so sánh, phát hiện B/C/D/E/F, cổng từng loại |
|  | Phụ lục A–E (721–887) | §17.1–§17.5 | CLI, ledger, font mapping, prompt, schema |
|  | Phụ lục F (888–1358) | §17.6 | F.1–F.5 + chỉ mục mã F.6; mã đầy đủ giữ ở file gốc/`scripts/kb_triage.py` |
|  | Phụ lục G (1359–1696) | §17.7 | Đặc tả VNI/TCVN3/Symbol/hình học/phân số/CLI; mã đầy đủ giữ ở file gốc/`scripts/kb_vnmath.py` |
| `C:\Users\KhongKhang\.opencode\plan\pdf2md-kb-cloud-plan.md` (912 dòng) | Toàn bộ | §1–§17 (tương đương) | Bản 2026-12-11 là tập con của plan.md; khác biệt: ghi chú trạng thái, dòng key, bảng trạng thái 2026-12-13, vài dòng port; file gốc giữ nguyên |
| `C:\Users\KhongKhang\.opencode\plan\plan.md` (cũ, 312 dòng) | Setup-PC | Không trộn | Đã sao lưu `plan-setup-pc.backup.md`; backup giữ nguyên |
| `plan2.md`, `plan3.md`, `bettergi-en-plan.md` | Việc khác | Không trộn | Giữ nguyên, ngoài phạm vi |
| Hiện trạng đo 2026-12-18 | pytest, doctor, catalog, release, qa, audit, eval, profiles, sources | §1.6, §3, §11, §16 | Số đo trực tiếp; artifact gốc không sửa |

---

## 18. Kết luận

Bản master này giữ nguyên đích đến của cả ba kế hoạch tiền nhiệm — **PDF/scan/Office → Markdown có cấu trúc, truy vết trang gốc → chunk/BM25 → tóm tắt & tổng hợp sách mới** — nhưng gom toàn bộ việc còn lại vào **một chiến dịch P0–P8 liên tục, có cổng đo được**. Điểm khác biệt so với các bản trước:

1. **An toàn lên đầu:** `API.txt` và `full_repo.txt` (chứa khóa thật ở dòng 419) bị xóa và khóa bị thu hồi ở P0; không có “xong” nếu còn secret hoặc `doctor` FAIL.
2. **Đo trước khi tuyên bố:** P1 bắt buộc bench vision thật, A7/B8 thật, 30 công thức người duyệt, ngưỡng V3 theo lớp; mọi “100%” phải có artifact.
3. **Đóng đúng nợ chất lượng:** 258 chunk glyph (P3), release/review theo chương + V7 + C4 (P2/P4), 5 tài liệu A–F còn thiếu (P5), 30 câu hỏi vàng + rerank + tóm tắt cloud + chương tổng hợp (P6), diễn tập kill/resume + báo cáo request (P7), nghiệm thu/tái lập/bàn giao (P8).
4. **Không giấu giới hạn:** nút cổ chai thật là người duyệt V7 (~2.300 mục cho Serway) và quyền gửi 18 trang ghi chú viết tay F; nếu thiếu các điều kiện này, chỉ chương có bằng chứng mới được `verified`, phần còn lại giữ `flagged` và báo cáo trung thực — không hạ chuẩn A+B+C.
5. **Không mất gì:** toàn bộ nội dung 3 plan cũ, nhật ký 2026-12-12 → 2026-12-18, đặc tả A–F, V1–V8, số đo, errata nguồn, phụ lục A–G (kèm chỉ mục dòng mã `kb_triage.py`/`kb_vnmath.py`) và bảng port `pdf2md_img` được kế thừa; file gốc và backup Setup-PC được giữ nguyên.

**Việc đầu tiên khi chuyển sang agent Build:** làm P0 (thu hồi/tạo khóa, xóa `API.txt` + `full_repo.txt`, sao lưu plan cũ rồi chép master này vào `D:\Wd\PC\Desktop\pdf2md_kb_package\plan.md`), rồi chạy P1. Không chạy pipeline tốn request trước khi P0 xanh và allowlist vision được chốt bằng bench thật.


