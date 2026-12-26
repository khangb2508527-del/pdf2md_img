# Gói dữ liệu: kế hoạch pdf2md-img + md2chunk, công cụ khám nghiệm và số đo

Mọi số liệu trong gói do chính các script trong `scripts/` tạo ra (chạy trong sandbox, 1 lõi CPU) trên 7 tài liệu bạn đã đưa. File PDF gốc **không** nằm trong gói.

## Cấu trúc

```
PLAN_pdf2md_md2chunk_v2.md      kế hoạch đầy đủ (đọc mục 0 và mục 10 trước)
plan.md                         bản kế hoạch thi hành M0–M6
configs/
  providers.yaml                provider, free-gate, ngân sách request/ngày
  pipeline.yaml                 ngưỡng probe/classify/pack/estimate
  books.yaml                    source_id -> book_id, môn, tiêu đề, ngôn ngữ
src/kb/                         CLI + core + providers + pdf2md (M0)
  cli.py                        doctor, models, quota, probe, plan, status
  core/                         config, paths, schema, ledger, cache, jobs, router
  providers/                    catalog, free-gate, OpenRouter free client
  pdf2md/                       probe S0, classify, structure S1, pages S2, text/math S3,
                                equations S4, figures S5, vision S6, merge S7,
                                fontcensus, ocr (Tesseract tùy chọn), release
  md2chunk/                     chunk C1, index/search C4, qa/verify S8,
                                evaluate (recall@k + kiểm tra công thức), summarize
  importers/                    DOCX/PPTX/EPUB/MD/TXT thuần zipfile + XML/HTML
  batch.py                      chạy lô nhiều tệp, resume theo sha256, report.json/md
  synth.py                      compose chương mới từ nhiều sách, có trích dẫn
schemas/                        profile.v1, run_summary.v1, book.v1, page.v1, equation.v1, chunk.v2
scripts/
  kb_triage.py                  khám nghiệm PDF: inventory, profile, outline, fontcensus, spans, ocrcheck, repair, scan
  kb_vnmath.py                  giải mã chữ Việt mã cũ (VNI), dựng khoảng trắng/thứ tự/phân số theo hình học
  pick_golden.py                chọn 12 trang golden từ profile S0
tests/                          test mock (gate, ledger, cache, client, probe, plan) + golden
tessdata/vie.traineddata        dữ liệu OCR tiếng Việt (bản tessdata_fast của dự án tesseract-ocr), dùng cho `scan` và `ocrcheck`
tessdata/eng.traineddata        tiếng Anh cho OCR mặc định `vie+eng`
tools/tesseract/                Tesseract 5.4.0 portable (win64) + DLL; không cần cài vào PATH
  README.txt                    nguồn, phiên bản, cách `kb` tự tìm
data/
  profile/        <mã>.profile.json|txt  phân loại từng trang; <mã>.outline.txt
  fontcensus/     <mã>.pairs.json|fontcensus.txt  thống kê (font, ký tự) của font ký hiệu
  decode/         giải mã VNI (tỷ lệ âm tiết hợp lệ), sửa ký hiệu Serway, dựng khoảng trắng
  equations/      công thức dựng thành LaTeX + bảng tóm tắt số hàng tự dựng / chuyển vision
  ocr/            đối chiếu OCR với text layer; kết quả OCR 293 trang của CNXHKH
```

## Cài từ Git (Windows và Linux/Zorin OS)

Clone GitHub là **mã nguồn**, không có PDF gốc, thư viện đã dựng, API key, Tesseract portable hoặc các tệp `.traineddata`. Dùng Python 3.10–3.12 đã được CI kiểm tra. Repo dùng object format SHA-256, nên cần bản Git hiện đại hỗ trợ định dạng này.

### Linux / Zorin OS

```bash
sudo apt install git python3 python3-venv tesseract-ocr tesseract-ocr-vie tesseract-ocr-eng tesseract-ocr-osd
git clone https://github.com/khangb2508527-del/pdf2md_img.git
cd pdf2md_img
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e . pytest
python -m kb --help
python -m kb doctor --offline
python -m pytest
python -m kb check-golden
```

