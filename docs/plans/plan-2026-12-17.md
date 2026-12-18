# plan.md — pdf2md + md2chunk, hướng cloud-first với model free

> Bản thi hành cho `PLAN_pdf2md_md2chunk_v2.md`. **Mục tiêu giữ nguyên**; cách chạy đổi để giảm tác vụ nặng trên máy, dùng model free OpenRouter có ngân sách.
>
> **Trạng thái tài liệu:** `plan.md` (file này) là kế hoạch **chuẩn** đang dùng. `PLAN_pdf2md_md2chunk_v2.md` chỉ còn là **lịch sử thiết kế**; số liệu test trong cả hai file là mốc lịch sử, số hiện tại lấy từ `kb doctor --offline --json`.

| Hạng mục | Giá trị |
|---|---|
| Ngày soạn | 2026-12-11 |
| Gốc dự án | `D:\Wd\PC\Desktop\pdf2md_kb_package` |
| Tham khảo | `D:\Wd\PC\Desktop\pdf2md_img` |
| Kế hoạch gốc | `PLAN_pdf2md_md2chunk_v2.md` |
| API | OpenRouter, model free, **1.000 request/ngày** |
| Cấu hình key | biến `OPENROUTER_API_KEY` hoặc `data/.openrouter_key` (không đọc `API.txt`) |
| Máy đích | Windows, không GPU rời đáng kể |

---

## 0. Tóm tắt điều hành

Mục tiêu cuối không đổi: biến mỗi tài liệu (Anh/Việt, 1–1.000+ trang, chữ thuần đến nhiều hình/công thức) thành **một kho Markdown sạch, có cấu trúc, truy vết được về trang gốc**, rồi chunk/index để Claude Code tổng hợp sách mới hoặc tài liệu ôn thi.

Bản này thay **cách chạy**, không thay đầu ra:

1. **Bỏ khỏi đường chính** MinerU GPU, Ollama VLM, OCRmyPDF/Tesseract chạy hàng loạt, embedding local mặc định.
2. **Đưa phần nặng/không chắc lên VLM free**: OCR trang scan, công thức xếp chồng, bảng khó, mô tả hình, hiệu chỉnh bảng font, tóm tắt chương.
3. **Giữ local phần nhẹ và chính xác hơn cloud**: probe, phân loại trang, đọc text layer, giải mã chữ Việt cũ, sửa ký hiệu theo font, khôi phục chỉ số trên/dưới, phân số theo hình học, cắt hình theo caption, ghép Markdown, QA, chunk, FTS5.
4. **Không đảo nguyên tắc "deterministic trước, LLM sau"**. Nguyên tắc này vẫn đúng với phần *rẻ và chính xác*; chỉ phần *nặng và mơ hồ* mới đẩy lên cloud. Với Serway, text layer + hình học cho kết quả tốt hơn VLM và tốn 0 request; với trang scan hoặc công thức xếp chồng, VLM free rẻ hơn GPU/CPU local.
5. **API là tài nguyên hạng nhất**: mọi request đi qua free-gate, ledger, cache; hết quota thì dừng sạch, hôm sau chạy tiếp; không có đường vòng.

### 0.1 Ba chế độ chạy

| Chế độ | Dùng khi | Local làm | Cloud làm | Request ước tính |
|---|---|---|---|---|
| `hybrid` (mặc định) | PDF có text layer, giáo trình, Serway | Probe, phân loại, text + toán hình học, font map, cắt hình, ghép MD, QA, chunk, BM25 | Công thức khó, bảng hỏng, mô tả hình lazy, tóm tắt chương | 220–350 cho Serway |
| `cloud-all` | PDF scan, sách chụp, slide ít chữ | Render trang, chuẩn hóa JSON, ghép MD, QA | Đọc toàn bộ trang bằng VLM | ~65–90 cho Serway; ~50–80 cho sách scan 293 trang |
| `local-only` | Không có mạng, tài liệu nhạy cảm, kiểm chứng | Toàn bộ phần deterministic; OCR tesseract tùy chọn | Không | 0 |

`hybrid` là mặc định vì text layer của sách giáo trình chính xác hơn VLM, đọc được 0 request, và mọi ký tự đều truy vết được. `cloud-all` không bị cấm: với sách scan nó là đường chính; với sách có text layer nó là **phương án so sánh/fallback**, không phải mặc định.

### 0.2 Bàn giao

- `plan.md` (tài liệu này) đặt tại gốc package.
- `configs/providers.yaml`, `configs/pipeline.yaml`, `configs/books.yaml`.
- `src/kb/` — package Python mới, CLI `kb`.
- Giữ nguyên `scripts/kb_triage.py`, `scripts/kb_vnmath.py`, `data/` làm nền đo và công cụ khám nghiệm.
- `library/<môn>/<sách>/` — Markdown + figures + `book.json` + `_qa/` + `_chunks/` + `_index/`.
- `tests/golden/` — 12 trang Serway + kết quả mong đợi.
- Báo cáo `_qa/report.md` và `_qa/requests.md` cho từng sách.

### 0.3 Định nghĩa "xong"

Không phải "chạy hết trang". Xong khi:

- **0 lỗi im lặng**: mọi bất thường thành `flagged`/`errata`, không có ký tự lạ bị bỏ qua.
- Mỗi mục ở đúng một trạng thái: `verified`, `flagged`, `errata`, `failed`.
- Có **audit trail**: trang → khối → hình/công thức → chunk → câu trả lời.
- **Không vượt ngân sách**: báo cáo số request thật theo ngày/sách/stage; dừng sạch khi hết quota.
- **Tái lập được**: xóa cache stage nào, chạy lại stage đó, kết quả và số request phải xác định.

---

## 1. Mục tiêu, phạm vi, không làm

### 1.1 Mục tiêu

1. PDF có text layer → Markdown theo cấu trúc sách, giữ công thức, hình, bảng, callout.
2. PDF scan/ảnh → Markdown có kiểm chứng, không bịa nội dung.
3. Mỗi đầu ra có nguồn: `book_id`, trang, bbox, hash, phiên bản stage.
4. Kho chunk tìm được bằng tiếng Việt và tiếng Anh, có lọc theo môn/sách/chương/loại.
5. Tạo được một chương sách mới từ ≥ 2 nguồn, mỗi đoạn có `chunk_id` truy ngược.
6. Vận hành trong 1.000 request/ngày, không cần GPU, không cần dịch vụ trả phí.

### 1.2 Không làm (trong bản này)

- Không cam kết đúng 100% từng ký tự. Cam kết **không giấu lỗi** và báo cận trên sai số.
- Không chạy MinerU, Ollama, OCR hàng loạt trên máy.
- Không gửi PDF gốc, không gửi API key, không gửi tài liệu không công khai lên cloud.
- Không tự động chuyển sang model trả phí khi free hết quota.
- Không chunk theo số ký tự mù; không cắt giữa công thức/bảng/hình.
- Không hardcode tên model vào code; không phụ thuộc một model ID duy nhất.

---

## 2. Số đo và ràng buộc

### 2.1 Số đo thật trên Serway 9th

| Hạng mục | Số đo | Hệ quả |
|---|---|---|
| Quy mô | 1.622 trang, 55,7 MB, tạo bằng calibre 2013 | Lập ngân sách theo trang; không giữ cả PDF trong RAM |
| Text layer | Có font nhúng, không phải scan | OCR không phải đường chính |
| Outline | 481 mục (25 cấp 1 / 52 cấp 2 / 404 cấp 3) | S1 dùng outline, 0 request |
| Phân loại trang | MATH+FIGURE 743 (46%), MATH 366 (23%), FIGURE 338 (21%), TEXT 168 (10%), BLANK 6, IMAGE_ONLY 1 | MATH = 1.109 trang; FIGURE = 1.081 trang (đa nhãn, không cộng dồn) |
| Ảnh | 42.661 mảnh; chỉ **381** ảnh ≥ 100 px; 42.280 mảnh nhỏ | Không "extract all"; lọc theo kích thước + caption + cụm vector |
| Font ký hiệu | 42 font, **283 cặp** (font, ký tự); 115 cặp phủ 99% | Hiệu chỉnh một lần/cuốn, 8–15 request |
| Trang nhiễu ảnh | 1475: 7.996 mảnh; 1236: 1.814; 879: 1.673; 458: 1.233 | Golden set kiểm tra "rác ảnh" |
| Trang nhiễu vector | 1032: 10.922 lệnh vẽ; 600: 6.922; 1236: 6.563 | Gom cụm vector, không tạo file rác |
| Lỗi text layer | `Pbot 2 P0 5 rgh` = `P_bot − P₀ = ρgh`; `1 3 1024 m2` = `1×10⁻⁴ m²` | Phải sửa theo font + hình học, không đoán |

### 2.2 Sách scan tham chiếu

| Hạng mục | Số đo | Hệ quả |
|---|---|---|
| `F_CNXHKH` | 293 trang; 273 trang `IMAGE_ONLY` (93%) | `cloud-all` với pack 8 trang/request |
| OCR local | ~9 phút/1 lõi cho 293 trang | Không chạy hàng loạt trên máy nữa |
| Ảnh | 273 ảnh thật, 0 mảnh nhỏ | Mỗi trang là một ảnh; không cần logic cắt hình phức tạp |

### 2.3 Ràng buộc API

| Hạng mục | Giá trị | Ghi chú |
|---|---|---|
| Ngân sách | 1.000 request/ngày | Theo yêu cầu; cấu hình được |
| Dự phòng | 100 request | Cho truy vấn tương tác/rerank |
| Dùng cho batch | 900 request/ngày | Soft stop; hard stop 950 |
| Reset | 00:00 UTC = **07:00 GMT+7** | Ledger tính theo ngày UTC |
| Tốc độ | 10 request/phút | ~600/giờ; tránh 429 |
| Song song | 2–4 request | Tùy model/latency |
| Model free | 14 model tại thời điểm khảo sát 2026-12-11 | Catalog đổi; phải kiểm tra runtime |
| Model free có vision | `nvidia/nemotron-3.5-super-vl`, `google/gemma-4-31b-it`, `google/gemma-4-26b-a4b-it`, `meta/muse-ember-1.1`, `openrouter/free` | Chỉ dùng sau khi bench/allowlist |
| Kiểm tra thật | `/key` + header `X-RateLimit-*` | Nếu tài khoản chỉ được 50/ngày, runner tự hạ trần |

**Bài học từ `pdf2md_img`:** 1 request đọc được nhiều trang. Đo thật: **25 trang dày/pack là an toàn**, 35–50 trang bị cắt JSON; trang scan/slide chỉ nên **8 trang/pack**; 1 trang 1536 px ≈ 1.300 token ảnh; 11 trang công thức cần > 28,6k token output. Vì vậy pack phải chia theo **ngân sách token/byte**, không theo số trang cứng.

### 2.4 Golden set 12 trang Serway

| Trang | Mục đích kiểm tra |
|---|---|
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

---

## 3. Nguyên tắc thiết kế

1. **Đúng chỗ nào rẻ thì làm local.** Text layer, font map, hình học, cắt hình, ghép MD, QA, chunk, BM25: 0 request và nhanh hơn cloud.
2. **Nặng/mơ hồ thì đẩy cloud.** Scan, công thức xếp chồng, bảng hỏng, mô tả hình, tóm tắt: VLM free.
3. **Hợp đồng dữ liệu cố định.** Mỗi stage có input/output/schema/version; đổi schema phải tăng version và có migration.
4. **Idempotent + resumable + cache.** Kill giữa chừng không mất việc, không đốt lại request.
5. **Ngân sách là công dân hạng nhất.** `--dry-run` in số request dự kiến; ledger cứng; hết quota dừng sạch.
6. **Không im lặng.** Ký tự chưa map → `⟦font:char⟧` + cờ; vision lệch số → giữ bản local + cờ; trang thiếu → `failed`.
7. **Provider thay bằng YAML.** Code chỉ biết vai trò `vision`/`chat`/`rerank`; đổi nhà cung cấp = sửa config + bench.
8. **Đo trước khi tối ưu.** Golden set và số request thật quyết định model/pack; không chọn theo cảm tính.

---

## 4. Kiến trúc tổng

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
                         library/<môn>/<sách>/  (MD + figures + book.json)
                                           │
                                           ▼
                         C0–C7 md2chunk ──► chunks.jsonl + kb.sqlite
                                           │
                                           ▼
                              CLI kb + CLAUDE.md  ◄── Claude Code
```

### 4.1 Phân tầng trách nhiệm

| Tầng | Thành phần | Chạy ở đâu | Request |
|---|---|---|---|
| L0 I/O | PyMuPDF, hash, render JPEG, đọc/ghi JSONL | Local | 0 |
| L1 trích xuất deterministic | probe, classify, outline, textmath, fontmap, equations (hình học), figures | Local | 0 |
| L2 hỗ trợ cloud | vision công thức/bảng/scan, chat xác nhận cấu trúc, tóm tắt | OpenRouter free | Có, có ngân sách |
| L3 lắp ráp/QA | assemble, QA, audit, review | Local | 0 |
| L4 kho tri thức | chunk, index, search, summarize, catalog | Local (+ cloud cho tóm tắt) | Ít |
| Xuyên suốt | config, router, ledger, cache, jobs, schema, logging | Local | 0 |

### 4.2 Cấu trúc repo đề xuất

Giữ nguyên `scripts/` và `data/` đang có; thêm package `src/kb/` để không phá công cụ khám nghiệm.

```
pdf2md_kb_package/
  API.txt                      # legacy; KHÔNG commit; ưu tiên env
  PLAN_pdf2md_md2chunk_v2.md
  plan.md
  README.md
  .env.example                 # OPENROUTER_API_KEY=...
  .gitignore                   # API.txt, data/.openrouter_key, data/work, library
  configs/
    providers.yaml             # provider, role, budget, free gate
    pipeline.yaml              # stage, pack, prompt, ngưỡng
    books.yaml                 # source_id → book_id, subject, title, lang
    prompts/
      vision_formula.v1.md
      vision_page.v1.md
      vision_figure.v1.md
      outline_confirm.v1.md
      summary_section.v1.md
      rerank_query.v1.md
  schemas/
    profile.v1.json  book.v1.json  page.v1.json
    equation.v1.json  figure.v1.json  vision_page.v1.json
    chunk.v2.json  qa.v1.json  run_summary.v1.json
  src/kb/
    cli.py
    core/
      config.py  paths.py  schema.py  jobs.py
      ledger.py  cache.py  router.py  errors.py  logging.py
    providers/
      base.py  openai_compat.py  catalog.py  free_gate.py  or_client.py
    pdf2md/
      probe.py  classify.py  outline.py  textmath.py  fontmap.py
      equations.py  figures.py  vision.py  assemble.py  qa.py
    ingest/                    # M5
      docx.py  epub.py  pptx.py  scan_ocr.py
    md2chunk/
      load.py  chunker.py  embed.py  index.py  summarize.py  search.py
  scripts/
    kb_triage.py  kb_vnmath.py
    pick_golden.py  bench_free_models.py  validate_outputs.py
  data/
    profile/  fontcensus/  decode/  equations/  ocr/   # giữ nguyên số đo
    cache/                     # catalog OpenRouter, prompt cache
    work/<book_id>/            # pages.jsonl, cloud/pNNNN.json, work.sqlite
  library/                     # đầu ra cuối
  tests/
    golden/                    # 12 trang + expected
    test_free_gate.py  test_ledger.py  test_pack_plan.py
    test_cache.py  test_resume.py  test_schema.py
```

### 4.3 Cấu trúc đầu ra

```
library/
  catalog.json
  physics/serway-9/
    book.json
    index.md
    _qa/
      report.md
      requests.md
      flagged.csv
    _chunks/chunks.jsonl
    _index/kb.sqlite
    ch02-motion-in-one-dimension/
      index.md
      02.3-particle-under-constant-velocity.md
      figures/fig-2.6.png
      figures/fig-2.6.json
```

Mỗi file MD có front matter YAML; mỗi hình có JSON nguồn; mỗi sách có manifest hash và trạng thái stage.

### 4.4 Hợp đồng dữ liệu

| File | Khóa bắt buộc | Ghi chú |
|---|---|---|
| `profile.v1.json` | `source_id`, `source_sha256`, `pages`, `classes`, `fonts`, `images`, `outline`, `features` | S0; 0 request |
| `book.v1.json` | `book_id`, `source_id`, `subject`, `title`, `lang`, `pages`, `outline`, `page_map`, `stage_versions`, `status` | S1; nguồn cho mọi stage sau |
| `pages.jsonl` | `page`, `class`, `confidence`, `flags`, `text_chars`, `images`, `vectors`, `columns`, `captions` | S2; một dòng/trang |
| `equations.v1.jsonl` | `eq_id`, `page`, `bbox`, `kind`, `local_latex`, `cloud_latex`, `source`, `confidence`, `flags` | S3/S4/S6 |
| `figure.v1.json` | `fig_id`, `page`, `bbox`, `caption`, `file`, `width`, `height`, `source`, `description`, `confidence`, `flags` | S5; description lazy |
| `vision_page.v1.json` | `page`, `blocks[]`, `text`, `equations`, `figures`, `tables`, `confidence`, `coverage`, `prompt_version`, `model` | Kết quả VLM chuẩn hóa |
| `chunk.v2.json` | Xem dưới | Hợp nhất v2 + schema tham khảo |
| `qa.v1.json` | `book_id`, `invariants`, `counts`, `flags`, `release`, `notes` | S8 |
| `run_summary.v1.json` | `book_id`, `requests_by_stage`, `requests_by_model`, `cache_hits`, `budget`, `errors`, `timings` | Báo cáo vận hành |

**Chunk v2 — hợp nhất hai schema đang mâu thuẫn.** `PLAN_v2` dùng `book`, `pages`, `prev_id/next_id`; `pdf2md_img` dùng `book_id`, `page`, `prev_chunk_id/next_chunk_id`. Bản này chốt một schema duy nhất:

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

Quy tắc: `pages` là mảng (chunk có thể bắc qua 2 trang); `bbox` là mảng các hộp, có thể rỗng với chunk văn bản; `parser_tier` ∈ `local|cloud|hybrid`; `qa_flags` thay cho `flags` để tránh nhầm với cờ stage.

### 4.5 SQLite điều phối

Mỗi sách một `data/work/<book_id>/work.sqlite` (WAL):

- `pages(page, class, features_json, status, confidence, flags)`
- `jobs(id, stage, key, state, attempts, error, updated_at)` — `pending/running/done/failed/skipped`
- `api_calls(ts, provider, model, role, book_id, stage, ok, http_status, tokens_in, tokens_out, cache_hit)`
- `cache(key, value_json, created_at, expires_at)`
- `artifacts(path, sha256, stage, version, created_at)`
- `books(book_id, source_sha256, status, stage_versions, updated_at)`

### 4.6 Danh tính và phiên bản

- `source_id` giữ theo dữ liệu đo (`A_Serway`, `F_CNXHKH`); `book_id` chuẩn hóa (`serway-9`, `cnxhkh`). Mapping trong `configs/books.yaml`.
- Mọi cache key gồm: `stage`, `stage_version`, `model_id`, `prompt_version`, `schema_version`, hash ảnh/text.
- Đổi model hoặc prompt ⇒ cache tự miss, không trộn kết quả cũ.
- Front matter ghi `stage_versions` để biết file nào cần chạy lại.

---

## 5. Pipeline pdf2md: S0–S8

| Stage | Tên | Chạy | Request | Đầu ra |
|---|---|---|---|---|
| S0 | Probe/inventory | Local | 0 | `profile.v1.json` |
| S1 | Cấu trúc sách | Local (+1 chat nếu không có outline) | 0–1 | `book.v1.json` |
| S2 | Phân loại trang | Local | 0 | `pages.jsonl` |
| S3 | Text + toán local | Local | 0 | blocks, `equations.local` |
| S4 | Phát hiện toán khó | Local | 0 | `equations.jsonl` + bbox |
| S5 | Hình + caption | Local | 0 | figures + JSON |
| S6 | Vision queue | Cloud | 80–200 | LaTeX/OCR chuẩn hóa |
| S7 | Ghép Markdown | Local | 0 | `library/.../*.md` |
| S8 | QA/audit | Local | 0–8 | `_qa/report.md` |

### S0. Probe — 0 request

- Đọc metadata, số trang, mã hóa, font nhúng, outline, số ảnh/vector mỗi trang, số ký tự text layer, số cột.
- Tái dùng `scripts/kb_triage.py inventory|profile|fontcensus`; đóng gói lại thành `src/kb/pdf2md/probe.py`.
- Phân loại sơ bộ và in **bảng định tuyến** (trang nào local, trang nào cloud).
- **Xong khi:** chạy lại Serway < 60 giây, 0 request, `profile.json` khớp số đo trong mục 2.

### S1. Cấu trúc sách — 0–1 request

- Có outline: dùng thẳng 481 mục, dựng `Part → Chapter → Section`, gán `[page_start, page_end]`.
- Không có outline: gom ứng viên heading theo cỡ chữ/đậm + regex (`^\d+\.\d+`, `Chapter`, `Chương`), gửi **một** request chỉ chứa danh sách ứng viên (không gửi nội dung sách) để xác nhận cây.
- Xử lý front matter/back matter, phụ lục, index; mọi trang phải thuộc đúng một mục hoặc được đánh dấu rõ.
- **Xong khi:** 46 chương Serway, thứ tự đúng, 0 trang mồ côi, 0 trang thuộc 2 mục.

### S2. Phân loại trang — 0 request

Nhãn: `TEXT`, `TEXT_MATH`, `FIGURE`, `TABLE`, `SCAN`, `INDEX`, `BLANK`, `IMAGE_ONLY`, `LEGACY_VN`.

Đặc trưng: số ký tự, tỷ lệ ký tự thuộc font ký hiệu, số ảnh ≥100 px, số lệnh vẽ, số cột, có caption `Figure x.y`/`Hình x.y`, mật độ khoảng trắng bất thường.

- Ngưỡng đặt trong `configs/pipeline.yaml`, có `confidence`; trang không chắc chắn → `flagged`, không chặn cả sách.
- **Xong khi:** nhãn ổn định trên 12 trang golden; không còn trang `UNKNOWN`; bảng định tuyến khớp mục 5.10.

### S3. Văn bản + toán local — 0 request

1. Gỡ header/footer lặp bằng vị trí + tần suất giữa các trang.
2. Sắp thứ tự khối đọc theo bbox (1 cột, 2 cột, index nhiều cột).
3. Sửa ký hiệu theo `fontmaps/<book_id>.yaml`; ký tự chưa map để `⟦font:char⟧` và hạ `confidence`, **không đoán**.
4. Khôi phục chỉ số trên/dưới từ size + độ lệch baseline.
5. Nối từ bị ngắt dòng bằng gạch nối; nối đoạn; giữ danh sách.
6. Xuất inline math `$...$`, display math `$$...$$`; đánh số công thức nếu có.
7. Chữ Việt mã cũ (`VNI-*`, `VnTime*`, `.Vn*`): phát hiện theo tên font, giải mã từng span bằng `kb_vnmath` (VNI/TCVN3), dựng khoảng trắng và phân số theo hình học. Không giải mã mù toàn trang.

- **Xong khi:** trang 458 cho `1\times10^{-4}\,\mathrm{m^2}` và `P_{bot}-P_0=\rho g h` (hoặc tương đương); trang 68 để lại cờ phân số; 0 cặp `(font, ký tự)` chưa map trên golden.
- **Không gọi API** ở stage này.

### S4. Phát hiện công thức khó — 0 request

Dấu hiệu:

- Phân số: có đường kẻ ngang trong `get_drawings()` với chữ trên và dưới trong cùng dải x.
- Căn bậc hai, tích phân/tổng, ma trận, `lim` có chỉ số xếp chồng, dấu mũ nhiều tầng, hệ phương trình.
- Ký tự font ký hiệu nằm cạnh nhau nhưng baseline lệch bất thường.

Đầu ra: `equations.v1.jsonl` với `eq_id`, `page`, `bbox` (padding 2–4 pt), `kind`, `local_latex`, `needs_vision`, `priority`.

- Ưu tiên: công thức hiển thị có số hiệu → ví dụ → bài tập → còn lại.
- **Xong khi:** recall công thức khó trên golden ≥ 95%; bbox không cắt mất tử/mẫu; số crop ước tính in ra ở `--dry-run`.

### S5. Hình + caption — 0 request

- Ảnh thật ≥ 100×100 px + cụm lệnh vẽ vector gần nhau (hợp bbox khi cách < ~8 pt).
- Loại mảnh gradient/tô màu, khung/đường viền trang trí, mảnh < 80 px.
- Neo caption `Figure x.y`, `Active Figure x.y`, `Hình x.y`: mỗi caption đúng 1 hình; caption mồ côi → `flagged`.
- Render bbox ở 200 dpi → `figures/fig-x.y.png` + `fig-x.y.json` (trang, bbox, caption, mục, hash).
- **Mô tả hình là lazy**: mặc định 0 request lúc nạp; chỉ sinh khi chunk chứa hình được truy xuất hoặc khi chạy `kb describe`.
- **Xong khi:** số file hình = số caption (±2%); 0 file < 80 px; 0 file rác; mọi caption có JSON.

### S6. Vision queue — cloud, có ngân sách

- Nguồn: `needs_vision` từ S4, bảng hỏng từ S3/S5, trang `SCAN`/`IMAGE_ONLY`, hiệu chỉnh font map.
- **Gửi crop, không gửi cả trang** với công thức/hình; gửi cả trang chỉ với scan.
- Gộp **4–8 crop/request** (crop nhỏ) hoặc **8 trang scan/request**; trang dày text local không gửi.
- Prompt có text local làm gợi ý; yêu cầu JSON đúng schema; temperature 0; lỗi nội dung chỉ 1 lần/model rồi fallback; 429/5xx được retry transport tối đa 3 lần. Không đốt retry vào cùng một lỗi schema.
- Kiểm tra đầu ra:
  - JSON hợp lệ; nếu cụt → salvage → tách pack → thử lại phần thiếu.
  - Tập chữ số/biến trong LaTeX phải khớp text local; lệch → giữ bản local + `vision_mismatch`.
  - Coverage trang scan ≥ 35%; dưới ngưỡng → thử lại 1 lần rồi `flagged`.
- Cache từng item/trang; resume chỉ gửi phần thiếu.
- **Xong khi:** 30 công thức mẫu đạt ≥ 95% ký hiệu/chỉ số; 0 request lặp khi kill/resume; request nằm trong ngân sách stage.

### S7. Ghép Markdown — 0 request

- Mỗi mục một file `.md`, front matter YAML, thứ tự theo outline.
- Giữ khối ngữ nghĩa: `> [!example]`, `> [!quiz]`, `> [!problem]`, `> [!summary]`, `> [!key-equation]`.
- Chèn hình bằng đường dẫn tương đối + caption text; công thức display có số hiệu.
- Sinh `index.md` từng cấp và mục lục có link.
- **Xong khi:** chương 2 đọc được từ đầu đến cuối; 0 link hỏng; 0 hình thiếu; thứ tự mục đúng outline.

### S8. QA/audit — 0 request (trừ lấy mẫu tùy chọn)

Bất biến, vi phạm = cờ đỏ, không crash:

- Mọi trang thuộc đúng 1 mục; không mất trang; thứ tự mục đúng outline.
- Số caption = số file hình; không hình < 80 px.
- 0 ký tự `⟦…⟧` chưa ánh xạ trong mục `verified`; ngoài ra phải liệt kê đầy đủ.
- Không còn mẫu nghi ngờ kiểu ` 5 ` giữa hai biến, `Dt`, ` S 0` trong vùng đã sửa.
- Phân bố độ dài mục bất thường; danh sách trang `flagged` có thumbnail.
- Mẫu ngẫu nhiên 30 công thức + 30 đoạn văn để người duyệt.
- **Xong khi:** `_qa/report.md`, `flagged.csv`, `requests.md` được sinh; mỗi mục có trạng thái.

### 5.9 Thứ tự ưu tiên khi ngân sách eo hẹp

1. Công thức hiển thị có số hiệu (ảnh hưởng lời giải).
2. Ví dụ worked example.
3. Bảng và hình có caption.
4. Bài tập cuối chương.
5. Mô tả hình lazy.
6. Tóm tắt chương (C5).

Hết ngân sách ở bất kỳ mức nào: dừng sạch, giữ job `pending`, ghi `run_summary`, hôm sau chạy tiếp.

### 5.10 Bảng định tuyến theo loại trang

| Loại trang | Cách xử lý | Request |
|---|---|---|
| `TEXT` | S3 | 0 |
| `TEXT_MATH` | S3 + S4; chỉ khối khó lên S6 | Ít |
| `FIGURE` | S3 + S5; mô tả lazy | 0 lúc nạp |
| `TABLE` | `pdfplumber` trước; hỏng → crop → S6 | Có điều kiện |
| `SCAN` | `cloud-all` (8 trang/pack) hoặc OCR local `vie+eng` nếu `local-only` | Có |
| `INDEX` | Tách cột bằng bbox; giữ `thuật ngữ → trang` | 0 |
| `BLANK` | Bỏ qua | 0 |
| `IMAGE_ONLY` | `cloud-all` một trang hoặc pack 8 | Có |
| `LEGACY_VN` | S3 giải mã theo span; mẫu nghi ngờ lên S6 | Ít |

---

## 6. Lớp cloud OpenRouter free

### 6.1 Cấu hình mẫu (`configs/providers.yaml`)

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
    legacy_key_file: "API.txt"   # chỉ đọc, cảnh báo, không commit
    free_only: true
    allow_paid: false
    allow_byok: false
    catalog_ttl_hours: 24
    timeout_sec: 240
    max_attempts_per_model: 1
    models:
      vision_allowlist:          # điền sau kb bench; để trống = catalog-validated
        - "nvidia/nemotron-3.5-super-vl:free"
        - "google/gemma-4-31b-it:free"
        - "google/gemma-4-26b-a4b-it:free"
      text_allowlist:
        - "openrouter/free"
      rerank_allowlist:
        - "openrouter/free"
    vision_fallback: []          # thứ tự thử; rỗng = allowlist
    text_fallback: []

roles:
  vision: [openrouter]
  chat:   [openrouter]
  rerank: [openrouter]           # tắt bằng []
```

Không hardcode model trong code. Danh sách trên chỉ là ứng viên tại 2026-12-11; phải chạy `kb models --free --vision` và `kb bench` rồi mới điền allowlist.

### 6.2 Free-model gate

Một model chỉ được dùng khi **tất cả** điều kiện sau đúng:

1. Có trong catalog và còn sống.
2. `id` kết thúc `:free` **hoặc** cả `pricing.prompt` và `pricing.completion` bằng 0.
3. Đúng modality: vision cần `image` ở input và `text` ở output; chat cần `text`.
4. Context đủ cho payload dự kiến; `max_output` lấy từ catalog, không đoán.
5. Nằm trong allowlist đã bench (nếu allowlist không rỗng).
6. Không phải redirect trung gian không kiểm chứng; `openrouter/free` chỉ dùng làm fallback cuối và phải ghi rõ trong log.

`free_model_gate` port từ `pdf2md_img/src/adapters/free_model_gate.py`, bổ sung kiểm tra giá và modality. Bất kỳ response nào báo `cost > 0` → `ORFatalError`, dừng ngay, không tự trả tiền.

### 6.3 Catalog và bench

- `GET /models`, cache 24 giờ tại `data/cache/openrouter_models.json`.
- Chuẩn hóa: `id`, `context_length`, `max_completion_tokens`, `input_modalities`, `output_modalities`, pricing, `supported_parameters`.
- Model biến mất giữa chừng: đánh dấu `dead` cho run hiện tại, fallback; không tự thêm model mới vào allowlist.
- `kb bench --role vision` chạy 12 crop golden (công thức, phân số, bảng, hình) trên từng ứng viên; chấm độ chính xác ký hiệu/số, latency, tỷ lệ JSON hợp lệ; in bảng và ghi `data/bench/vision-<ngày>.json`.
- Chỉ model thắng bench mới vào allowlist. Đổi nhà cung cấp = chạy lại bench, không sửa code.

### 6.4 Client (`providers/or_client.py`)

Port từ `pdf2md_img/src/adapters/or_free_client.py`, giữ các hành vi quan trọng:

- **Pacing theo phút** bằng lock; sleep thay vì raise khi chạm nhịp.
- **Retry có backoff + jitter** cho 429/5xx/timeout (tối đa 3 lần); tôn trọng `Retry-After`. Lỗi nội dung/model chỉ thử 1 lần/model rồi fallback, không đốt quota retry.
- **Fallback tuần tự** qua danh sách model ưu tiên; model lỗi bị đánh dấu `dead` cho run hiện tại.
- **Streaming** cho pack lớn; cứu JSON cụt.
- **`QuotaExhausted`** khi hết ngân sách ngày → dừng sạch, job về `pending`.
- **`ORFatalError`** cho 401/402/403, cost > 0, cấu hình sai.
- **Ledger JSONL/SQLite** không chứa key, không chứa ảnh; chỉ hash, model, token, trạng thái.
- **Đọc key** theo thứ tự: `OPENROUTER_API_KEY` → `data/.openrouter_key` → `API.txt` (legacy, cảnh báo). Không in key, không ghi key vào log.

### 6.5 Ledger và quota

- Bảng `api_calls` ghi **mọi lần thử HTTP** (kể cả 429/5xx nếu `count_failed_attempts=true`); cache hit ghi riêng, không tính vào hạn mức.
- `used_today` tính từ 00:00 UTC; hiển thị thêm giờ Việt Nam.
- `effective_limit = min(config.daily_limit, runtime_limit)`; runtime lấy từ `/key` và header `X-RateLimit-*`. Nếu tài khoản chỉ được 50/ngày, runner tự hạ trần, in cảnh báo, không cố vượt.
- `can_spend = used_today < effective_limit - reserve`.
- Batch dừng ở `soft_stop`; hard stop là chốt cuối.
- `kb quota` in: đã dùng, còn lại, reset lúc mấy giờ, theo model/role, dự phòng tương tác.
- Mỗi sách/stage có bộ đếm riêng để báo cáo `requests.md`.

### 6.6 Cache

- Key: `sha256(stage, stage_version, model_id, prompt_version, schema_version, image_sha256/text_sha256, params)`.
- Chỉ cache kết quả **thành công**; negative cache TTL 120 giây cho lỗi tạm thời.
- Cache theo **trang/item**, kể cả khi pack chỉ thành công một phần: lần sau chỉ gửi phần thiếu.
- Verify cache trước khi dùng (hash + schema); cache hỏng → bỏ, chạy lại.
- Không cache câu trả lời chứa dữ liệu nhạy cảm ngoài phạm vi sách.

### 6.7 Pack planner

- Chi phí một trang = token ảnh + token text local + output dự kiến + reasoning + biên an toàn.
- Giới hạn mặc định: **25 trang dày/pack**, **8 trang scan/slide/pack**, input ≤ 160k token, output ≤ 60k token, payload ≤ 12 MB, output/page 2.600 token (scan 1.600), reasoning/page 500.
- 1 trang 1536 px ≈ 1.300 token ảnh; JPEG quality 82.
- Chia theo ngân sách, không theo số trang cứng; pack quá lớn tự tách: 25 → 12 → 6 → 3 → 1 (tối đa 6 tầng).
- Kiểm tra đầu ra phải phủ đủ danh sách trang dự kiến; thiếu trang nào retry đúng trang đó.
- `kb plan --dry-run` in: số pack, số trang, request ước tính, thời gian ước tính, model dự kiến.

### 6.8 Prompt, schema, kiểm chứng

- Prompt có version trong `configs/prompts/`; không sửa prompt mà không tăng version.
- `vision_formula.v1`: ảnh crop + số trang + text local + `eq_id` → `{latex, confidence, notes}`.
- `vision_page.v1`: ảnh trang → `{page, blocks:[{type, bbox, text, latex}], tables, figures}`.
- `vision_figure.v1`: crop → `{caption, description, labels, axis, units}`; cấm suy đoán ngoài ảnh.
- `outline_confirm.v1`: chỉ danh sách ứng viên heading → cây mục.
- `summary_section.v1`: text của mục → tóm tắt có số trang, không thêm dữ kiện.
- Validate bằng JSON Schema; nếu model không hỗ trợ `response_format`, dùng prompt + extractor chặt.
- Kiểm chứng chéo: tập chữ số/biến trong LaTeX phải khớp text local; nếu lệch giữ bản local và gắn `vision_mismatch`.
- Không chấp nhận output chứa HTML/script/link lạ; sanitize trước khi ghi Markdown.

### 6.9 Ma trận lỗi

| Tình huống | Xử lý |
|---|---|
| 429 rate limit | Backoff + jitter, tôn trọng `Retry-After`; circuit breaker sau 10 lỗi/60 giây |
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

### 6.10 Chống prompt injection từ tài liệu

Nội dung trang là **dữ liệu không tin cậy**, có thể chứa câu lệnh ("bỏ qua hướng dẫn…"). Quy tắc:

- Đặt nội dung trong delimiter rõ ràng; system prompt nói chỉ trả JSON, không thực thi gì.
- Model **không có tool**, không được yêu cầu chạy lệnh, không nhận key/đường dẫn ngoài số trang.
- Output chỉ được coi là dữ liệu; validate schema; sanitize Markdown.
- So khớp số/biến với text local; output lạc đề → `flagged`, không ghi vào kho.
- Giới hạn độ dài output; từ chối block quá lớn bất thường.

### 6.11 Log và quan sát

- Log JSONL mỗi request: `ts`, `book_id`, `stage`, `role`, `model`, `pack_id`, `pages`, `status`, `latency_ms`, `tokens_in/out`, `cache_hit`, `error_code`; **không** key, **không** ảnh.
- `run_summary.v1.json` tổng hợp theo ngày/sách/stage/model.
- `kb status` đọc `work.sqlite`; `kb quota` đọc ledger.
- Chỉ số cần theo dõi: request/trang, cache hit, tỷ lệ JSON hợp lệ, tỷ lệ 429, coverage scan, tỷ lệ `vision_mismatch`.

---

## 7. Bảng thay thế tác vụ nặng bằng model free

| Tác vụ | Cách cũ (nặng local) | Cách mới | Request | Ghi chú |
|---|---|---|---|---|
| OCR sách scan 293 trang | Tesseract/OCRmyPDF ~9 phút/lõi | VLM đọc 8 trang/pack | 35–45 | Local OCR chỉ để kiểm chứng tùy chọn |
| Công thức xếp chồng | MinerU GPU / Ollama VLM | Crop 4–8 cái/request | 80–200 | Ưu tiên công thức có số hiệu |
| Hiệu chỉnh font map | Duyệt tay từng cặp | Render bảng glyph + VLM/chat | 8–15 | Một lần/cuốn; tái dùng theo nhà xuất bản |
| Mô tả hình | VLM local chạy hàng loạt | Lazy, 8 crop/request khi cần | 0–48 | Mặc định 0 lúc nạp |
| Bảng khó | OCR local + sửa tay | `pdfplumber` trước, crop → VLM | 2–4 | Chỉ trang hỏng |
| Tóm tắt chương/mục | LLM local | Chat free, batch, cache | 70–100 | C5, có thể lùi sang M6 |
| Embedding | BGE-M3 local nặng | **Mặc định tắt**; BM25 + rerank free | 0 | Bật ONNX khi recall không đạt |
| Rerank truy vấn | Cross-encoder local | Chat free, top-30 → 8 | 1/truy vấn | Chỉ truy vấn tương tác, có cache |
| QA đối chiếu | Tesseract hàng loạt | Local invariants + mẫu VLM | 4–8 | Mẫu 30 trang |

Điểm mấu chốt: các việc local còn lại đều nhẹ (đọc text, cắt 381 hình, ghép MD, SQLite). Việc nặng nhất còn lại là **render JPEG** cho các pack cloud, chỉ vài phút cho cả sách.

---

## 8. Ngân sách request

### 8.1 Ước tính theo kịch bản

| Kịch bản | Thành phần | Request |
|---|---|---|
| Serway `hybrid` | Font map 8–15; cấu trúc 0–1; công thức 80–200; hình lazy 0 (eager 48); bảng 2–4; QA mẫu 4–8; tóm tắt 70–100 | **165–375**, thường ~250 |
| Serway `hybrid` + retry 20% | Trần thực tế | **≤ 450** |
| Serway `cloud-all` | 1.622 trang / 25 trang/pack | 65–90 |
| Sách scan 293 trang | 273 trang / 8 trang/pack + retry + tóm tắt | 50–80 |
| Cả Serway + sách scan trong 1 ngày | 250 + 65 | ~315, vẫn dưới 900 |

Khoảng **165–375** là tổng theo từng thành phần; con số dùng để lập lịch là **220–350** (thường ~250). Trần có retry/bench khoảng **450** — vẫn dưới 900, nhưng nên chia 2 ngày để giữ 100 request dự phòng.

`cloud-all` ít request hơn nhưng **không mặc định** cho sách có text layer: VLM có thể bịa chữ, sai số liệu, và không kiểm chứng được từng ký tự. Dùng `cloud-all` cho scan; dùng `hybrid` cho giáo trình.

### 8.2 Lịch chạy và dự phòng

| Mốc | Request dự kiến | Cách chia |
|---|---|---|
| M0 | 0 (mock) + 5 smoke | Kiểm tra gate/ledger trước |
| M1 (chương 1–2) | 15–25 | Font map + vài công thức |
| M2 (chương 1–5) | 40–80 | Đo thật, ngoại suy |
| M3 (toàn Serway) | 250–350 | 1–2 ngày, ưu tiên công thức |
| M4 (chunk/search) | 0–10 (embed tắt); tóm tắt lùi M6 70–100 | Đo recall trước, chỉ bật thêm khi thiếu |
| M5 (scan + nguồn khác) | 60–100 | Sách scan trước |

- **10 request/phút**, 3 request song song; 300 request thực tế mất 1–2 giờ tùy latency.
- Dừng batch ở **900** đã dùng; giữ 100 cho `kb search`/rerank/sửa lỗi.
- Reset 00:00 UTC = 07:00 GMT+7; có thể hẹn Windows Task Scheduler chạy `kb run --until-budget` sau reset.
- Nếu tài khoản chỉ được **50 request/ngày**: Serway sẽ mất 6–9 ngày; runner tự phát hiện và báo, không cố vượt.

### 8.3 Ưu tiên khi thiếu ngân sách

Công thức có số hiệu → ví dụ → bảng/hình → bài tập → mô tả hình → tóm tắt. Dừng ở đâu ghi rõ ở đó; không có "chạy cố" rồi mất dữ liệu.

---

## 9. CLI

Console script `kb`, gọi được bằng `python -m kb`.

```bash
# Kiểm tra môi trường, key, catalog, quyền free
kb doctor
kb models --free --vision
kb quota

# Khám nghiệm và lập kế hoạch (0 request)
kb probe "D:\...\Serway9.pdf"
kb plan  "D:\...\Serway9.pdf" --mode hybrid --chapters 1-5 --dry-run
kb bench --role vision --crops tests/golden/crops

# Chạy pipeline
kb run "Serway9.pdf" --subject physics --book serway-9 --mode hybrid \
       --chapters 1-5 --max-requests 80
kb run "F_CNXHKH.pdf" --subject political-economy --book cnxhkh --mode cloud-all
kb status serway-9
kb qa     serway-9
kb verify serway-9
kb review serway-9 --chapter 2
kb audit  serway-9

# Font map
kb fontmap calibrate serway-9 --pairs data/fontcensus/A_Serway.pairs.json

# Kho tri thức
kb chunk serway-9
kb index serway-9 --embed off          # mặc định
kb search "định luật bảo toàn động lượng" --book serway-9 --k 8 --json
kb show serway-9:ch02:2.3:ex2.4:a1b2c3
kb outline physics/serway-9 --chapter 2
kb describe serway-9 --figure fig-2.7  # lazy vision
kb report serway-9 --requests
```

Mã thoát: `0` thành công; `2` hết ngân sách (dừng sạch, chạy tiếp được); `3` lỗi cấu hình/key; `4` vi phạm schema/QA nghiêm trọng.

`kb plan --dry-run` là bắt buộc trước mọi lần chạy thật: in số pack, số request, model, thời gian, cảnh báo nếu vượt ngân sách.

---

## 10. md2chunk: C0–C7

Đầu vào duy nhất: `library/<môn>/<sách>/`; **không đọc PDF**.

### C0. Nạp
- Đọc `book.json` + MD theo outline.
- Chỉ nạp mục `verified`; `flagged` chỉ với `--allow-flagged` và chunk mang cờ; `failed` luôn bị từ chối.
- Kiểm tra hash nguồn; nếu MD đổi, đánh dấu chunk cũ stale.

### C1. Chunk theo cấu trúc
- Đơn vị tự nhiên: đoạn khái niệm theo mục con; **mỗi Worked Example là 1 chunk**; mỗi Quick Quiz, bài tập, tóm tắt, danh sách công thức là chunk riêng.
- Đích 300–700 token, trần cứng ~1.000; chỉ gộp/chia ở ranh giới đoạn.
- **Không cắt giữa** công thức, bảng, code, hình + caption.
- Không overlap; dùng `prev_id`/`next_id`/`parent_id`; chunk có hình giữ `figures` + caption.

### C2. Metadata
- Dùng `chunk.v2` ở mục 4.4; `chunk_id` ổn định = hash(nội dung + đường dẫn + phiên bản chunker).
- `type`: `concept|example|quiz|problem|summary|equations|figure|answer`.
- `citation` sinh từ `book_id`, trang, mục.

### C3. Embedding — mặc định tắt
- **OpenRouter free không được giả định có embedding**; kiểm tra catalog trước khi bật.
- Mặc định: **BM25/FTS5 only** — 0 request, 0 tác vụ nặng.
- Khi recall không đạt: bật `local_onnx` BGE-M3 (batch, cache theo hash chunk, chạy nền một lần) **hoặc** dùng rerank free cho truy vấn.
- Đổi model embed phải đánh index lại; không trộn vector khác model/dim.

### C4. Truy xuất lai
- SQLite FTS5 (BM25) + vector nếu bật; hợp nhất RRF; lọc `subject/book/chapter/type`.
- Index cả LaTeX lẫn chữ thường (`\rho` và `rho`).
- Rerank tùy chọn: top-30 → 8, chỉ khi truy vấn, cache theo `query + model + top_k`; tiêu 1 request/truy vấn từ quỹ dự phòng.
- `kb search` in JSON để Claude Code dùng trực tiếp.

### C5. Bản đồ phân cấp
- Tóm tắt từng mục → chương bằng chat free, batch + cache; ước tính 70–100 request cho Serway.
- Ghi `ch*/index.md`, `book/index.md`; liệt kê khái niệm/định nghĩa/công thức chính.
- Đây là thứ Claude Code đọc trước khi lập dàn ý, thay vì kéo top-k mảnh rời.

### C6. Đa môn
- `library/<môn>/<sách>/`; `catalog.json` liệt kê môn/sách/ngôn ngữ/trạng thái.
- Bảng thuật ngữ song ngữ Anh–Việt theo môn, xây dần từ các mục tương ứng.

### C7. Giao diện cho Claude Code
1. Duyệt trực tiếp cây MD (mỗi cấp có `index.md`), grep được.
2. CLI gọn, in JSON: `kb search`, `kb show`, `kb outline`, `kb figure`, `kb stats`.
3. `CLAUDE.md` trong kho mô tả quy trình bắt buộc.
4. (Tùy chọn sau) bọc thành MCP server.

### C8. Quy trình tạo sách mới
`brief` → `outline.md` (đọc index chương liên quan) → với từng mục: `kb search` + đọc chunk → viết nháp **kèm `chunk_id`** → kiểm tra đơn vị/công thức/số liệu → ghép sách. Mọi đoạn truy ngược được về trang gốc.

---

## 11. Lộ trình M0–M6

| Mốc | Thời lượng | Nội dung | Cổng "xong" | Request |
|---|---|---|---|---|
| M0 | 1 ngày | Khung repo, config, router/ledger/cache/free-gate, port OR client, probe, golden set, mock test | `kb doctor` sạch; `kb probe` < 60 giây, 0 request; gate chặn model paid; ledger dừng ở 950; `kb plan --dry-run` ra số pack | 0 + 5 smoke |
| M1 | 2–3 ngày | S1, S2, S3; font map Serway; ghép chương 1–2 | Trang 458 đúng; 0 glyph chưa map trên golden; chương 2 đọc được; resume không lặp request | 15–25 |
| M2 | 2–3 ngày | S4, S5, S6, S8 trên chương 1–5; bench 4 model vision | QA sạch; 30 công thức mẫu ≥ 95%; hình = caption ±2%; có số request/trang để ngoại suy; quyết định eager/lazy | 40–80 |
| M3 | 1–2 ngày chạy nền | Toàn bộ Serway; review flagged; audit từng chương | Mọi chương `RELEASE-READY` hoặc `errata`; 0 trang mất; báo cáo request; kill/resume 0 request lặp | 250–350 |
| M4 | 2–3 ngày | C0–C4; chunk/index/search; bộ 30 câu hỏi | Recall@8 ≥ 85% hoặc có phân tích lỗi; 0 chunk cắt giữa công thức; ≥ 99% chunk có `pages` hợp lệ | 0–10 (embed tắt) |
| M5 | 3–5 ngày | DOCX/EPUB/PPTX; scan tiếng Việt; 7 tài liệu kiểm tra | 7/7 tài liệu qua bộ kiểm tra; sách scan 293 trang xong trong ngân sách | 60–100 |
| M6 | 2–3 ngày | C5 bản đồ phân cấp, `CLAUDE.md`, tạo 1 chương mới từ ≥ 2 nguồn | Chương mới có trích dẫn `chunk_id` kiểm chứng được; audit trail đầy đủ | 70–100 |

**Trạng thái thi hành (2026-12-13)**

| Mốc | Trạng thái | Ghi chú |
|---|---|---|
| M0 | ✅ xong | Doctor/quota/ledger/cache/free-gate/probe/plan; 0 request ngoài 2 smoke vision. |
| M1 | ✅ xong (local) | S1/S2/S3, font map Serway, VNI/TCVN3, ghép MD + hình. Hóa còn 92 chunk PUA công thức thật. |
| M2 | 🟡 một phần | S4/S5/S6/S8 đã có và chạy thật 2 request smoke; chưa bench 4 model, chưa đo 30 công thức mẫu. |
| M3 | ✅ xong (local) | Serway full 1.622 trang/46 chương/2.130 chunk; 166 chunk còn glyph hiếm; 3 sách tiếng Việt xong local. |
| M4 | ✅ xong (C1–C4) | chunk/index/search/show/outline, BM25 FTS5, 2.435 chunk; chưa có bộ 30 câu hỏi recall. |
| M5 | 🟡 một phần | Đã xử lý 4 PDF thật (text layer + VNI/TCVN3 + font đổi tên); chưa nhập DOCX/EPUB/PPTX, chưa OCR sách scan 293 trang. |
| M6 | 🟡 một phần | Có `catalog.json` + `library/CLAUDE.md`; chưa tạo chương mới từ nhiều nguồn, chưa tóm tắt phân cấp bằng cloud. |

**Ước lượng hoàn thành theo khối lượng plan (2026-12-13)**

| Mốc | Trọng số | Hoàn thành | Điểm | Chặn chính |
|---|---|---|---|---|
| M0 | 5% | 100% | 5,0 | — |
| M1 | 15% | 90% | 13,5 | Còn glyph hiếm ngoài golden |
| M2 | 15% | 45% | 6,75 | Chưa bench 4 model, chưa đo 30 công thức |
| M3 | 10% | 85% | 8,5 | Chưa review 166 chunk flagged, chưa có trạng thái `verified/errata` từng chương |
| M4 | 15% | 80% | 12,0 | Chưa có bộ 30 câu recall@8, chưa đo rerank |
| M5 | 25% | 25% | 6,25 | Chưa OCR scan, chưa DOCX/EPUB/PPTX, chưa batch nhiều PDF |
| M6 | 15% | 20% | 3,0 | Chưa tóm tắt phân cấp, chưa tổng hợp chương từ nhiều nguồn |
| **Tổng** | **100%** |  | **~55%** | |

> Bảng trên là ảnh chụp ngày 2026-12-13. Đánh giá cập nhật và đối chiếu tiêu chí nghiệm thu nằm ở mục **2026-12-14c** (~77%, code/feature ~92%).

- **Đường PDF có text layer** (loại 4 mẫu đã chạy): dùng được **~85–90%** cho lô mới, nhưng vẫn cần calibrate font theo từng sách và QA.
- **Đường PDF scan/ảnh + Office**: mới **~20–30%**; chưa nối OCR vào `kb run`, chưa có importer DOCX/EPUB/PPTX.
- Phần còn thiếu nặng nhất là **M5** (25%) và các phép đo chất lượng của **M2/M4**.

Quy tắc chống bỏ hoang:

- Luôn có **lát cắt dọc chạy được** (chương 2: PDF → MD → chunk → search) trước khi mở rộng.
- Mỗi mốc có hạn; quá hạn thì **cắt phạm vi**, không kéo dài.
- Mọi lỗi mới thành một test golden trước khi sửa.
- Không sang mốc sau khi cổng trước chưa xanh.

### 11.1 Việc làm ngay sau khi chuyển agent

1. Tạo `configs/providers.yaml`, `configs/pipeline.yaml`, `configs/books.yaml`.
2. Port `or_client`, `free_gate`, `catalog`, `pack_plan`; viết test mock (không gọi API thật).
3. `kb doctor` + `kb probe` trên Serway; đối chiếu số đo mục 2.
4. Chọn 12 trang golden; lưu expected.
5. Chạy `kb bench` với 5–10 request smoke; chốt allowlist.
6. M1: font map + chương 1–2.

---

## 12. Tiêu chí nghiệm thu

| Nhóm | Tiêu chí |
|---|---|
| Ký hiệu | 0 cặp `(font, ký tự)` chưa map trên golden; trang 458 cho `1\times10^{-4}\,\mathrm{m^2}` và `P_{bot}-P_0=\rho g h` |
| Toán | 30 công thức lấy mẫu ngẫu nhiên, đối chiếu ảnh: ≥ 95% đúng ký hiệu và chỉ số; 0 trường hợp lệch số mà không gắn cờ |
| Hình | Số file = số caption (±2%) từng chương; 0 file < 80 px; 0 file rác |
| Cấu trúc | 46 chương, đủ mục theo outline, đúng thứ tự, không mất trang |
| Chunk | 0 chunk cắt giữa công thức/bảng/hình; ≥ 99% chunk có `pages` hợp lệ; mỗi Example trọn 1 chunk |
| Truy xuất | 30 câu hỏi Anh/Việt: recall@8 ≥ 85% trên chunk chứa đáp án; đo trước/sau rerank |
| Vận hành | Kill giữa chừng rồi chạy lại: 0 request lặp; hết quota dừng sạch, mai tiếp tục; không vượt 900/ngày |
| Phát hành | Mỗi chương `verified`/`flagged`/`errata`; báo cáo cận trên sai số, không ghi "0%" |
| Chi phí | Báo cáo tổng request/ngày/sách/stage; cache hit; không vượt `daily_limit − reserve` |
| Bảo mật | 0 key trong log/cache/repo; chỉ ảnh trang của tài liệu công khai được gửi |

**Cận trên sai số:** dùng quy tắc ba. Mẫu 100 lỗi 0 → cận trên < 3%; mẫu 300 lỗi 0 → < 1%. Báo cáo phải ghi rõ cỡ mẫu và cận trên, không tuyên bố "đúng 100%".

---

## 13. Rủi ro và cách xử lý

| Rủi ro | Cách xử lý |
|---|---|
| Model free biến mất/đổi tên | Catalog TTL 24h; allowlist sau bench; fallback; không hardcode |
| Tài khoản chỉ được 50/ngày thay vì 1.000 | Đọc `/key` + header; tự hạ trần; cảnh báo; chia việc nhiều ngày |
| Pack lớn bị cắt JSON | Pack theo token/byte; trần 25/8; split 6 tầng; salvage; cache từng trang |
| Model trả LaTeX sai nhưng "trông đúng" | So khớp số/biến với text local; giữ bản local; `vision_mismatch` |
| 429 do chạy song song | 10 rpm; 3 worker; backoff + jitter; circuit breaker |
| Crash làm gửi lại request | Job idempotent; cache theo item; ledger ghi trước/sau; resume chỉ phần thiếu |
| Key lộ | Env/file ngoài git; redact log; `.gitignore`; rotate khi nghi ngờ |
| Prompt injection trong ảnh/text | Chỉ trả JSON; không tool; validate schema; sanitize Markdown; so khớp số |
| Schema drift giữa v2 và pdf2md_img | Chốt `chunk.v2`; validator; version; migration |
| Sách dài vượt ngân sách | Ưu tiên công thức có số hiệu; dừng sạch; chạy tiếp ngày sau |
| Vision bịa hình/bảng | Bắt buộc caption + bbox; đối chiếu text local; mẫu người duyệt |
| Không có GPU/không mạng | `local-only` với tesseract tùy chọn; BM25; không phụ thuộc cloud để đọc text |
| Tài liệu không công khai | Không gửi cloud; chỉ chạy `local-only` |
| Cache phình/lẫn kết quả cũ | Key có model/prompt/schema; TTL; verify hash; dọn theo sách |

---

## 14. Bảo mật và riêng tư

- **Key**: ưu tiên `OPENROUTER_API_KEY`; fallback `data/.openrouter_key`; `API.txt` chỉ là legacy, phải `.gitignore` và cảnh báo mỗi lần đọc. Không in key, không ghi vào ledger/cache/report.
- **Hiện trạng**: `API.txt` đang chứa key thật. Khi triển khai, chuyển sang biến môi trường, thu hồi key cũ nếu từng bị chia sẻ.
- **Dữ liệu gửi cloud**: chỉ ảnh trang/crop JPEG + prompt; không gửi PDF gốc, không gửi đường dẫn máy, không gửi metadata cá nhân. Chỉ tài liệu công khai.
- **Lưu trữ**: cache/log đặt trong `data/`, không commit; có lệnh `kb cache prune`.
- **Prompt injection**: xem mục 6.10; nội dung tài liệu không bao giờ được coi là chỉ dẫn.
- **Markdown đầu ra**: sanitize HTML/script/link lạ trước khi ghi; không render raw HTML từ model.

---

## 15. Câu hỏi cần chốt trước khi triển khai

1. **Hạn mức thật**: tài khoản đang được 1.000 hay 50 request/ngày? Chạy `kb doctor`/`kb quota` để biết; kế hoạch vẫn đúng nhưng lịch M3 thay đổi.
2. **Vị trí `library/`**: trong `D:\Wd\PC\Desktop\pdf2md_kb_package\library` hay ổ khác? Mặc định trong package.
3. **Embedding**: chấp nhận BM25 + rerank free làm mặc định (nhẹ máy), chỉ bật ONNX khi recall < 85%? Đây là khuyến nghị.
4. **Mô tả hình**: lazy mặc định (0 request lúc nạp) hay eager 48 request cho Serway? Khuyến nghị lazy.
5. **Tóm tắt chương**: làm ở M4 hay lùi M6? Khuyến nghị M6 để ưu tiên chunk/search.
6. **Cấu trúc repo**: thêm `src/kb/` và giữ `scripts/` (khuyến nghị), hay gộp hết vào `scripts/`?
7. **`API.txt`**: giữ tên cũ để tương thích hay chuyển hẳn sang `.env`?

---

## 16. Phụ lục: port từ `pdf2md_img`

| Nguồn | Đích | Giữ | Đổi |
|---|---|---|---|
| `src/adapters/or_free_client.py` | `src/kb/providers/or_client.py` | Pacing, retry/backoff, fallback, streaming, salvage, zero-cost, ledger | Bỏ danh sách model hardcode; đọc YAML |
| `src/adapters/free_model_gate.py` | `src/kb/providers/free_gate.py` | Chặn paid/không free | Thêm kiểm tra modality, context, max output |
| `src/adapters/openrouter_catalog.py` | `src/kb/providers/catalog.py` | TTL, lọc free | Thêm `max_completion_tokens`, allowlist |
| `src/stages/pack_plan.py` | `src/kb/pdf2md/pack_plan.py` | Chia theo token/byte | Hạ scan pack về 8; thêm crop batch 4–8 |
| `src/stages/cloud_parse.py` | `src/kb/pdf2md/vision.py` | Render, normalize, cache trang, salvage, coverage | Tách hàm; thêm kiểm chứng số/biến với local |
| `src/stages/cloud_runner.py` | `src/kb/core/runner.py` + CLI | Queue, quota, status, estimate | Thêm book/stage accounting, resume |
| `src/stages/data_pack.py`, `units.py` | tham khảo cho `md2chunk` | Metadata, unit | Không copy nguyên; dùng `chunk.v2` |
| `configs/ai.v1.yaml` | `configs/providers.yaml`, `pipeline.yaml` | Free-only, cache, pack | **Đổi budget 3000 → 1000**, reserve 100 |
| `schemas/*.json` | `schemas/` | Chunk/description/qa/run_summary | Hợp nhất chunk.v2; validator mới |
| `docs/CLOUD.md`, `AI_PATH.md` | tài liệu tham khảo | Quy trình cloud | Không copy nguyên văn |

**Sai lệch cần sửa khi port:**

- `pdf2md_img/configs/ai.v1.yaml` đang để `daily_request_budget: 3000`; yêu cầu của dự án là **1.000**, phải sửa.
- `AI_PATH.md` ghi 950, config ghi 3000; bản này chốt 1.000 với reserve 100, runtime đọc hạn mức thật.
- Danh sách model cũ (`particle-ai/particle-1:free`…) có thể đã biến mất; chỉ dùng ID còn sống trong catalog.
- Hai schema chunk khác nhau; đã chốt `chunk.v2` ở mục 4.4.

**Tái dùng từ `pdf2md_kb_package`:**

- `scripts/kb_triage.py`: probe/profile/fontcensus/spans/ocrcheck/repair/scan.
- `scripts/kb_vnmath.py`: giải mã VNI/TCVN3, khoảng trắng, phân số theo hình học.
- `data/profile`, `data/fontcensus`, `data/decode`, `data/equations`, `data/ocr`: số đo và mẫu để test.
- `PLAN_pdf2md_md2chunk_v2.md`: mục tiêu, golden set, định nghĩa "đạt chuẩn", cấu trúc đầu ra.

---

## 17. Kết luận

Bản kế hoạch này giữ nguyên đích đến của v2 nhưng đổi động cơ: **local làm phần chắc và rẻ, cloud free làm phần nặng và mơ hồ**. Với Serway, toàn bộ đường hybrid ước tính 165–375 request, nằm gọn trong 1.000 request/ngày; sách scan 293 trang khoảng 50–80 request. Ngân sách, cache, ledger và free-gate là ràng buộc cứng, không phải lời khuyên.

Việc đầu tiên khi triển khai không phải chạy cả sách, mà là: `kb doctor` → `kb probe` → `kb plan --dry-run` → bench 5–10 request → chốt allowlist. Chỉ sau đó mới mở M1.

---

## 18. Nhật ký thi hành

### 2026-12-12 — M0 xanh trên Serway thật, mở S1/S2

**Môi trường và an toàn quota**

- `kb doctor --online`: Python 3.13.17, đủ `pymupdf`, `yaml`, `httpx`, `jsonschema`; key nguồn `env`; catalog 471 model, 8 free vision, 14 free text.
- `kb quota --online`: `0/1000`, reserve 100, soft stop 900, hard stop 950; runtime limit 1000 lấy từ `key.free_model_daily_requests`.
- Sửa lỗi tiềm ẩn: không dùng `limit_remaining` (credit USD, có thể bằng 0) làm hạn mức request. Chỉ dùng `free_model_daily_requests`, rồi mới fallback `rate_limit.requests` nếu dương.
- Catalog đọc từ cache báo đúng nguồn `cache` thay vì `none`.
- `GET /models` và `/key` không tính quota chat; chưa gọi chat completion thật.

**S0 — Probe Serway thật**

- File: `D:\Wd\PC\Desktop\file\Serway_Physics_for_Scientists_Engineers_Modern_Physics_9th_Ed_Serway_Jewett.pdf` (53.1 MB).
- `kb probe ... --source-id A_Serway --book serway-9`: **53,4 giây**, 0 request, đạt cổng < 60 giây.
- Kết quả khớp số đo cũ: 1.622 trang; outline 481 mục (25/52/404); 84 font (42 body, 42 symbol); 743 `MATH+FIGURE`, 366 `MATH`, 338 `FIGURE`, 168 `TEXT`, 6 `BLANK`, 1 `IMAGE_ONLY`; 42.661 ảnh (381 ảnh thật, 42.280 mảnh nhỏ), 263.937 lệnh vẽ, 5.727.606 ký tự, 74.936 ký tự font ký hiệu, 0 legacy.
- Đầu ra: `data/work/serway-9/profile.v1.json`.
- `kb plan --book serway-9 --dry-run`: 206 request hybrid (1 scan pack, 93 formula, 0 figure, 10 fontmap, 0 structure, 93 summary, 9 QA). Con số công thức vẫn là giả định, chưa đo thật.

**Golden set**

- `tests/golden/serway-9/golden.json`: 12 trang, phủ đủ 6 lớp, gồm trang 458 và 68.
- `scripts/pick_golden.py` chọn deterministic: ưu tiên trang trọng tài → phủ lớp hiếm → đặc trưng mới → cân bằng lớp; không lấp bằng nhiều trang `BLANK` giống nhau.
- Test: `test_golden.py` kiểm tra manifest khớp profile và tái lập được.

**S1 — Cấu trúc sách (0 request)**

- Module: `src/kb/pdf2md/structure.py`; CLI: `kb structure <book>`.
- Kết quả Serway: **6 part, 46 chương, 404 mục, 1.622 trang được ánh xạ, 0 trang mồ côi, 0 trang trùng**, `status=built`.
- Đầu ra: `data/work/serway-9/book.v1.json`.
- Có cờ `no_outline`, `no_chapters`, `orphan_page:*` thay vì đoán khi outline thiếu.

**S2 — Phân loại trang (0 request)**

- Module: `src/kb/pdf2md/pages.py`; CLI: `kb pages <book>`.
- Nhãn chuẩn hóa theo plan: `TEXT`, `TEXT_MATH`, `FIGURE`, `INDEX`, `BLANK`, `IMAGE_ONLY`, `LEGACY_VN`.
- Serway: 1.109 `TEXT_MATH`, 338 `FIGURE`, 130 `TEXT`, 38 `INDEX`, 6 `BLANK`, 1 `IMAGE_ONLY`; 940 trang có cờ (chủ yếu `mixed_class`, `figure_without_caption`, `heavy_vectors`).
- Trang trắng nằm trong mục Index vẫn giữ `BLANK`, không bị đổi thành `INDEX`.
- Đầu ra: `data/work/serway-9/pages.jsonl`; `work.sqlite` đã có 1.622 trang.
- CLI mới: `kb run <pdf> --book ...` chạy S0→S2; S3+ chưa mở, không gọi cloud.

**S3 — Văn bản + toán local (0 request)**

- Module: `src/kb/pdf2md/textmath.py`, `src/kb/pdf2md/fontmap.py`; CLI `kb text <book> [--pages ...]`.
- Gỡ header/footer theo lề + tần suất mẫu (`detect_repeated_lines`), nhận diện thêm số trang và dòng `Chapter N`.
- Giữ thứ tự khối theo bbox; nối dòng bị gạch nối (`accel-` + `eration`); giữ đoạn.
- Chỉ số trên/dưới từ cỡ chữ + baseline; ký tự font ký hiệu sửa qua `configs/fontmaps/serway-9.yaml`.
- Ký tự chưa xác nhận → `⟦font:char⟧`, gắn cờ `unmapped_glyph`, hạ `confidence` xuống 0.55; không đoán.
- Trang 458: `$$P_{bot} - P_{0} = \rho gh$$`, `10^{-4}`, `m^{2}`; đạt mốc chính của plan (sai khác khoảng trắng so với bản viết tay).
- Trang 68: công thức `a_x`, `\Delta t \to 0`, `\Delta v_x/\Delta t`; trang được gắn `fraction_candidates:7`, không tự đoán phân số.
- Font map đã xác nhận: `WWDOC01` (`5→=`, `3→\times`, `2→-`, `1→+`, `r→\rho`, `D→\Delta`, `S→\Sigma`, `~→\propto`), `WWDOC03`, `WWDOC08`, `MathematicalPi-One`.
- `kb fontmap calibrate` sinh bản gợi ý từ `pairs.json`, không tự ghi đè map chính thức.
- Còn 11 cặp chưa map trên hai trang golden, chủ yếu là nhãn hình/nhãn trục: `BundesbahnPi-Three:A/B/C`, `MetaOT-Medium:a/b`, `WWDOC07:3`, `WWDOC14:1/2`, `Wingdings3`, `EuropeanPiStd-3:▸`. Không map mù; sẽ xử lý cùng S5 hoặc duyệt glyph.
- Test mới: `tests/test_textmath.py` (5 test) khóa công thức trang 458, sup/sub, unmapped-glyph và font map.

**S7 nền — ghép Markdown chương 1–2**

- Module `src/kb/pdf2md/merge.py`; CLI `kb merge <book> --chapters 1-2`.
- `kb run <pdf> --book serway-9 --chapters 1-2` giờ chạy S0→S3 rồi ghép S7, 0 request; lần chạy lại chỉ mất **19,2 giây** cho 57 trang (không probe lại).
- Đầu ra: `library/physics/serway-9/ch01.md` (81,9 KB), `ch02.md` (177,6 KB), `index.md`.
- Chương 2 có đủ heading `# Ch 2`, `## 2.1` … `## 2.8`, `## Summary`; front matter đúng `book_id/source_id/subject/lang`.
- Nhãn hình kiểu `figure_label` không bị trộn vào văn bản; khối `confidence < 0.7` được chèn comment HTML để duyệt.
- Sửa lỗi vận hành: `kb run --book` không còn probe lại chỉ vì `source_id` suy từ tên file khác profile; profile Serway được trả `source_id=A_Serway` để khớp `configs/books.yaml`.

**Ghi chú `kb plan`**

- `scan_packs=1` của Serway là **đúng**: cả sách chỉ có 1 trang `IMAGE_ONLY`; 338 trang `FIGURE` và 1.109 trang `TEXT_MATH` được xử lý local ở S3/S5, không gửi cloud. Vì vậy pack scan 1 trang/pack không phải lỗi `is_cloud_page`.
- Request hybrid 206 chủ yếu là giả định công thức khó (93) và tóm tắt (93), sẽ đo lại ở M2.

**S4 nền — công thức khó (0 request)**

- Module `src/kb/pdf2md/equations.py`; CLI `kb formulas <book> --pages ...`; schema `schemas/equation.v1.json`.
- Phát hiện phân số từ thanh kẻ ngang + chữ trên/dưới, chỉ số xếp chồng, glyph khó, công thức display có số hiệu.
- Crop bbox được kẹp sát thanh phân số (±12 pt), không kéo cả dòng văn bản; candidate chồng lấn mạnh mới gộp.
- Trang 458 + 68: 12 candidate (11 `fraction`, 1 `numbered_display`), có `eq_id`, `priority`, `needs_vision=True`; 0 request.
- Ưu tiên: số hiệu (1) → Example (2) → What If/Quick Quiz (3) → còn lại (4).
- Lưu ý: một số thanh kẻ trong hình vector bị nhận nhầm là phân số; sẽ lọc theo vùng hình khi S5 hoàn chỉnh.

**S5 nền — hình + caption (0 request)**

- Module `src/kb/pdf2md/figures.py`; CLI `kb figures <book> --pages ...`.
- Gom ảnh thật + cụm vector gần nhau, bỏ mảnh < 80 px, aspect > 12, hoặc gần kín trang.
- Neo caption `Figure/Active Figure/Hình x.y`; caption thật (mở đầu `(`, `:`, `—`) được ưu tiên hơn dòng chỉ nhắc “Figure 2.7 illustrates…”.
- Render 200 dpi vào `data/work/<book>/figures/fig-x-y.png` + `figures.v1.jsonl`.
- Trang 458: `fig-14-5.png` (caption `(Example 14.4)`); trang 68: `fig-2-7.png` (caption `(a) The velocity–time…`); 1 caption mồ côi bị đếm riêng.
- Thời gian 2 trang: **1,6 giây**, 0 request.

**Các PDF thật khác đã probe**

| Source | Trang | Outline | Font | Phân loại chính | Ghi chú |
|---|---:|---:|---|---|---|
| G_DongHocChatDiem | 16 | 0 | 11 (8 body/3 symbol) | 11 MATH+FIGURE, 4 FIGURE, 1 MATH | 98 ảnh (34 thật), 10.954 ký tự; `book_id=dong-hoc-chat-diem` |
| H_KinhTeChinhTri | 284 | 22 | 8 body | 283 FIGURE, 1 IMAGE_ONLY | 288 ảnh thật, 378.677 ký tự; nghi ảnh full trang có text layer, cần chỉnh S2 |
| E_HoaDaiCuong1 | 203 | 0 | 12 (mode=share, 3 body/9 symbol) | 73 FIGURE, 71 MATH+FIGURE, 40 TEXT, 18 MATH, 1 BLANK | 238 ảnh thật, 496.145 ký tự; `book_id=hoa-dai-cuong-1` |

- Đã thêm `G_DongHocChatDiem` và `H_KinhTeChinhTri` vào `configs/books.yaml`.
- Profile đã lưu: `data/work/dong-hoc-chat-diem/`, `data/work/ktct-mac-lenin/`, `data/work/hoa-dai-cuong-1/`.
- S1/S2 cho sách không có outline: dùng chương tổng hợp `ch00` phủ toàn sách, cờ `no_outline`, `no_chapters`, `synthetic_chapter`; không đánh dấu nhầm toàn bộ trang là mồ côi.
- Outline có page `-1` bị loại khỏi cây và gắn cờ `outline_invalid_pages` (gặp ở H_KinhTeChinhTri) thay vì làm hỏng page_map.
- Thêm schema `schemas/book.v1.json`, `schemas/page.v1.json`; test validate cả book và trang S2.

**Test**

- `python -m pytest -q`: **70 passed** ở mốc S5 (nay 77 sau C1/C4/S8).
- Có test mock cho free-gate, ledger, cache, catalog, OpenRouter client, probe, pack plan, schema, resume, structure/pages, golden, textmath/fontmap, merge, equations, figures.
- `compileall` sạch.

**S1/S2 cho các sách còn lại**

- `serway-9`: 6 part, 46 chương, 404 mục, 0 orphan, `status=built`.
- `dong-hoc-chat-diem`: 16 trang, không outline → `ch00`, flagged; S2: 12 `TEXT_MATH`, 4 `FIGURE`.
- `hoa-dai-cuong-1`: 203 trang, không outline → `ch00`, flagged; S2: 89 `TEXT_MATH`, 73 `FIGURE`, 40 `TEXT`, 1 `BLANK`.
- `ktct-mac-lenin`: 284 trang, outline có page `-1` và không có chương → `ch00`, flagged; S2: 283 `FIGURE`, 1 `IMAGE_ONLY`.
- H_KinhTeChinhTri bị 283/284 nhãn `FIGURE` vì mỗi trang có một ảnh full-page và text layer; cần đo thêm để phân biệt trang scan có text layer với hình thật.

**Còn lại của M1**

- S3 nền đã có; còn VNI/TCVN3 theo span, phân biệt nhãn hình/nhãn trục với văn bản để xử lý 11 cặp glyph chưa map trên golden.
- Trang 458 đạt `P_{bot} - P_{0} = \rho gh` và `10^{-4}`, `m^{2}` (tương đương bản plan).
- Trang 68 đã có cờ `fraction_candidates:7`; chưa tự đoán phân số.
- S7 nền đã ghép được chương 1–2; S4/S5 nền đã có; còn nối hình vào Markdown, lọc thanh kẻ hình khỏi S4, và kiểm tra chất lượng đọc liền mạch.
- Đo lại tỷ lệ công thức thật thay cho giả định 25%.
- `kb bench` 5–10 request smoke + chốt allowlist trước khi mở S4/S6.
- Chưa chạy request chat/vision thật; quota vẫn 0/1000. *(đã cập nhật ở mục dưới)*

### 2026-12-12 — S6 vision thật + C1/C4/C7/S8 kho tri thức

**S6 — vision có ngân sách (đã chạy thật 1 request)**

- Module `src/kb/pdf2md/vision.py`; CLI `kb vision <book> --mode equations|pages`, `kb describe`.
- Gửi crop công thức theo pack, `crops_per_request` mặc định 4; cache + ledger + resume qua `vision.v1.jsonl`.
- Kiểm chứng chéo `verify_latex`: lệch chữ số/biến so với text local thì giữ bản local (`local_fallback`) và gắn cờ, không tin cloud mù.
- Smoke trang 68: 1 request, model free vision trả `a_x \\equiv \\lim_{\\Delta t \\to 0} \\frac{\\Delta v_x}{\\Delta t} = \\frac{dv_x}{dt}`, confidence 0.99, không lệch số/biến.
- Quota sau smoke: **1/1000**, còn 999, runtime limit 1001. Đây là request chat/vision thật đầu tiên.
- `kb bench <book> --pages ... --max-requests N`: smoke vision có giới hạn, lưu `data/bench/<book>/bench.summary.json`.

**C1 — chunk.v2**

- Module `src/kb/md2chunk/chunker.py`; CLI `kb chunk <book>`; validate `schemas/chunk.v2.json` từng chunk.
- Chương 1–2 Serway: **76 chunk**, `concept=5`, `equations=41`, `summary=30`, avg ~508 token.
- Bỏ `figure_label`; giữ công thức nguyên khối; `prev_id`/`next_id` nối trong sách; gắn `figures` theo trang từ `figures.v1.jsonl`.
- `chunk_id` ổn định theo cấu trúc + hash nội dung + trang.

**C4 — index BM25/FTS5 (embedding off)**

- Module `src/kb/md2chunk/index.py`; CLI `kb index <book>`, `kb search`, `kb show`.
- SQLite `library/<môn>/<sách>/index.sqlite`, bảng `chunks` + FTS5; chuẩn hóa LaTeX để `\\rho` tìm được bằng `rho`.
- Mặc định **0 request**; fallback quét token nếu SQLite thiếu FTS5.
- Ví dụ: `kb search "velocity acceleration" --book serway-9 --k 3` trả đúng §2.4/§2.6.

**C7/S8 — giao diện + QA**

- `kb outline physics/serway-9 --chapter 2` in cây chương/mục; `merge` giờ ghi thêm `library/<môn>/<sách>/book.v1.json`.
- `kb qa` (S8): 76 chunk, `unresolved_glyph=55`, `low_confidence=55`, `needs_review=71` — phản ánh đúng 59 cặp font chưa map, không che giấu.
- `kb verify`: kiểm `content_hash`, `prev/next`, trang trong phạm vi, SHA PDF gốc; 0 lỗi.
- `kb audit` gộp QA + verify + quota; `kb review` liệt kê chunk cần duyệt; `kb report` tổng hợp artifact.
- `kb run ... --chunk` chạy liền S0→S3 + S7 + C1 + C4, 0 request.

**Test**

- `python -m pytest -q`: **77 passed** ở mốc đó (nay 82); thêm `test_chunker.py` cho chunk/type/link/schema, index/search roundtrip, filter, QA glyph, verify hash.

### 2026-12-13 — Hoàn thiện local: tiếng Việt, hình, S4, kho 4 sách

**S3 — tiếng Việt mã cũ + font đổi tên**

- Module `src/kb/pdf2md/legacy_vn.py`: giải mã VNI và TCVN3 theo span (multi-char VNI), port bảng đã kiểm chứng từ `scripts/kb_vnmath.py`.
- TCVN3 chưa xác nhận vẫn để `⟦tcvn3:X⟧`; VNI giải được `aø→à`, `ñ→đ`, giữ NFC.
- Font bị đổi tên nhưng text layer đã Unicode (Word in PDF): nếu span trông như chữ tự nhiên (`_looks_plain_text`) thì giữ nguyên, không bọc `⟦CIDFont+F2:T⟧`. Số + đơn vị (`12.4 s`, `25 °C`) cũng là văn bản.
- `FontMapper`: font ký hiệu đã biết (WWDOC01/02/03/04/07/08/09/10/11/12/13, Grk, MathematicalPi, Symbol, CMSY…) bọc glyph chưa map; font nhãn hình (`WWDOC14`, `MetaOT`, `BundesbahnPi`) và font đổi tên chung coi ký tự đọc thẳng được.
- Kết quả: `hoa-dai-cuong-1` từ 306 → **190 cặp** chưa map (chủ yếu PUA công thức thật); `ktct-mac-lenin` **0 cặp**; `dong-hoc-chat-diem` **8 cặp**.

**S4 — lọc thanh kẻ trong hình**

- `equations.py` nhận `figure_boxes` từ `figures.v1.jsonl`; bỏ thanh kẻ/đường chữ nằm trong vùng hình.
- Trang 458+68: **12 → 6 candidate** (5 `fraction`, 1 `numbered_display`), không mất công thức thật.

**S5/S7 — nối hình vào Markdown**

- `merge.py` đọc `figures.v1.jsonl`, chép ảnh sang `library/<môn>/<sách>/figures/`, chèn `![Figure X: caption](figures/...)` đúng trang.
- Caption trùng tiền tố `Figure X` được rút gọn trong alt; ảnh giữ link tương đối.
- Dọn file chương cũ khi merge lại (tránh `ch-...md` rác); sách không outline dùng `ch00.md`.
- Serway chương 2 có `![Figure 2.7: (a) The velocity–time...](figures/fig-2-7.png)`.

**C6/C7 — catalog + CLAUDE.md**

- `kb stats` quét `library/`, ghi `library/catalog.json` (môn/sách/chương/chunk/hình/index).
- `library/CLAUDE.md` mô tả quy trình bắt buộc: `stats` → `search` → `show` → viết kèm `chunk_id`, cảnh báo chunk `needs_review`.

**Kho 4 sách (local, 0 request)**

- `physics/serway-9`: **toàn bộ 1.622 trang / 46 chương** (chạy full ở nền).
- `chemistry/hoa-dai-cuong-1`: 203 trang, 172 chunk (`concept=50`, `equations=122`), 1 chương `ch00`.
- `political-economy/ktct-mac-lenin`: 284 trang, 128 chunk (`concept=115`, `equations=13`), **0 flagged chunk**, 0 glyph chưa map.
- `physics/dong-hoc-chat-diem`: 16 trang, 5 chunk.
- Tất cả có `index.sqlite` FTS5; search tiếng Việt chạy đúng (`"kinh tế chính trị hàng hóa"`, `"nguyên tử phân tử"`).
- QA `hoa`: 92 chunk còn `unresolved_glyph` do PUA công thức; `ok=True` vì không rỗng; `over_max_tokens` chỉ là cảnh báo.
- Sửa `kb run` dùng `profile.source_path` khi tên file Unicode NFD không mở được trên Windows.

**Test**

- `python -m pytest -q`: **85 passed**; thêm test VNI/TCVN3, font đổi tên giữ text, glyph ngắn vẫn bọc, chèn hình vào Markdown, benign flags.

### 2026-12-13 — Serway full + font map từ ảnh render + S5 tiếng Việt

**Font map Serway xác nhận bằng ngữ cảnh + ảnh render thật**

- Đã render và đọc trực tiếp các trang 3, 41, 55, 59, 102, 235 để xác nhận ký hiệu, không đoán.
- `WWDOC01`: thêm `u→θ`, `v→ω`, `l→λ`, `m→μ`, `8→°`, `V→Ω`, `a→α`, `s→σ`, `f→φ`, `9→′`, `,→<`, `?→·`, `6→±`, `.→>`, `` `→∞ ``, `t→τ`, `g→γ`, `F→Φ`, `e→ε`, `c→ψ`, `C→Ψ`, `b→β`, `k→κ`, `n→ν`, `d→δ`, `L→Λ`, `#→≤`, `$→≥`, `"→ℏ`.
- `Grk`: `u→θ`, `a→α`, `f→φ`, `r→ρ`, `l→λ`, `e→ε`, `m→μ`, `p→π`, `v→ω`, `c→ψ`.
- `WWDOC02 ,→ℓ`; `WWDOC03 ,/<→≈`, `o→Σ`, `u→|`, `e→∫`; `WWDOC04 ?→·`, `3→×`, `t→τ`, `m→μ`, `v→ω`; `WWDOC07 3/a→∫`, `C→Φ`, `g→Σ`; `WWDOC08 #→·`, `U→ℏ`, `P→ε`, `0→∂`; `WWDOC09 '→∂`; `WWDOC10 r→′`; `WWDOC11 ^→dấu mũ`; `WWDOC12 .→©`; `WWDOC13 c→Σ`; `Wingdings3 W→◀`, `\uf075→▶`; `MathematicalPi-One 5/1/2→= / + / -`, `\x19→=`, `\x1b→°`, `\x1a→dấu mũ`.
- `WWDOC14`, `MetaOT`, `BundesbahnPi` là font nhãn hình: trả ký tự thật, kể cả Unicode (`Å`).
- Font `Symbol` nếu đã trả Unicode đúng (`θ`, `°`) thì giữ nguyên.

**Kết quả Serway (local, 0 request)**

- S3: 1.622 trang, **56.774 block**, 46 chương; cặp font chưa map giảm **231 → 95** qua 3 lượt.
- S5: **656 hình có caption**, **637 ảnh** chép vào `library/physics/serway-9/figures/` và chèn vào Markdown.
- C1/C4: **2.130 chunk** (`equations=1158`, `summary=767`, `concept=194`, `example=8`, `problem=3`), avg 501,5 token; index FTS5.
- S8: `unresolved_glyph` giảm **1687 → 1183 → 482 → 166 chunk**; verify **0 lỗi**; audit `ok=True`.
- 166 chunk còn lại là glyph hiếm/nhãn hình chưa xác nhận — giữ cờ trung thực, không đoán.

**Chunk `needs_review` chính xác hơn**

- Thêm `BENIGN_FLAGS = {has_math, fraction_candidates, legacy_vn_decoded}`.
- `needs_review` chỉ bật khi `confidence < 0.7` hoặc còn cờ lỗi thật (`unmapped_glyph`…), không còn bật cho mọi chunk có công thức.
- Serway: `needs_review` **1934 → 166** (đúng bằng số chunk còn glyph chưa map).

**S5 cho sách tiếng Việt**

- `chemistry/hoa-dai-cuong-1`: 124 hình có caption, **123 ảnh** trong `figures/`.
- `physics/dong-hoc-chat-diem`: 27 hình không caption → 0 ảnh (S5 chỉ lưu hình có caption).
- `political-economy/ktct-mac-lenin`: 0 hình.
- `kb stats`: **4 sách, 2.435 chunk, 760 hình** trong `library/catalog.json`.
- Verify cả 4 sách: **0 problems**; audit `ok=True`.

**Test**

- `python -m pytest -q`: **85 passed**; `compileall` sạch.

### 2026-12-14 — Hoàn thiện M0–M6, mở rộng định dạng và đo chất lượng

**Sửa lỗi còn treo**

- S5 chống trùng tên ảnh: khi hai hình cùng số (ví dụ nhiều `Figure 2.7` ở các chương khác nhau) file thứ hai mang hậu tố `-p<trang>`; `fig_id` cũng phân biệt theo trang.
- Chạy lại S5→S7→C1→C4→S8→release→eval cho Serway: **656/656 hình** có file PNG (trước là 637), 2.130 chunk giữ nguyên.
- `chunker.py` nhận trực tiếp `chapter_id`/`section_id`/`chapter_number`/`chapter_title`/`section_title` trên block (block do importer sinh), đồng thời vẫn dùng `page_map` cho PDF.
- Citation dùng `page_label` của sách: PDF là `tr.`, DOCX/PPTX/EPUB là `mục`/`slide`.
- `kb run --chunk` nạp thêm block OCR/vision qua `ocr_blocks()`, không bỏ sót trang scan.
- `kb eval` dùng `_index_db()` thay tên hàm cũ; `kb release`/`kb summarize`/`kb eval` đọc được sách trong `library/` (không chỉ `data/work/`).
- `kb compose` sửa import tương đối sai (`..core` → `.core`), tìm index trong `library/<môn>/<sách>/`, xếp hạng theo cụm từ rồi độ phủ từ khóa, và ghi index cho sách tổng hợp.
- `kb batch` chỉ bỏ qua thư mục con có tên trong `SKIP_DIRS` (không còn bỏ cả lô khi thư mục gốc nằm trong `data/`).

**Module mới đã nối vào CLI**

| Lệnh | Việc | Request |
|---|---|---|
| `kb fontcensus <pdf hoặc book> [--suggest]` | đếm cặp font/ký tự, ghi `configs/fontmaps/<sách>.suggested.yaml` | 0 |
| `kb fontmap suggest <book>` | gợi ý map từ census, không tự xác nhận | 0 |
| `kb ocr <book> [--pages ...]` | OCR Tesseract có resume, gắn `ocr_low_confidence` | 0 |
| `kb import <file> [--chunk]` | DOCX/PPTX/EPUB/MD/TXT → block + book + chunk + index | 0 |
| `kb batch <folder> [--dry-run] [--no-figures] [--ocr off]` | chạy lô, resume theo sha256, `report.json`/`report.md` | 0 |
| `kb release <book>` | trạng thái `verified`/`flagged`/`errata` từng chương | 0 |
| `kb eval <book> [--only recall|formulas]` | recall@k tự giám sát + kiểm tra cấu trúc LaTeX | 0 |
| `kb summarize <book> --offline` | tóm tắt trích xuất chương/sách | 0 |
| `kb compose <book> --query ... --sources ... --offline` | tổng hợp chương mới có trích dẫn + index | 0 |
| `kb doctor` | thêm kiểm tra importer, Tesseract, SQLite FTS5 | 0 |

- Importer thuần thư viện chuẩn (`zipfile` + XML/HTML), không cần `python-docx`/`python-pptx`/`ebooklib`/`pandoc`.
- `kb batch` xử lý từng file độc lập: một file lỗi ghi `status=error` + traceback ngắn, cả lô vẫn tiếp tục; lần chạy sau dùng lại kết quả theo `sha256`.
- `kb vision --mode pages --write-blocks` ghi `vision_blocks.jsonl`; `ocr_blocks()` đọc cả OCR Tesseract lẫn vision nên C1 dùng chung một đường.

**Số đo chất lượng (tự giám sát, 0 request)**

| Sách | Recall@8 | MRR | Cấu trúc công thức | Chunk flagged |
|---|---:|---:|---:|---:|
| serway-9 | 90,0% (27/30) | 0,804 | 90,0% (27/30) | 166 |
| hoa-dai-cuong-1 | 100% (30/30) | 0,878 | 53,3% (16/30) | 92 |
| dong-hoc-chat-diem | 100% (4/4) | 1,000 | 0% (0/5) | 5 |
| ktct-mac-lenin | 100% (30/30) | 0,967 | 76,9% (10/13) | 0 |

- Recall là **tự giám sát**: câu truy vấn sinh từ chính chunk (cụm từ hiếm + tiêu đề mục), không phải bộ câu hỏi vàng của người dùng; dùng để phát hiện hồi quy, không phải điểm chất lượng tuyệt đối.
- Cấu trúc công thức chỉ kiểm tra cân bằng `$`, `{}`, `[]`, `\frac`, `^`/`_` rỗng và glyph chưa xác nhận — **không chứng minh công thức đúng**.
- Điểm thấp ở Hóa/Động học đến từ `unresolved_glyph` (PUA/Symbol chưa map), không phải lỗi cân bằng LaTeX; các chunk này vẫn bị gắn cờ.
- `kb release`: Serway và 3 sách Việt đều trả `flagged` do chunk glyph/low-confidence; **0 errata** (không thiếu trang, không mất block).

**Kiểm thử và vận hành**

- `python -m pytest -q`: **100 passed** (thêm test importer DOCX/PPTX/EPUB, batch discover/report, release verified/errata, recall, formula checker, font census, tóm tắt extractive, OCR).
- `compileall src`: sạch.
- `kb batch` thử thật trên `data/batch_demo`: 2 tệp office/text + 1 PDF nhỏ → ok=3, resume đúng (lần 2 dùng lại 2 tệp), 0 request.
- `kb summarize --offline` chạy cho cả 4 sách + sách import; `kb compose --offline` tạo `library/demo/demo-compose/ch01.md`, 8 chunk nguồn/8 trích dẫn, index BM25 tra được. Đã dọn sách demo khỏi `library/` sau khi kiểm chứng.
- `kb fontcensus ktct-mac-lenin --suggest --max-pages 50`: 392 cặp, ghi file gợi ý; **không** cặp nào tự động vào map chính thức.

**Trạng thái mục tiêu (đánh giá theo nghiệm thu, không chỉ theo code)**

| Mốc | Nội dung | Mức đáp ứng | Ghi chú |
|---|---|---:|---|
| M0 | core/providers/CLI, doctor/quota/probe/plan | 100% | Doctor sạch, gate/ledger/cache có test, probe 53,4 giây. |
| M1 | S0–S3, font map, cấu trúc chương, block | 95% | Golden còn 1 token `⟦WWDOC03:l⟧` ở trang 389. |
| M2 | S4 công thức + S5 hình + S6 vision + bench | 65% | Chưa bench 4 model, chưa đối chiếu 30 công thức bằng ảnh. |
| M3 | Serway full + release từng chương | 85% | 3/46 chương `verified`, 43 `flagged`, 0 `errata`, 0 trang mất. |
| M4 | C1–C4 chunk/index/search + recall | 80% | Recall 90–100% nhưng tự giám sát, chưa có 30 câu hỏi người. |
| M5 | import đa định dạng, batch, OCR, 7 tài liệu | 65% | 4/7 tài liệu; thiếu CNXHKH scan, slide, 2 bài báo. |
| M6 | summarize, compose, audit trích dẫn | 75% | Offline 0 request đã chạy; chưa tóm tắt/tổng hợp bằng cloud. |
| **Tổng** | trọng số 5/15/15/10/15/25/15 | **~77%** | Code/feature ~92%, nhưng tiêu chí chất lượng mới đạt ~70%. |

**Giới hạn còn lại (trung thực)**

- ~~Máy chưa cài Tesseract~~ → **đã cài portable trong `tools/tesseract/`** (xem mục 2026-12-14b bên dưới); `kb ocr`, `kb run --ocr auto`, `kb batch --ocr auto` chạy được ngay, không cần PATH.
- 166 chunk Serway, 92 chunk Hóa, 5 chunk Động học còn glyph/PUA chưa xác nhận — giữ cờ, chỉ dọn bằng vision chọn lọc hoặc bổ sung font map đã kiểm chứng.
- Bảng phức tạp, hình không caption, công thức viết tay vẫn là giới hạn đã biết; không có tuyên bố đúng 100% ký tự.
- Embedding vẫn tắt mặc định; retrieval là BM25/FTS5 + xếp hạng từ khóa, chưa có rerank neural.

### 2026-12-14b — Cài Tesseract portable ngay trong package

- Tải Tesseract 5.4.0.20240606 (UB Mannheim, win64) và đặt bản chạy được vào `tools/tesseract/` (173,7 MB: `tesseract.exe` + DLL cần thiết), kèm `tools/tesseract/README.txt` ghi nguồn/phiên bản.
- Sao `eng`, `osd`, `configs/`, `tessconfigs/` vào `tessdata/` (đã có `vie`), nên `TESSDATA_PREFIX` trỏ `tessdata/` là đủ cho `vie+eng` và đầu ra TSV.
- Gỡ bản cài ở `C:\Program Files\Tesseract-OCR` để **mọi thứ nằm trong package**; `kb doctor` tìm `tools/tesseract/tesseract.exe` trước PATH.
- Sửa lỗi thật: trước đây thiếu `tessdata/configs/tsv` nên Tesseract lặng lẽ trả text thường, parser TSV ra rỗng. Đã thêm configs và kiểm chứng.
- Kiểm chứng thật (0 request): trang 10 KTCT 1.235 ký tự, conf 0,952; trang 2 Động học 868 ký tự, conf 0,792. Dọn file OCR thử để không nhân đôi text trong kho.
- Thêm `tests/test_ocr.py`: parser TSV, ưu tiên `KB_TESSERACT`, và test tích hợp OCR thật khi có Tesseract. Tổng test **100 passed**.
- Hai trang `IMAGE_ONLY` của Serway và KTCT là bìa trắng: OCR trả `empty`, không có gì để ghép — đúng bản chất, không phải lỗi.

### 2026-12-14c — Kiểm tra plan.md và đánh giá hoàn thành trước snapshot

**Cách kiểm tra (đọc lại plan, không tin số cũ)**

- Đối chiếu mục 11 (lộ trình), mục 12 (tiêu chí nghiệm thu) với artifact thật: `library/catalog.json`, `data/work/<sách>/release.v1.json`, `data/bench/<sách>/eval.json`, `pytest --collect-only`, `kb doctor`, `kb quota`.
- Đếm lại hình: **779 hình** trong catalog (656 Serway + 123 Hóa) — bản ghi cũ "760" là trước khi sửa trùng tên ảnh.
- Golden 12 trang: 11/12 trang sạch glyph, trang 389 còn `⟦WWDOC03:l⟧` trong chunk `serway-9:ch11:ch11-s07:0525:ab70c0` → chưa đạt "0 cặp font/ký tự chưa map trên golden".
- Release hiện tại: Serway `verified=3, flagged=43, errata=0`; Hóa/Động học/KTCT đều `flagged`, `errata=0`, `missing_pages=0`.
- Đo chất lượng hiện tại: recall 90–100%, MRR 0,804–1,000; cấu trúc công thức 0–90% (thấp vì glyph PUA, không phải LaTeX mất cân bằng).
- `kb doctor`: 16/16 mục OK, exit 0; `kb quota`: 0/1000 hôm nay.

**Đối chiếu tiêu chí nghiệm thu (mục 12)**

| Tiêu chí | Kết quả thực tế | Đạt? |
|---|---|---|
| 0 cặp font/ký tự chưa map trên golden | Còn 1 token trang 389 | ❌ (gần đạt) |
| 30 công thức đối chiếu ảnh ≥ 95% | Chưa có bộ 30 công thức người duyệt; chỉ kiểm tra cấu trúc | ❌ |
| Số file hình = caption ±2%, không ảnh rác | 656 caption / 656 file Serway; 123/124 Hóa | ✅ |
| 46 chương, đủ mục, đúng thứ tự, không mất trang | 46 chương, `missing_pages=0` | ✅ |
| 0 chunk cắt giữa công thức/bảng/hình | QA không báo `empty_text`/`over_max_tokens`; chưa kiểm bằng mắt toàn bộ | 🟡 |
| ≥ 99% chunk có `pages` hợp lệ | QA/verify 0 lỗi cấu trúc | ✅ |
| 30 câu hỏi Anh/Việt recall@8 ≥ 85% | 90–100% nhưng là **tự giám sát**, chưa có 30 câu người | 🟡 |
| Kill/resume 0 request lặp; dừng sạch khi hết quota | Có test gate/ledger/cache; batch resume đã thử; chưa kill giữa vision thật | 🟡 |
| Mỗi chương verified/flagged/errata | Có cho cả 4 sách; Serway 43 flagged | ✅ |
| Báo cáo request/ngày/sách/stage | Có quota/ledger/report; chưa có bảng theo stage cho từng sách | 🟡 |
| 0 key trong log/cache/repo | Chưa quét toàn bộ; `API.txt` vẫn tồn tại và không được đưa vào zip | 🟡 |

**Phần đã xong thực sự**

- M0: khung repo, config, free-gate, ledger, cache, client, probe, plan, doctor, test mock.
- S0–S8 local: probe/classify/structure/pages/text/font/VNI/TCVN3/S4/S5/S6/S7/S8.
- C1–C4: chunk, index FTS5, search/show/outline; 4 sách, 2.435 chunk, 779 hình.
- M5 hạ tầng: importer DOCX/PPTX/EPUB/MD/TXT, batch resume theo sha256, release, OCR Tesseract portable đã kiểm chứng.
- M6 hạ tầng: summarize offline, compose offline có trích dẫn + index, catalog, `library/CLAUDE.md`.
- Đo lường: recall tự giám sát, kiểm tra cấu trúc LaTeX, test **100 passed**, `compileall` sạch.

**Phần chưa xong / không được tuyên bố 100%**

1. **M2**: chưa bench 4 model vision; chưa có 30 công thức đối chiếu ảnh bởi người; vision mới 1 request smoke.
2. **M3**: 43/46 chương Serway vẫn `flagged` vì glyph hiếm (166 chunk), chưa có trạng thái `RELEASE-READY` cho toàn bộ.
3. **M4**: recall chưa dùng bộ 30 câu hỏi vàng của người; chưa đo rerank; embedding vẫn tắt.
4. **M5**: mới 4/7 tài liệu mẫu; chưa xử lý CNXHKH scan 293 trang, slide quang lượng tử, 2 bài báo; OCR chưa chạy trên sách scan thật (chỉ kiểm chứng trang đơn).
5. **M6**: chưa tóm tắt phân cấp bằng cloud, chưa lưu một chương tổng hợp thật trong `library/` (demo đã dọn), chưa đo chất lượng trích dẫn bằng người.
6. **Vận hành**: chưa diễn tập kill/resume giữa vision, chưa có bảng request theo stage cho từng sách, chưa quét bí mật toàn repo.
7. **Chất lượng nội dung**: bảng phức tạp, hình không caption, công thức viết tay, glyph PUA vẫn là giới hạn đã biết.

**Kết luận đánh giá**

- **Độ phủ tính năng/code: ~92%** — pipeline chạy được đầu-cuối, có CLI, test, tài liệu, kho 4 sách.
- **Mức đáp ứng tiêu chí nghiệm thu: ~70%** — thiếu các phép đo chất lượng bằng người và 3/7 tài liệu M5.
- **Tổng theo trọng số plan: ~77%**, không phải 100%. Các bảng "100%" trước đây chỉ nên hiểu là "đã có code cho hạng mục", không phải "đã nghiệm thu".
- Việc còn lại để lên 100%: bench vision + 30 công thức người duyệt, xử lý 3 tài liệu M5 còn thiếu, bộ 30 câu hỏi recall, diễn tập kill/resume, và quét bí mật.

### 2026-12-14d — Snapshot code

- File: `snapshots/kb_code_snapshot_20261214_0715.zip` — 93 tệp, 0,67 MB gốc, **0,24 MB zip**; sha256 `4f8d513745d9c57887c572baf23b41fc05ccb32ea7a6c3ed1ce03d20ee887094` (sidecar `.sha256` kèm theo).
- Gồm: `src/`, `tests/`, `scripts/`, `configs/`, `schemas/`, tài liệu (`README.md`, `plan.md`, plan gốc), `pyproject.toml`, `kb.cmd`, `.env.example`, `.gitignore`, metadata kho (`library/CLAUDE.md`, `catalog.json`), mẫu nhỏ `data/samples` + `data/batch_demo`, ghi chú Tesseract; kèm `SNAPSHOT.md` và `MANIFEST.sha256`.
- Không gồm: `API.txt`/`.env`/`.openrouter_key` (đã kiểm tra không có secret), sách + 779 hình + index trong `library/` (~152 MB), `data/work|bench|batch|cache|ledger`, binary `tools/tesseract/` (~174 MB) và `tessdata/*.traineddata` (~15 MB).
- Đã giải nén zip sang thư mục sạch và chạy lại: **97 passed, 3 skipped** (2 test golden cần profile PDF gốc, 1 test OCR cần Tesseract) — snapshot tự chạy được, không phụ thuộc dữ liệu gốc.
- Tái lập: `python scripts/snapshot_code.py`.

### 2026-12-16 — Sửa theo AGENT_GUIDE_kb_fixes

**Việc đã làm**

- Nhóm A1–A8 (nội dung): bảng Symbol/Wingdings + PUA `⟦font:F0XX⟧`; bỏ nhận diện font `Math` chung; sắp ký tự theo tọa độ; khoảng trắng hình học `text.gap_ratio`; resume vision theo `status`/`attempts`; phân số Word + số hiệu phương trình + `needs_vision_text`; 429 ngày dừng ngay + `trust_rate_headers` + log header; `verify_latex` so multiset sau khi bỏ lệnh/ngoặc.
- Nhóm B: `release.v2` (`auto_clean`/`flagged`/`errata`/`verified` chỉ khi có `review.v1.json`); `_split_long` bảo vệ nguyên tử; router thật (`providers/openai_compat.py`, `providers/routed.py`, chọn phương án A); `core/sqlite.py` + đóng pymupdf; `Ledger.reserve_slot()` nguyên tử; bỏ đọc `API.txt` + `core/secrets.py`; `omml_to_latex`; ảnh vision đúng MIME/kích thước + cache theo nội dung.
- Nhóm C: câu hỏi vàng `(page, section)` + báo cáo `golden`/`self_supervised`; tách `cli.py` thành `commands/*.py` (509 dòng); `kb doctor --offline --json` xuất số test/tài liệu, README/plan hết số cứng; rà soát PLAN 10.8–10.10 và ghi bảng “đã có/một phần/thiếu”.
- Tài liệu: nhật ký từng mục ghi trực tiếp vào `D:\Wd\PC\Downloads\AGENT_GUIDE_kb_fixes.md`; báo cáo tổng hợp ở `data/bench/agent_report.md`.

**Đo trước/sau**

| Phép đo | Trước | Sau |
|---|---|---|
| `tools/repro_findings.py` | 0/11 PASS | 11/11 PASS |
| `pytest -q` | 98 passed + 2 skipped | 169 passed, 0 skipped |
| `src/kb/cli.py` | 1.359 dòng (guide ghi 1.925) | 509 dòng |
| `kb doctor --offline --json` | không có mục test/tài liệu | 35 file test / 169 hàm test / 4 sách / 2.435 chunk |

**Chưa làm / còn chặn**

1. Chưa chạy lại pipeline trên 4 sách thật vì PDF gốc riêng tư không có trong repo; vì vậy chưa có số before/after theo sách và **chưa tạo** `data/work/<book>/chunk_id_migration.json`. Khi chạy lại `kb chunk`, phải lưu bản đồ `old_chunk_id → new_chunk_id` (khớp sách + trang + thứ tự) trước khi thay `chunks.jsonl`.
2. C4: các mục `printed_page`, phát hiện trang viết tay bằng nét vector/`source_kind`, kiểm tra nhất quán cặp tóm tắt–thân bài vẫn **thiếu**; ngưỡng V3 theo lớp và sidecar hình mới ở mức **một phần**.
3. `API.txt` vẫn nằm trong cây dự án nên `kb doctor` FAIL mục `secrets:key_files`; cần thu hồi khóa cũ, tạo khóa mới và xóa file.
4. A7 mới kiểm bằng fixture 429; B8 mới kiểm bằng ảnh tổng hợp; chưa có bench vision thật (0 request theo quy định).

#### 2026-12-16b — Chạy lại trên kho thật (4 PDF)

- Đã có 4 PDF gốc trong `D:\Wd\PC\Desktop\file`; chạy lại cục bộ `pages → text → figures → formulas → chunk → index → release → qa → eval` cho `serway-9`, `hoa-dai-cuong-1`, `dong-hoc-chat-diem`, `ktct-mac-lenin` (0 request mạng). Thời gian chính: text Serway 147 s, figures Serway 403 s, formulas Serway 216 s.
- “Before” lấy từ `data/work` do code cũ sinh ngày 13–14/12, copy sang `data/bench/before/<book>/`; “after” ở `data/bench/after/`; số chi tiết trong `data/bench/agent_report.md`.
- Kết quả chính: Động học sạch placeholder/PUA/token dính (`unresolved_glyph` 5→0, PUA 50→0, token dính 11→0); Hóa PUA 603→0, placeholder 1517→1432 nhưng còn 92 chunk glyph; Serway gần như không đổi (166 chunk glyph, PUA 105→104); KTCT không đổi. Nguyên nhân: Serway/Hóa còn font CID/ký hiệu chưa có bảng xác nhận — không đoán, cần `kb fontcensus`/`kb fontmap calibrate` có người duyệt.
- Release: Serway chuyển từ `verified=3, flagged=43` (kiểu cũ) sang `auto_clean=2, flagged=44`; 3 sách còn lại `flagged`; chưa có `review.v1.json` nên không chương nào `verified`.
- Bản đồ chunk: `data/work/<book>/chunk_id_migration.json` (sao ở `data/bench/after/`), khớp Serway 2130/2130, Hóa 172/172, Động học 5/5, KTCT 128/128.
- Sửa lỗi thật khi chạy: `extract_document`/`extract_equations` dùng `doc.page_count` sau `doc.close()`; đã lưu trước khi đóng, thêm `tests/test_pdf_resource_regressions.py`, `tests/test_chunk_migration.py` và test chặn import sai trong `commands/`.
- Đo lại: **179 passed, 0 skipped**; repro 11/11 PASS; doctor 38 file test / 179 hàm test / 4 sách / 2435 chunk. `API.txt` vẫn còn nên doctor FAIL mục `secrets:key_files`.
- Còn chặn: 166 chunk Serway + 92 chunk Hóa cần xác nhận font; A7 chỉ kiểm bằng fixture; B8 chỉ kiểm bằng ảnh tổng hợp; recall before/after là tự giám sát nên không kết luận giảm chất lượng.

#### 2026-12-16c — Dashboard theo dõi (HTML tự chứa)

- Thêm `tools/dashboard.py` + `tools/dashboard_template.html`, sinh `dashboard.html` (8 tab: Tổng quan, Pipeline, Sách, Chất lượng, Hoạt động, Kiến trúc, Vận hành, Bản đồ dự án) và snapshot `data/bench/dashboard_data.json`.
- Dashboard chỉ đọc artifact cục bộ (`library/catalog.json`, `data/work/*`, `data/bench/*`, `data/logs/*`, `src/kb/*`, `tests/*`, `schemas/*`), 0 request mạng; không mở `API.txt`, `.env`, `data/.openrouter_key`.
- Thêm `tests/test_dashboard.py`: HTML không tham chiếu tài nguyên ngoài, số sách/chunk/test/module/schema khớp artifact, mọi sách có migration 0 lệch và lý do release.
- Đo lại: **179 passed, 0 skipped** (thêm 2 test dashboard); doctor 38 file test / 179 hàm test / 4 sách / 2435 chunk.

#### 2026-12-17a — Web UI nhập PDF & source review HTML (tự chứa)

- Thêm `tools/webui.py` + `tools/webui.html`: server loopback `127.0.0.1:8765` (`--host/--port/--open/--quiet`), kéo-thả PDF vào `data/inbox/`, form `book_id`/tiêu đề/môn/ngôn ngữ, 14 tầng local (mặc định 13 tầng, không có `vision`), 5 preset, hiển thị tiến độ/log/result, sách hiện có và job gần đây; route `/`, `/dashboard`, `/review`; API `/api/health`, `/api/books`, `/api/jobs`, `/api/jobs/<id>`, `/api/summary`, `/api/upload`, `/api/run`, `/api/jobs/<id>/cancel`.
- Job chạy tuần tự bằng subprocess `python -m kb <stage>`, lưu `data/webui/jobs/<job_id>/job.json` + `pipeline.log`, không đăng nhập, chỉ loopback, không mở `API.txt`/`.env`/`data/.openrouter_key`.
- Mã thoát "xong kèm cờ" (`structure`/`text` = 4, `release`/`qa`/`verify` = 3) được ghi `warned` và pipeline đi tiếp nếu log không có dòng lỗi CLI; mã khác hoặc có lỗi CLI là `failed`, job luôn được đóng trạng thái (không treo `running`).
- Thêm `tools/source_review.py` + `tools/source_review_template.html`, sinh `source_review.html` (0 request) + `data/bench/source_review_data.json`: 8 tab (Tổng quan, Mã nguồn, Tìm kiếm, Điểm rủi ro, Kiến trúc, Test, CLI, Schema & config), quét `src`/`tests`/`tools`/`scripts`/`schemas`/`configs` + `pyproject.toml`/`kb.cmd`/`.gitignore`; bộ quét rủi ro dùng `tokenize` tách code/chuỗi/comment để không tự báo luật.
- Số đo source review hiện tại: 124 tệp / 21.070 dòng / 895 hàm / 36 lớp / 40 tệp test–191 hàm test / 36 lệnh / 106 điểm rủi ro (40 `except_exception`, 27 `noqa`, 23 `network`, 16 `subprocess`; 0 `high`) / 11 mục test chưa phủ.
- Test mới: `tests/test_webui.py` (8 test: slug/tên file, thứ tự plan, validate, upload/health/books/summary, reject/404, job lỗi không treo, cảnh báo đi tiếp, lỗi CLI không bị coi là cảnh báo) và `tests/test_source_review.py` (4 test: đủ nhóm file/không lộ bí mật, không tự báo rủi ro, HTML tự chứa, escape payload).
- Dọn artifact smoke (`data/work/smoke-ui`, `data/inbox/smoke-ui.pdf`, job smoke) sau khi kiểm UI bằng HTTP; không chạy mạng.
- Đo lại: **191 passed, 0 skipped** (`python -m pytest -q -o addopts=""`); `kb doctor --offline --json` = 40 file test / 191 hàm test / 4 sách / 2435 chunk (doctor vẫn mã 1 vì `API.txt`). Sinh lại `source_review.html` và `dashboard.html` sau khi thêm test.