Tesseract là tùy chọn: cài các gói OCR nếu cần. Kiểm tra `tesseract --list-langs` có `vie` và `eng`. Nếu binary không nằm trong PATH, đặt `KB_TESSERACT` bằng đường dẫn tuyệt đối. Không cần sao chép `.exe` từ Windows.

### Windows (PowerShell)

```powershell
git clone https://github.com/khangb2508527-del/pdf2md_img.git
cd pdf2md_img
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e . pytest
.\.venv\Scripts\python.exe -m kb --help
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m kb check-golden
```

Các lệnh trên dùng CLI cục bộ; không cần API key để chạy pytest/golden. Golden tổng hợp tự sinh PDF; case PDF thật thiếu sẽ báo bỏ qua, không tính là đạt.

## CLI `kb` (M0)

`kb` chỉ chạy trên Python 3.10+ với `pymupdf`, `pyyaml`, `httpx`, `jsonschema`. Đặt `PYTHONPATH` trỏ vào `src` hoặc dùng `kb.cmd`:

```powershell
$env:PYTHONPATH = "$PWD\src"
python -m kb doctor --offline          # kiểm tra môi trường, key, catalog cache, ledger
python -m kb doctor --online           # thêm /key để đọc hạn mức request/ngày thật
python -m kb models --free --vision --refresh
python -m kb quota --online
python -m kb probe sach.pdf --source-id A_Serway   # S0, 0 request, ghi profile.v1.json
python -m kb plan sach.pdf --dry-run               # ước tính pack/request, 0 request
python -m kb structure serway-9                    # S1, 0 request, dựng book.v1.json
python -m kb pages serway-9                        # S2, 0 request, ghi pages.jsonl
python -m kb text serway-9 --pages 458,68          # S3, 0 request, ghi blocks.jsonl
python -m kb formulas serway-9 --pages 458,68        # S4, 0 request, ghi equations.v1.jsonl
python -m kb figures serway-9 --pages 458,68         # S5, 0 request, cắt hình + caption
python -m kb merge serway-9 --chapters 1-2         # S7 nền, 0 request, ghi library/
python -m kb chunk serway-9                        # C1: chunk.v2, 0 request
python -m kb index serway-9                        # C4: SQLite FTS5/BM25, 0 request
python -m kb search "velocity acceleration" --book serway-9 --k 8 --json
python -m kb show "serway-9:ch02:2.4:0039:20f518"  # in đầy đủ chunk + citation
python -m kb outline physics/serway-9 --chapter 2  # cây chương/mục
python -m kb qa serway-9                           # S8: QA chunk
python -m kb verify serway-9 --no-source           # S8: kiểm content hash
python -m kb audit serway-9                        # QA + verify + quota
python -m kb report serway-9                       # artifact + quota
python -m kb stats                                 # C6: quét library, ghi catalog.json
python -m kb run sach.pdf --book serway-9 --chapters 1-2 --chunk  # S0→S3+S7+C1+C4, 0 request
python -m kb fontmap calibrate serway-9 --pairs data/fontcensus/A_Serway.pairs.json
python -m kb status serway-9                       # tiến độ work.sqlite của sách
python -m kb fontcensus serway-9 --suggest          # S0+: census font + gợi ý map
python -m kb ocr sach-scan --pages 1-20             # OCR Tesseract (nếu đã cài), 0 request
python -m kb import bai-giang.docx --subject physics --chunk   # DOCX/PPTX/EPUB/MD/TXT
python -m kb batch "D:\tai-lieu" --subject physics --dry-run   # xem trước lô
python -m kb batch "D:\tai-lieu" --subject physics             # chạy lô + resume
python -m kb release serway-9                      # auto_clean/flagged/errata/verified từng chương
                                                   # verified cần data/work/<book>/review.v1.json đạt ngưỡng
python -m kb eval serway-9 --k 8                   # recall tự giám sát + công thức
python -m kb summarize serway-9 --offline          # tóm tắt local, 0 request
python -m kb compose tong-hop --query "dao ham" --sources serway-9,hoa-dai-cuong-1 --offline
python -m kb vision serway-9 --mode pages --write-blocks   # vision trang scan → block C1
```

- Key chỉ đọc từ `OPENROUTER_API_KEY` hoặc `data/.openrouter_key` (file cấu hình tường minh). Không đọc `API.txt`/`.env`; nếu các file này nằm trong cây dự án, `kb doctor` báo FAIL `secrets:key_files`. Không commit key.
- Ngân sách mặc định: `daily_limit=1000`, `reserve=100`, `soft_stop=900`, `hard_stop=950`, reset 00:00 UTC. Mỗi lần gửi/retry giữ một suất SQLite nguyên tử trước khi gửi; trần thực tế là giá trị nhỏ hơn giữa `daily_limit-reserve` và `hard_stop`. `max_attempts_per_model=2` là số lần thử tối đa mỗi model (cấu hình cũ `retry_transport` vẫn được chấp nhận). `/key` trả `free_model_daily_requests` sẽ hạ trần runtime; credit USD (`limit_remaining`) không được dùng làm hạn mức request.
- `GET /models` không tính quota. Đã chạy: `doctor`, `models`, `quota`, `probe`, `plan`, `structure`, `pages`, `text`, `formulas`, `figures`, `merge`, `chunk`, `index`, `search`, `show`, `outline`, `qa`, `verify`, `review`, `audit`, `report`, `describe`, `vision`, `bench`, `run`, `fontmap`, `status`.
- Retrieval mặc định BM25/FTS5 (`embedding=off`), 0 request; index nằm ở `library/<môn>/<sách>/index.sqlite`. `kb search` in JSON để Claude Code dùng trực tiếp.
- Font map đã xác nhận đặt ở `configs/fontmaps/<book_id>.yaml`; ký tự chưa xác nhận để `⟦font:char⟧` và bị gắn cờ, không đoán.
- Font tiếng Việt mã cũ (VNI, TCVN3) được giải mã theo span; font bị đổi tên nhưng text layer đã Unicode (Word in PDF) được giữ nguyên thay vì bọc glyph.
- `library/CLAUDE.md` mô tả quy trình `stats → search → show`; `library/catalog.json` do `kb stats` sinh.
- Golden set: `tests/golden/serway-9/golden.json` gồm 12 trang (có trang 458 và 68), tạo lại bằng `python scripts/pick_golden.py`.
- Chạy test: `python -m pytest -q`. Số test/skip và số sách/chunk thật lấy từ `python -m kb doctor --offline --json` (khóa `tests`, `library`), không ghi cứng trong tài liệu.
- **M5**: `kb import` nhận DOCX/PPTX/EPUB/MD/TXT bằng thư viện chuẩn; `kb batch` chạy cả thư mục, giữ trạng thái theo `sha256` trong `data/batch/<lô>/state.json` và xuất `report.json`/`report.md`; `kb release` phát hành `auto_clean`/`flagged`/`errata`, chỉ lên `verified` khi có `review.v1.json` đạt ngưỡng theo lớp tài liệu.
- **M6**: `kb summarize --offline` tóm tắt trích xuất 0 request; `kb compose --offline` tổng hợp chương từ nhiều sách, mỗi ý giữ `chunk_id`, kiểm tra trích dẫn và ghi index BM25 cho sách tổng hợp.
- **Đo chất lượng**: `kb eval <sách>` sinh `data/bench/<sách>/eval.json`. Recall là **tự giám sát** (câu truy vấn sinh từ chunk), dùng bắt hồi quy; kiểm tra công thức chỉ là cấu trúc LaTeX, không chứng minh nội dung đúng. Câu hỏi vàng do người viết đặt ở `tests/golden/<sách>/questions.json` (khóa theo `page`/`section`) và được báo riêng trong `golden`. Số before/after trên 4 sách thật nằm trong `data/bench/agent_report.md`.
- `kb doctor` kiểm tra thêm importer, Tesseract và SQLite FTS5; Tesseract là tùy chọn, thiếu thì OCR ghi `skipped: tesseract_not_found`.

## Dashboard theo dõi

- Sinh lại: `python tools/dashboard.py` → `dashboard.html` (tự chứa, mở trực tiếp bằng trình duyệt) và `data/bench/dashboard_data.json`.
- 8 tab: Tổng quan, Pipeline, Sách, Chất lượng, Hoạt động, Kiến trúc, Vận hành, Bản đồ dự án. Không có tài nguyên ngoài, không gọi mạng.
- Nguồn dữ liệu: `library/catalog.json`, `data/work/*`, `data/bench/*`, `data/logs/*`, `src/kb/*`, `tests/*`, `schemas/*`. Dashboard **không** mở `API.txt`, `.env` hay `data/.openrouter_key`.
- Số liệu là snapshot tại thời điểm sinh; muốn cập nhật thì chạy lại lệnh trên, không tự chạy pipeline.

## Web UI nhập PDF & chạy pipeline

- Chạy server loopback: `python tools/webui.py --open` (mặc định `127.0.0.1:8765`, đổi cổng bằng `--port`). Không có đăng nhập, chỉ nghe loopback; đóng terminal để dừng.
- Giao diện: `/` (KB Ingest Studio) để kéo-thả PDF vào `data/inbox/`, điền `book_id`/tiêu đề/môn/ngôn ngữ, chọn trong 14 tầng local (5 preset: Toàn bộ local, Chỉ đọc PDF, Từ văn bản, Chỉ QA/release, Bỏ chọn), theo dõi tiến độ/log/result, xem sách hiện có và job gần đây. `/dashboard` và `/review` mở hai trang HTML tĩnh cùng tên.
- Mỗi lần chạy là một job trong `data/webui/jobs/<job_id>/` (`job.json` + `pipeline.log`); tầng chạy bằng subprocess `python -m kb <stage>` tuần tự, không gọi `vision`.
- Mã thoát "xong nhưng có cờ" của CLI (`structure`/`text` mã 4, `release`/`qa`/`verify` mã 3) được hiển thị là **cảnh báo** (⚠) và pipeline đi tiếp nếu log không có dòng lỗi CLI; các mã khác hoặc có lỗi CLI là thất bại và dừng job.
- Upload và job chỉ dành cho máy cục bộ; không mở `API.txt`, `.env`, `data/.openrouter_key`.
- Test: `tests/test_webui.py` (upload, validate, API, job lỗi/cảnh báo không treo `running`).

## Source review (HTML tự chứa)

- Sinh lại: `python tools/source_review.py` → `source_review.html` (tự chứa, mở trực tiếp, 0 request) và `data/bench/source_review_data.json`.
- 8 tab: Tổng quan, Mã nguồn (cây file + highlight + anchor dòng), Tìm kiếm (text/regex), Điểm rủi ro (lọc theo mức/loại), Kiến trúc (import graph, import vòng), Test (map file test ↔ module, danh sách chưa phủ), CLI (36 lệnh), Schema & config.
- Quét toàn bộ `src`, `tests`, `tools`, `scripts`, `schemas`, `configs` + `pyproject.toml`, `kb.cmd`, `.gitignore`; không đọc file bí mật. Bộ quét rủi ro tách code/chuỗi/comment bằng `tokenize` để mô tả luật không tự báo chính nó.
- Test: `tests/test_source_review.py` (đủ nhóm file, không lộ bí mật, payload `<` được escape, HTML không tham chiếu ngoài).

## Mã tài liệu

| Mã | File gốc | Loại | Trang |
|---|---|---|---|
| A_Serway | Serway_Physics_for_Scientists_Engineers_Modern_Physics_9th_Ed | sách, font ký hiệu tùy biến | 1622 |
| B_BaiTap_CoHoc_Ch2 | Bài_Tập_Cơ_Học_Chương_2.pdf | PowerPoint, chữ VNI | 14 |
| C_BaiGiang_QuangLuongTu | Bài_Giảng_Quang_Lượng_Tử.pdf | slide Unicode, ảnh, bảng TCVN3 | 91 |
| D1_BaiBao_JCA | 1__SPB-501-Dinh_Van_Phuc__1-7_.pdf | bài báo Word hai cột | 7 |
| D2_BaiBao_CTU | 4972-BÃ_i_bÃ_o-14215-1-10-20230623.pdf | bài báo Word hai cột | 8 |
| E_HoaDaiCuong1 | HOÁ_ĐC_1_GIÁO_TRÌNH.pdf | Word in ra PDF, font bị đổi tên | 203 |
| F_CNXHKH | CNXHKH.pdf | sách chụp từ điện thoại + ghi chú viết tay | 293 |

## Cài đặt và chạy nhanh

```
pip install pymupdf pillow
# Tesseract đã đóng gói sẵn trong tools/tesseract + tessdata (vie/eng/osd).
# Không cần PATH, không cần cài thêm; `kb doctor` sẽ báo [OK] tesseract.
python scripts/kb_triage.py inventory  sach.pdf
python scripts/kb_triage.py profile    sach.pdf --out profile.json
python scripts/kb_triage.py fontcensus sach.pdf --out pairs.json
python scripts/kb_triage.py scan       sach.pdf --lang vie --out scan.jsonl --max-seconds 250   # chạy lại để tiếp tục
python scripts/kb_vnmath.py decode|spaces|frac|text sach.pdf [trang ...]
```

Thư mục `tessdata` trong gói có `vie`, `eng`, `osd` và `configs/` (cần cho đầu ra TSV). `kb` tự đặt `TESSDATA_PREFIX` trỏ vào `tessdata/` và tự tìm `tools/tesseract/tesseract.exe`, nên chạy được ngay trên máy khác khi chép cả package. Nếu muốn dùng bản Tesseract khác, đặt `KB_TESSERACT` trỏ tới file exe. `scan` tự dừng sau `--max-seconds` và chạy lại cùng lệnh sẽ bỏ qua trang đã xong.

## Lưu ý trung thực

- Pipeline đã chạy hết các stage M0→M6 trên 4 sách thật ở đường local (0 request); phần cloud/vision là tùy chọn có free-gate, ledger và cache, không phải điều kiện để dùng kho.
- **Mức nghiệm thu thực tế ~77%**, không phải 100%: xem mục `2026-12-14c` trong `plan.md`. Code/feature đã phủ ~92% nhưng còn thiếu bench vision, 30 công thức/30 câu hỏi do người duyệt, và 3/7 tài liệu M5.
- Kho hiện có 4 sách/2.435 chunk: Serway full 46 chương (**656 hình**), Hóa đại cương, Động học chất điểm, KTCT Mác–Lênin; tất cả có index BM25/FTS5 và `library/catalog.json`.
- Serway còn 166 chunk gắn `unresolved_glyph` (glyph hiếm/nhãn hình chưa xác nhận); Hóa còn 92 chunk do PUA công thức; Động học 5 chunk. Các cờ này được giữ lại để review, không bị che.
- `kb eval` recall đạt 90–100% nhưng là **tự giám sát**, không thay bộ câu hỏi vàng; điểm cấu trúc công thức thấp ở Hóa/Động học là do glyph chưa map, không phải công thức bị cân bằng sai.
- Số hàng công thức "tự dựng" không có nghĩa là đúng; chỉ một số trang đã được đối chiếu bằng mắt (xem mục 10.3 và 10.8 trong plan).
- OCR đã dùng được ngay: Tesseract 5.4.0 portable nằm trong `tools/tesseract/`, dữ liệu `vie+eng+osd` trong `tessdata/`; `kb doctor` báo `[OK] tesseract`. Đã kiểm chứng thật trên một trang KTCT (1.235 ký tự, conf 0,952) và một trang Động học (868 ký tự, conf 0,792), 0 request.
- Importer Office/EPUB đọc XML/HTML cơ bản: giữ heading, đoạn, danh sách, bảng; không dựng lại layout, hình nhúng hoặc công thức Equation Editor.
- Ngưỡng của `ocrcheck` và `scan` rút từ vài chục trang; ngưỡng Serway không dùng được cho loại tài liệu khác (mục 10.3, 10.8).
- Bảng TCVN3 mới có 5 ô đã xác nhận; ký tự chưa có trong bảng ra dạng `⟦tcvn3:X⟧`, không bị đoán.
- `F_CNXHKH.scan_all293.jsonl` do một script phụ có cùng logic với lệnh `scan` tạo ra (chạy trước khi gom thành lệnh); nhãn `cls` được gán lại bằng `classify_ocr` của bản cuối.
- Các file trong `data/` chứa số liệu và đoạn trích ngắn từ tài liệu của bạn (ví dụ 120 ký tự đầu mỗi trang OCR của CNXHKH); chỉ nên dùng cá nhân.
