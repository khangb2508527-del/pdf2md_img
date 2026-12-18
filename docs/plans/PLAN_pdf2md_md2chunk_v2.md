# PLAN v2: pdf2md-img + md2chunk (viết lại từ đầu)

> **Lưu ý lịch sử:** đây là bản thiết kế gốc, không phải kế hoạch thi hành hiện tại. Kế hoạch chuẩn là `plan.md`; số test/số liệu trong file này là mốc lịch sử.

Mục tiêu cuối: biến mọi tài liệu (Anh/Việt, 1–1000+ trang, chữ thuần → nhiều hình/công thức) thành **một kho dữ liệu sạch, có cấu trúc, có nguồn**, để Claude Code tổng hợp sách mới / tài liệu ôn thi đa môn.

Ràng buộc thiết kế: máy yếu, API ~1000 request/ngày, nhà cung cấp API phải **đổi được bằng cấu hình**.

---

## 0. Kết quả khám nghiệm cuốn Serway 9th (số đo thật, không phải đoán)

File: `Serway_Physics_for_Scientists_Engineers_Modern_Physics_9th_Ed`, 55,7 MB, **1622 trang**, tạo bằng calibre (2013).

| Phát hiện | Số liệu | Hệ quả cho thiết kế |
|---|---|---|
| Có text layer, font nhúng | `pdffonts` có font, không phải scan | Không cần OCR cho sách này |
| Có outline (mục lục PDF) | 481 mục: 6 Part, 46 chương, từng mục 1.1, 1.2…, phụ lục, đáp án, index | **Cấu trúc có sẵn, đừng nhờ LLM đoán** |
| Text layer "trông đúng nhưng sai" ở toán | `Pbot 2 P0 5 rgh` thực ra là P_bot − P_0 = ρgh; `1 3 1024 m2` thực ra là 1×10⁻⁴ m²; `Dt S 0` là Δt → 0 | Đây là nguyên nhân gốc gây hỗn độn: lỗi **im lặng**, không báo lỗi |
| Lỗi do font ký hiệu thiếu bảng ToUnicode | 42 font ký hiệu (WWDOC01, WWDOC14, WWDOC08, MathematicalPi-One, Grk…); 56.226 ký tự thuộc font ký hiệu, so với 5.652.670 ký tự font thân | Sửa được bằng **bảng ánh xạ theo font**, không cần LLM |
| Bảng ánh xạ nhỏ | 283 cặp (font, ký tự) khác nhau; **115 cặp phủ 99%** | Hiệu chỉnh 1 lần/cuốn bằng vài request |
| Mũ/chỉ số dưới còn nguyên hình học | Chỉ số: size 6,4 vs thân 9,5; lệch y −3,2 (mũ) / +2,3 (chỉ số dưới) | Khôi phục `10^{-4}` bằng luật hình học |
| Ảnh: số liệu dễ đánh lừa | `pdfimages -list` ra 13.106 dòng; PyMuPDF đếm 42.661 mảnh, trong đó **42.280 mảnh < 100 px** (gradient, tô màu); chỉ **381 ảnh thật** trên 296 trang; trang 1475 có 7.996 mảnh nhỏ | Tách ảnh kiểu "extract all" sẽ ra hàng chục nghìn file rác |
| Hình chủ yếu là vector | 659 trang có > 50 lệnh vẽ; trang 1236 có 6.563 | Phải **render vùng hình** theo bbox + caption, không trích ảnh nhúng |
| Phân loại trang (đo bằng `kb_triage.py profile`; MATH = ≥ 20 ký tự font ký hiệu, ngưỡng chọn tay; FIGURE = có caption, hoặc ảnh ≥ 100 px, hoặc > 50 lệnh vẽ) | 1109 trang MATH (68%); 1081 trang FIGURE (67%); 743 trang vừa MATH vừa FIGURE; chỉ 168 trang TEXT thuần (10%) + 7 trang trắng/ảnh đơn | Chỉ ~11% trang "dễ". Gọi API cho mọi trang = 1622 request (> 1,6 ngày hạn mức) mà vẫn không ổn định |
| Tốc độ | `profile` cả 1622 trang ≈ 26 s, `fontcensus` ≈ 7 s (đo trong sandbox, máy bạn có thể chậm hơn), 0 request API | Probe/phân loại miễn phí, chạy lại thoải mái |

Cách đo, thứ tự các bước và script tái lập toàn bộ bảng này: **Phụ lục F**.

**Kết luận:** sách "phức tạp nhất" lại chính là sách có thể giải gần hết **bằng code xác định (deterministic)**. LLM chỉ cần cho phần dư: phân số/tích phân/ma trận xếp chồng, hình cần mô tả, và hiệu chỉnh bảng font một lần.

---

## 1. Vì sao v1 bỏ hoang, và 8 nguyên tắc của v2

1. **Deterministic trước, LLM sau cùng.** LLM là đường dự phòng, không phải đường chính.
2. **Đừng biến mọi thứ thành PDF.** DOCX/EPUB/HTML/PPTX có cấu trúc thật → chuyển thẳng sang MD (pandoc/extract). PDF là định dạng mất mát nhiều nhất; chỉ dùng cho tài liệu vốn là PDF.
3. **Mỗi stage idempotent + resumable + cache** theo hash (`page_hash + stage + version + model`). Tắt máy giữa chừng, chạy lại không tốn thêm request.
4. **Hợp đồng dữ liệu cố định giữa các stage** (schema ở Phụ lục E). Đổi thuật toán trong stage không làm vỡ stage sau.
5. **Ngân sách API là tài nguyên hạng nhất** (ledger trong SQLite, có giới hạn mềm/cứng, chừa dự trữ cho truy vấn).
6. **Chấp nhận không hoàn hảo, nhưng không im lặng.** Mỗi dòng/trang có `confidence` và `flags`; có báo cáo QA; không crash vì 1 trang xấu.
7. **Provider thay bằng cấu hình** (`providers.yaml`), code chỉ biết "vai trò" (vision/chat/embed/rerank).
8. **Đo trước khi tối ưu.** Có golden set + chỉ số (mục 6) từ ngày đầu. Mỗi milestone phải chạy end-to-end trên 1–2 chương trước khi mở rộng.

---

## 2. Kiến trúc tổng

```
                ┌──────────────────────── providers.yaml ───────────────────────┐
                │  vision / chat / embed / rerank  →  chuỗi provider + fallback  │
                └───────────────┬────────────────────────────────────────────────┘
                                │ (Router + Ledger + Cache dùng chung)
 nguồn ──► [pdf2md-img] ──► library/<môn>/<sách>/  (MD + figures + book.json)
 (PDF,DOCX,                                   │
  EPUB,PPTX,scan)                             ▼
                                        [md2chunk] ──► _chunks/chunks.jsonl + _index/kb.sqlite
                                                              │
                                                              ▼
                                  CLI `kb` + thư mục MD + CLAUDE.md  ◄── Claude Code
```

### Cấu trúc repo

```
kb/
  providers.yaml
  kb/                      # package
    core/        ledger.py  cache.py  jobs.py  schema.py  config.py
    providers/   base.py  openai_compat.py  local_onnx.py  rerank_http.py
    pdf2md/      probe.py  classify.py  outline.py  textmath.py  fontmap.py
                 figures.py  vision.py  assemble.py  qa.py
    ingest/      docx.py  epub.py  pptx.py  scan_ocr.py      # nguồn không phải PDF
    md2chunk/    parse.py  chunker.py  embed.py  index.py  summarize.py  search.py
    cli.py
  fontmaps/      <book-id>.yaml     # bảng ánh xạ font đã hiệu chỉnh, commit vào git
  tests/golden/  <book-id>/*.json   # trang chuẩn + kết quả mong đợi
```

### Cấu trúc đầu ra (hợp đồng giữa 2 project)

```
library/
  catalog.json                       # danh mục toàn kho
  physics/serway-9/
    book.json                        # manifest: trang, mục, trạng thái, hash, phiên bản stage
    index.md                         # mục lục có link
    ch02-motion-in-one-dimension/
      index.md                       # bản đồ chương (+ tóm tắt, sinh ở C5)
      02.3-particle-under-constant-velocity.md
      figures/fig-2.6.png
      figures/fig-2.6.json           # trang, bbox, caption, nguồn
    _qa/report.md
    _chunks/chunks.jsonl
    _index/kb.sqlite
```

### SQLite điều phối (một file `work.sqlite` cho mỗi sách)

- `pages(page, class, features_json, status, confidence, flags)`
- `jobs(id, stage, key, state, attempts, error, updated_at)`  (state: pending/running/done/failed/skipped)
- `api_calls(ts, provider, model, role, ok, tokens_in, tokens_out, cache_hit)`
- `cache(key, value_json, created_at)`

---

## 3. Lớp provider (API đổi được)

Nguyên tắc: code **không** nhắc tên model/nhà cung cấp. Chỉ gọi theo vai trò. Khai báo khả năng (capabilities) trong YAML, thiếu khả năng thì chain rơi sang provider kế hoặc phương án local (BM25, ONNX).

Không giả định provider nào cũng có embedding hoặc rerank: danh mục model/endpoint thay đổi theo thời gian, nên kiểm tra tài liệu hiện hành của nhà cung cấp trước khi điền vào YAML, và chạy `kb bench` (mục 3.3) thay vì chọn theo cảm tính.

### 3.1 `providers.yaml`

```yaml
budget:
  openrouter: { daily_limit: 1000, reserve: 100, reset_tz: "UTC" }   # reserve = chừa cho truy vấn tương tác

providers:
  openrouter:
    kind: openai_compat
    base_url: https://openrouter.ai/api/v1
    api_key_env: OPENROUTER_API_KEY
    capabilities: [chat, vision]            # thêm embed nếu endpoint hỗ trợ
    models:
      vision: "<điền sau khi chạy kb bench>"
      chat:   "<điền sau khi chạy kb bench>"
  other_openai_compat:                      # bản sao dùng cho Gemini/Groq/SiliconFlow/... có endpoint kiểu OpenAI
    kind: openai_compat
    base_url: "<url>"
    api_key_env: OTHER_API_KEY
    capabilities: [chat, vision, embed]
    models: { embed: "<model>" }
  local_onnx:
    kind: local_onnx
    capabilities: [embed]
    models: { embed: "BAAI/bge-m3" }        # tùy chọn; máy yếu có thể bỏ
  rerank_http:
    kind: rerank_http                       # kiểu Jina/Cohere/Voyage: POST query + documents
    base_url: "<url>"
    api_key_env: RERANK_KEY
    capabilities: [rerank]
    models: { rerank: "<model>" }

roles:
  vision: [openrouter]
  chat:   [openrouter]
  embed:  [other_openai_compat, local_onnx]   # thứ tự thử; hết hạn mức thì sang cái sau
  rerank: []                                  # rỗng = tắt rerank, dùng hybrid BM25+vector
```

### 3.2 Giao diện và Router

```python
# kb/providers/base.py
from dataclasses import dataclass
from typing import Protocol, Sequence

@dataclass
class ChatResult:
    text: str
    usage: dict
    model: str

class ChatProvider(Protocol):
    model: str
    def chat(self, messages: list[dict], *, images: list[bytes] | None = None,
             json_mode: bool = False, temperature: float = 0.0) -> ChatResult: ...

class EmbedProvider(Protocol):
    model: str
    dim: int
    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...

class RerankProvider(Protocol):
    model: str
    def rerank(self, query: str, docs: Sequence[str], top_n: int) -> list[tuple[int, float]]: ...
```

```python
# kb/core/router.py  (rút gọn)
import time, hashlib, json

class BudgetExhausted(Exception): ...
class RateLimited(Exception): ...

class Router:
    def __init__(self, cfg, providers, ledger, cache):
        self.cfg, self.providers, self.ledger, self.cache = cfg, providers, ledger, cache

    def call(self, role: str, payload_key: dict, invoke):
        """invoke(provider) -> JSON-serializable. Thử lần lượt theo chain của role."""
        last_err = None
        for name in self.cfg["roles"][role]:
            prov = self.providers[name]
            ck = hashlib.sha256(json.dumps(
                [role, prov.model, payload_key], sort_keys=True).encode()).hexdigest()
            hit = self.cache.get(ck)
            if hit is not None:
                self.ledger.record(name, role, ok=True, cache_hit=True)
                return hit
            if not self.ledger.can_spend(name):
                continue                                   # hết hạn mức -> provider kế
            for attempt in range(4):
                try:
                    out = invoke(prov)
                    self.ledger.record(name, role, ok=True)
                    self.cache.put(ck, out)
                    return out
                except RateLimited:
                    time.sleep(2 ** attempt * 3)           # backoff
                except Exception as e:                     # lỗi khác: ghi lại, thử provider kế
                    last_err = e
                    self.ledger.record(name, role, ok=False)
                    break
        raise BudgetExhausted(f"role={role}: hết hạn mức/provider ({last_err})")
```

Ledger: `can_spend(name)` = số `api_calls` (không tính `cache_hit`) trong ngày UTC hiện tại < `daily_limit − reserve`. Khi `BudgetExhausted`, pipeline **dừng sạch** (job về `pending`), hôm sau `kb run` tự tiếp tục.

### 3.3 `kb bench`: chọn model bằng số đo

Chạy 12 crop từ golden set (công thức, phân số, bảng, hình) trên mỗi model ứng viên; chấm bằng so khớp chuỗi số/ký hiệu với đáp án chuẩn; in bảng *độ chính xác / độ trễ / request*. Điền model thắng vào YAML. Đổi nhà cung cấp sau này = chạy lại bench, không sửa code.

---

## 4. Project 1: pdf2md-img

### 4.0 Định tuyến theo loại nguồn

| Nguồn | Đường xử lý |
|---|---|
| PDF có text layer | S0 → S8 bên dưới |
| PDF scan (không có font) | S0, S2 → OCR cục bộ (tesseract `vie+eng`) → trang khó mới gọi vision |
| DOCX / ODT / EPUB / HTML | Chuyển thẳng sang MD (pandoc); ảnh nhúng giữ nguyên; **không qua PDF** |
| PPTX / slide PDF | Mỗi slide = 1 đơn vị; text từ shape; slide nhiều hình thì render ảnh slide + giữ text |
| Ảnh lẻ | OCR cục bộ, vision nếu độ tin cậy thấp |
| PDF từ PowerPoint/Word dùng font mã Việt cũ (`VNI-*`, `VnTime*`, `.Vn*`) | S2 gắn `LEGACY_VN`; giải mã theo từng span trước S3, sắp ký tự và dựng khoảng trắng theo hình học (mục 10.2) |
| Slide có ảnh chứa chữ trong pixel | OCR `vie+eng` cục bộ; ghi chú hình bằng vision theo kiểu lazy (mục 10.4) |

### 4.1 Các stage (mỗi stage có đầu vào, đầu ra, tiêu chí xong)

**S0. Probe (miễn phí).** Đọc metadata, `pdffonts`-tương đương, outline, số ảnh/vector mỗi trang, tỷ lệ ký tự thuộc font ký hiệu. Ra `profile.json`. *Xong khi:* chạy lại trên Serway < 1 phút, 0 request.

**S1. Cấu trúc sách.** Ưu tiên outline của PDF (Serway: 481 mục). Không có outline thì: gom ứng viên heading theo cỡ chữ/đậm + regex (`^\d+\.\d+`, `Chapter`, `Chương`), đưa **một** request cho LLM để xác nhận cây mục (không gửi nội dung sách). Ra `book.json` với cây `Part → Chapter → Section → [page_start, page_end]`. *Xong khi:* 46 chương, thứ tự đúng, mọi trang thuộc về đúng 1 mục (hoặc đánh dấu front/back matter).

**S2. Phân loại trang (miễn phí).** Nhãn: `TEXT`, `TEXT_MATH`, `FIGURE`, `SCAN`, `TABLE`, `INDEX`, `BLANK`, `IMAGE_ONLY`, `LEGACY_VN` (text layer dùng mã chữ Việt cũ, xem mục 10). Đặc trưng: số ký tự, tỷ lệ font ký hiệu, số ảnh lớn, số lệnh vẽ, số cột, có caption `Figure x.y`. Ra `pages.class`. Bảng định tuyến ở mục 4.3.

**S3. Văn bản + toán cục bộ (lõi của v2).**
1. Gỡ header/footer lặp (dòng đầu kiểu `32 \t Chapter 2 Motion in One Dimension`, số trang) bằng so khớp vị trí + lặp lại giữa các trang.
2. Sắp thứ tự khối đọc (1 cột / 2 cột, index nhiều cột) bằng bbox.
3. **Sửa ký hiệu theo bảng font** (`fontmaps/<book>.yaml`), xem Phụ lục C.
4. **Khôi phục chỉ số trên/dưới** từ size và độ lệch baseline.
5. Nối từ bị ngắt dòng bằng dấu gạch, nối đoạn.
6. Xuất inline math `$...$` và display math `$$...$$`; ký tự chưa có trong bảng **không đoán**: để `⟦font:char⟧` và hạ `confidence`.
*Xong khi:* trang golden về toán đạt chỉ số mục 6.

**S4. Phát hiện cấu trúc toán khó.** Dòng nào có: chồng dọc (tử/mẫu: có đường kẻ ngang trong `get_drawings()` với chữ trên và dưới trong cùng dải x), căn bậc hai, tích phân/tổng, ma trận, `lim` có chỉ số xếp chồng → đánh dấu `needs_vision` và lưu **bbox của dòng/khối công thức** (không phải cả trang).

**S5. Hình (không dùng "extract all images").**
- Gom đối tượng: ảnh thật (≥ 100×100 px) + cụm lệnh vẽ vector gần nhau (hợp bbox, ghép khi cách < ~8 pt).
- Loại mảnh nhỏ (gradient/tô màu), loại khung/đường viền trang trí.
- Neo theo caption `Figure x.y` / `Active Figure x.y` / `Hình x.y`: mỗi caption phải có đúng 1 hình.
- Render bbox ở 200 dpi → `figures/fig-x.y.png` + `fig-x.y.json` (trang, bbox, caption, mục).
- MD chèn `![Figure 2.6](figures/fig-2.6.png)` + caption dạng text.
- **Ghi chú/mô tả hình bằng vision là lazy**: chỉ sinh khi một chunk chứa hình đó được truy xuất hoặc khi người dùng yêu cầu; không chạy hàng loạt ngay.
*Xong khi:* số file hình = số caption (sai lệch ≤ 2%), không có crop < 80 px, không file rác.

**S6. Hàng đợi vision (dự phòng, có ngân sách).**
- Đầu vào: khối `needs_vision` (S4), trang `SCAN` khó, hiệu chỉnh bảng font (một lần).
- **Gửi crop, không gửi cả trang**; gộp 4–8 crop/request.
- Prompt kèm text cục bộ làm gợi ý; yêu cầu trả JSON (Phụ lục D).
- Kiểm tra đầu ra: ngoặc cân bằng, và **tập chữ số/biến trong LaTeX phải khớp với text cục bộ** (nếu lệch: giữ bản cục bộ, gắn cờ).
- Ưu tiên theo thứ tự: công thức hiển thị chính (có số hiệu `(2.10)`) → ví dụ → còn lại. Hết hạn mức thì dừng, mai chạy tiếp.

**S7. Lắp ráp MD theo mục.** Mỗi mục một file `.md`, front matter YAML (Phụ lục E), thứ tự theo outline. Giữ các khối ngữ nghĩa có nhãn: `> [!example]`, `> [!quiz]`, `> [!problem]`, `> [!summary]`, `> [!key-equation]`. Sinh `index.md` các cấp.

**S8. QA tự động.** Sinh `_qa/report.md` với các **bất biến** (invariants); vi phạm = cờ đỏ, không crash:
- mọi trang thuộc 1 mục; không trang mất; thứ tự mục đúng outline;
- số caption = số file hình;
- 0 ký tự `⟦…⟧` chưa ánh xạ trong các trang đã duyệt (hoặc liệt kê rõ);
- không còn mẫu nghi ngờ kiểu ` 5 ` giữa hai biến, `Dt`, ` S 0` trong vùng đã sửa;
- phân bố độ dài mục (mục dài/ngắn bất thường), danh sách trang `flagged` có thumbnail để rà bằng mắt.

### 4.2 Ngân sách API cho Serway (ước tính; số thật đo ở M2)

| Hạng mục | Ước tính request | Ghi chú |
|---|---|---|
| Hiệu chỉnh bảng font (283 cặp, gộp ~40 cặp/request) | ≈ 8–15 | một lần/cuốn; có thể dùng lại cho sách khác cùng nhà xuất bản/font |
| Xác nhận cấu trúc | 0 | có outline |
| Công thức xếp chồng (S6) | **chưa đo**, dự kiến vài trăm | gộp 4–8 crop/request; đo ở M2 trên chương 1–5 rồi ngoại suy |
| Mô tả hình | 0 lúc nạp | lazy |
| So với v1 (vision từng trang) | 1622+ | vượt hạn mức 1 ngày và vẫn không ổn định |

### 4.3 Bảng định tuyến theo loại trang

| Loại | Cách xử lý | API |
|---|---|---|
| TEXT | S3 | không |
| TEXT_MATH | S3 + S4; chỉ khối khó lên S6 | ít |
| FIGURE | S3 + S5 | không (lazy) |
| TABLE | pdfplumber trước; hỏng thì crop → S6 | có điều kiện |
| INDEX (nhiều cột) | tách cột bằng bbox; giữ dạng `thuật ngữ → trang` | không |
| SCAN | OCR cục bộ → trang tin cậy thấp lên S6 | có điều kiện |
| BLANK | bỏ qua | không |

---

## 5. Project 2: md2chunk

Đầu vào duy nhất: thư mục `library/<môn>/<sách>/` do pdf2md tạo (không đọc PDF).

**C0. Nạp.** Đọc `book.json` + các file MD theo thứ tự outline. Chỉ nạp chương đạt cổng phát hành (mục 9.4); mục `failed` luôn bị từ chối. Chế độ thử nghiệm `--allow-flagged` nạp cả mục `flagged`, chunk mang cờ.

**C1. Chunk theo cấu trúc (không cắt theo số ký tự mù).**
- Đơn vị tự nhiên: đoạn khái niệm theo mục con; **mỗi Worked Example là 1 chunk** (đề + lời giải); mỗi Quick Quiz, mỗi bài tập, mỗi tóm tắt chương là chunk riêng; danh sách công thức chính là chunk riêng.
- Kích thước đích 300–700 token, trần cứng ~1000; chỉ gộp/chia ở ranh giới đoạn.
- **Không bao giờ cắt giữa** công thức, bảng, khối code, hình + caption.
- Chunk có hình giữ tham chiếu `figures/...` và caption trong cùng chunk.
- Không overlap; thay bằng `prev_id` / `next_id` / `parent_id` (chuỗi mục cha).

**C2. Metadata mỗi chunk** (Phụ lục E): `chunk_id` ổn định (hash nội dung + đường dẫn), `book`, `subject`, `part`, `chapter`, `section`, `pages`, `type` (concept/example/quiz/problem/summary/equations/figure/answer), `lang`, `equations[]`, `figures[]`, `flags`, `source_file`.

**C3. Embedding.**
- Văn bản đem embed = tiền tố ngữ cảnh (`Physics > Serway 9 > Ch2 > 2.3 …`) + nội dung; tiền tố **không** lưu vào nội dung hiển thị.
- Gọi theo lô lớn (64–128 chunk/request). Ước tính Serway: khoảng 5,7 triệu ký tự ≈ 1,4–1,9 triệu token ≈ vài nghìn chunk, tức **chỉ vài chục request** (đo lại ở M4).
- Lưu `embed_model` + `dim` trong `kb.sqlite`; đổi model ⇒ tự động đánh chỉ mục lại, không trộn vector khác model.
- Cache theo hash chunk; chunk không đổi thì không embed lại.
- Có thể thay bằng ONNX cục bộ nếu máy chịu được (khai báo trong `roles.embed`).

**C4. Truy xuất lai (hybrid).**
- SQLite FTS5 (BM25) + vector (brute-force numpy là đủ cho vài nghìn–vài chục nghìn vector; chuyển sang sqlite-vec/FAISS khi lớn hơn).
- Hợp nhất bằng RRF. Lọc theo `subject/book/chapter/type`.
- **Rerank là tùy chọn**: bật trong YAML, chỉ áp cho top-30 → top-8 và chỉ khi truy vấn; tắt vẫn dùng được.
- Toán/ký hiệu: bảo đảm FTS index cả dạng LaTeX lẫn dạng chữ (`\rho` và `rho`) để tìm được cả hai.

**C5. Bản đồ phân cấp (cho việc viết sách, không phải cho tìm kiếm).**
- Tóm tắt từng mục → từng chương (LLM, có cache, theo lô; ước tính vài trăm mục ⇒ ≤ ~100 request).
- Danh sách khái niệm/định nghĩa/công thức chính theo mục.
- Ghi vào `ch*/index.md` và `book/index.md`. Đây là thứ Claude Code đọc trước để lập dàn ý, thay vì kéo top-k mảnh rời.

**C6. Đa môn.** Mỗi sách một thư mục dưới `library/<môn>/`; `catalog.json` liệt kê môn/sách/ngôn ngữ/trạng thái; bảng thuật ngữ song ngữ Anh–Việt theo môn (xây dần từ các mục có cả hai bản) để truy vấn Việt tìm được tài liệu Anh.

**C7. Giao diện cho Claude Code.**
1. **Duyệt trực tiếp thư mục MD** (mỗi cấp có `index.md`): Claude Code đọc/grep thẳng, không cần server.
2. **CLI** gọn, in JSON:
   - `kb search "<câu hỏi>" --subject physics --book serway-9 --type example --k 8 --json`
   - `kb show <chunk_id>` · `kb outline physics/serway-9 --chapter 2` · `kb figure <id>` · `kb stats`
3. **`CLAUDE.md`** trong thư mục kho mô tả quy trình bắt buộc cho tác vụ tạo sách (C8).
4. (Tùy chọn, sau cùng) bọc CLI thành MCP server.

**C8. Quy trình "tạo sách mới / tài liệu ôn thi".**
`brief` (môn, đối tượng, độ dài, kỳ thi) → `outline.md` (đọc `index.md` các chương liên quan) → với từng mục: `kb search` + đọc chunk nguồn → viết nháp **kèm `chunk_id` nguồn cho mỗi đoạn** → bước kiểm tra (đơn vị, công thức, số liệu đối chiếu chunk nguồn) → ghép sách. Mọi đoạn có thể truy ngược về trang gốc.

---

## 6. Kế hoạch kiểm thử với Serway

### 6.1 Golden set (12 trang, chọn ở M0 bằng `pick_golden.py`)

| Trang | Lý do chọn | Căn cứ |
|---|---|---|
| 68 | Phương trình giới hạn/đạo hàm, ký hiệu `Dt S 0` | đã đo |
| 458 | Ví dụ có `×10⁻⁴`, `ρgh`, `≈` (mũ, ký hiệu font WWDOC) | đã đo |
| 1475 | 7.996 mảnh nhỏ: bài kiểm tra "rác ảnh" | đã đo |
| 1236 | 6.563 lệnh vẽ vector: kiểm tra gom hình | đã đo |
| 879 | 1.673 mảnh nhỏ | đã đo |
| 483 | 796 mảnh + 1.018 lệnh vẽ | đã đo |
| 13 | Trang chữ thuần (Preface) | theo outline |
| 1542 | Bảng tuần hoàn (bảng) | theo outline |
| 1545 | Đáp án (danh sách dày đặc) | theo outline |
| 1578 | Index nhiều cột | theo outline |
| +2 | một trang bài tập cuối chương; một trang mở chương có ảnh lớn | chọn khi chạy |

### 6.2 Tiêu chí chấp nhận (mỗi tiêu chí là một test tự động hoặc bảng kiểm)

| Nhóm | Tiêu chí |
|---|---|
| Ký hiệu | 0 cặp (font, ký tự) chưa ánh xạ trên golden; trang 458 cho ra `1\times10^{-4}\,\mathrm{m^2}` (hoặc tương đương) và `P_{bot}-P_0=\rho g h` |
| Toán | Lấy mẫu ngẫu nhiên 30 công thức, đối chiếu ảnh: ≥ 95% đúng ký hiệu và chỉ số |
| Hình | Số file hình = số caption (±2%) theo từng chương; 0 file < 80 px; 0 file "rác" |
| Cấu trúc | 46 chương, đủ các mục theo outline, thứ tự đúng, không mất trang |
| Chunk | 0 chunk cắt giữa công thức; ≥ 99% chunk có `pages` hợp lệ; mỗi Example nằm trọn 1 chunk |
| Truy xuất | Bộ 30 câu hỏi (sinh từ Quick Quiz/Example, tiếng Anh và tiếng Việt): mục tiêu recall@8 ≥ 85% trên chunk chứa đáp án; đo trước/sau khi bật rerank |
| Vận hành | Kill giữa chừng rồi chạy lại: 0 request lặp; hết hạn mức thì dừng sạch và tiếp tục hôm sau |
| Đạt chuẩn | Mỗi chương `RELEASE-READY` theo mục 9.2 (A+B+C); báo cáo ghi cận trên sai số, không ghi "0%" |
| Chi phí | Báo cáo tổng request/ngày và tổng cho cả sách; không vượt `daily_limit − reserve` |

Các ngưỡng recall/độ chính xác là **mục tiêu đặt ra**, chưa phải kết quả đo; điều chỉnh sau lần chạy M3–M4 đầu tiên nếu có lý do rõ ràng.

### 6.3 Bộ kiểm tra tổng quát hóa (sau Serway)

Cố định 6 tài liệu: (1) PDF scan tiếng Việt; (2) DOCX tiếng Việt có bảng; (3) bộ slide PDF; (4) tài liệu 1 trang; (5) bài báo tiếng Anh 2 cột; (6) tài liệu ~100 trang nhiều hình. Mỗi tài liệu có 3–5 trang chuẩn. Cùng bộ chỉ số; pipeline chỉ được coi là "đa năng" khi cả 7 (kể cả Serway) qua kiểm tra.

---

## 7. Lộ trình (mỗi mốc phải chạy end-to-end; không sang mốc sau khi mốc trước chưa xong)

| Mốc | Thời lượng gợi ý | Nội dung | Xong khi |
|---|---|---|---|
| M0 | 1 ngày | Khung repo, `providers.yaml`, Router + Ledger + Cache, S0 Probe (khởi đầu từ `kb_triage.py`, Phụ lục F), chọn golden set | `kb probe serway.pdf` ra `profile.json` + bảng định tuyến; test provider giả (mock) |
| M1 | 2–3 ngày | S1 cấu trúc, S3 văn bản + toán cục bộ, hiệu chỉnh bảng font (≈ 10 request), S7 lắp ráp **chương 1–2** | Golden về ký hiệu/mũ đạt; chương 2 có MD đọc được |
| M2 | 2–3 ngày | S4 + S5 hình + S6 hàng đợi vision + S8 QA; chạy **chương 1–5**, đo số request thật | Báo cáo QA sạch; có số đo để ngoại suy cả sách |
| M3 | 1–2 ngày chạy nền + thời gian duyệt tay (đo ở M2) | Chạy toàn bộ Serway; `kb verify`; duyệt `flagged` bằng `kb review`; nghiệm thu lấy mẫu từng chương (V7) | `kb audit` báo `RELEASE-READY` cho từng chương (điều kiện A+B+C, mục 9.2) |
| M4 | 2–3 ngày | md2chunk C0–C4, `kb search/show/outline`, bộ 30 câu hỏi | Đạt mục tiêu recall hoặc có phân tích lỗi cụ thể |
| M5 | 3–5 ngày | Nguồn khác: DOCX/EPUB/PPTX, OCR scan tiếng Việt, slide PDF; bộ kiểm tra 6.3 | 7/7 tài liệu qua kiểm tra |
| M6 | 2–3 ngày | C5 bản đồ phân cấp, `CLAUDE.md`, thử tạo **một chương sách mới** từ ≥ 2 nguồn | Chương mới có trích dẫn `chunk_id` kiểm chứng được |

Thứ tự theo loại tài liệu (A → B → C) và các mốc MB1–MB3, MC1–MC3: xem mục 10.5.

Quy tắc chống bỏ hoang: (a) luôn có một lát cắt dọc chạy được (chương 2 từ PDF → MD → chunk → search) trước khi mở rộng chiều ngang; (b) mỗi mốc có hạn chót; quá hạn thì **cắt phạm vi**, không kéo dài; (c) mọi lỗi mới phải thành một test trong golden set trước khi sửa.

---

## 8. Rủi ro và cách xử lý

| Rủi ro | Cách xử lý |
|---|---|
| Bảng font sai một ô gây lỗi hàng loạt | Bảng nằm trong git; mỗi ô có ví dụ ngữ cảnh; test golden; đổi bảng ⇒ phiên bản stage tăng ⇒ chỉ xử lý lại trang có font đó |
| Sách khác dùng font khác | Hiệu chỉnh theo từng sách (~10 request); công cụ `kb fontmap calibrate` tự lập "bảng mẫu" glyph để LLM/người điền |
| Vision trả LaTeX sai nhưng "trông đúng" | Kiểm tra chéo với text cục bộ (tập chữ số/biến), giữ bản cục bộ khi lệch, gắn cờ |
| Hạn mức ngày bị đốt bởi một lỗi lặp | Ledger cứng, giới hạn thử lại, cache; chế độ `--dry-run` in số request dự kiến trước khi chạy |
| Tài liệu có bố cục lạ (2–3 cột, bảng lồng) | Phân loại trang + `confidence`; trang tin cậy thấp vào hàng đợi, không chặn cả sách |
| Nhà cung cấp đổi giá/model/ngừng | Chỉ sửa `providers.yaml` + chạy `kb bench`; cache khóa theo model nên không trộn kết quả |
| Máy yếu | Xử lý theo trang, luồng tuần tự, ghi SQLite từng bước; ảnh render theo yêu cầu; không giữ cả PDF trong RAM (PyMuPDF mở theo trang) |
| Truy xuất kém với toán/ký hiệu | Index cả LaTeX lẫn chữ thường; kiểm bằng bộ 30 câu hỏi; thêm bảng thuật ngữ song ngữ |

---

## 9. "Đạt chuẩn như sách": định nghĩa, kiểm chứng, và giới hạn trung thực

### 9.1 Điều plan này KHÔNG cam kết

Không thể cam kết "đúng 100% từng ký tự". Ba lý do không phụ thuộc vào cách viết code:

1. Không có "bản đúng" dạng máy đọc được để so sánh; cuốn sách chỉ tồn tại dưới dạng PDF đã hỏng ở phần toán.
2. OCR và vision đều có tỷ lệ sai khác 0 (đo thật ở 9.3, V3: OCR đọc `10⁻⁴` thành `1074`).
3. Kiểm tra lấy mẫu chỉ cho **cận trên** của tỷ lệ lỗi, không chứng minh được lỗi bằng 0.

Cam kết thực tế và kiểm tra được: **0 lỗi im lặng**. Mọi chỗ nghi ngờ phải hiện ra, có lý do, và có người quyết định.

### 9.2 Định nghĩa "100%" dùng trong dự án

Một chương chỉ được coi là "đạt chuẩn" và phát hành vào kho khi đạt **cả ba** điều kiện:

| | Điều kiện | Cách kiểm | Mức yêu cầu |
|---|---|---|---|
| A | **Đủ**: mọi trang, mục, đoạn, hình, caption, số hiệu công thức, bài tập, đáp án của chương có mặt trong MD, đúng thứ tự | bất biến tự động trên toàn bộ chương (V1) | 100%, không ngoại lệ |
| B | **Không có mục "chưa kiểm"**: mỗi mục nội dung ở đúng 1 trạng thái: `verified` (≥ 2 kiểm chứng độc lập đồng thuận), `flagged` (có lý do, đang chờ người duyệt), hoặc `errata` (người duyệt xác nhận không sửa được, có ghi chú) | `kb audit` | 100% mục thuộc 3 trạng thái này; `flagged` phải về 0 mới phát hành |
| C | **Nghiệm thu lấy mẫu**: lấy ngẫu nhiên (có seed) ≥ 30 công thức + 10 hình + 10 đoạn văn mỗi chương, người đối chiếu với ảnh trang gốc | V7 | 0 lỗi trong mẫu; nếu có lỗi thì sửa nguyên nhân gốc, chạy lại chương, lấy mẫu mới |

"Như sách" nghĩa là **tương đương nội dung**: văn bản, công thức, số hiệu, bảng, hình + caption, thứ tự mục. Không bao gồm: bố cục/phông/màu đúng từng pixel, số trang, và chữ nằm *bên trong* hình (hình là ảnh crop nên nhìn thấy đủ, nhưng chữ trong hình chỉ tìm kiếm được khi đã sinh mô tả lazy).

### 9.3 Các lớp kiểm chứng (mỗi lớp độc lập với lớp trích xuất)

| Lớp | Phạm vi | Chi phí | Mục đích |
|---|---|---|---|
| **V1** Bất biến cấu trúc | toàn bộ | 0 request | không mất trang/mục/hình/caption; thứ tự đúng (xem S8) |
| **V2** Độ phủ glyph | toàn bộ | 0 request | chương phát hành không còn `⟦font:char⟧` |
| **V3** Đối chiếu OCR ↔ text layer | toàn bộ | 0 request, cục bộ | phát hiện trang mà ảnh và text layer bất đồng |
| **V4** Công thức hiển thị: kiểm chứng kép | công thức có số hiệu + khối `needs_vision` | ×2 request của S6 | 2 nguồn độc lập đồng thuận mới được `verified` |
| **V5** Hình | toàn bộ hình | 0 request | caption khớp hình; crop không cắt lẹm; contact sheet để lướt mắt |
| **V6** Duyệt người có định hướng | chỉ mục `flagged` | thời gian người | giải quyết cái máy không tự quyết được |
| **V7** Nghiệm thu lấy mẫu | mẫu theo chương | thời gian người | cận trên sai số theo chương |
| **V8** (tùy chọn) Kiểm số học ví dụ | các Worked Example có tính số | 0 request | tính lại biểu thức số bằng code, bắt lỗi mà mắt bỏ sót |

**V3: số đo thật trên text layer thô (trước khi sửa ký hiệu).** Render trang 200 dpi, tesseract (eng), so tập từ ≥ 4 chữ cái và so các số:

| Trang | Loại | Khớp từ | Khớp số | Nhận xét |
|---|---|---|---|---|
| 13 | chữ thuần | 99,6% | 94,4% | sạch |
| 68 | toán nhẹ | 99,3% | 82,1% | lệch ở chỉ số/đạo hàm |
| 458 | toán nhiều, ví dụ số | 95,3% | **36,2%** | text layer chứa `1024`, `103`; OCR đọc ra `1074`, `10`, `9` |

Kết luận có điều kiện: V3 **phân biệt được** trang sạch với trang hỏng (36% so với 94%), nên dùng làm bộ phát hiện bất đồng. Nhưng OCR cũng sai ở toán (trang 458 OCR đọc `10⁻⁴` thành `1074`), nên V3 **không được làm trọng tài**. Ngưỡng khởi điểm: khớp số < 90% hoặc khớp từ < 97% thì `flagged`. Đây là ngưỡng tạm, chỉ mới thấy trên 3 trang, phải hiệu chỉnh trên golden set ở M1.

**V4: kiểm chứng kép cho công thức.**
- Hai nguồn độc lập: (a) bản cục bộ đã sửa ký hiệu (S3) và (b) bản vision từ crop; hoặc hai model vision khác nhau cho các khối cục bộ không dựng nổi (phân số, tích phân).
- Chuẩn hóa LaTeX trước khi so (bỏ khoảng trắng, `\left/\right`, `\mathrm`, thứ tự thuật ngữ giao hoán đơn giản). Khớp sau chuẩn hóa ⇒ `verified`; lệch ⇒ `flagged` kèm cả hai phiên bản để người chọn.
- Chỉ báo phụ (không phải trọng tài): dựng lại LaTeX thành ảnh rồi so với crop gốc (ảnh nhị phân, cùng kích thước). Dùng để xếp thứ tự ưu tiên duyệt.
- Chi phí gấp đôi cho phần công thức khó; số thật đo ở M2. Ưu tiên công thức có số hiệu `(2.10)` và công thức trong Worked Example; phần còn lại làm sau nếu còn hạn mức.

**V6: giao diện duyệt người.** `kb review <chương>` mở trang HTML 2 cột (ảnh trang gốc | MD đã dựng, có KaTeX), chỉ liệt kê mục `flagged`, phím tắt: chấp nhận / sửa / ghi errata. Mọi sửa tay ghi vào `corrections/<book>.yaml` và được áp dụng **sau** các stage, nên chạy lại pipeline không làm mất sửa tay.

**V7: nghiệm thu và cận trên sai số (quy tắc "ba").** Nếu lấy n mẫu độc lập và thấy 0 lỗi, tỷ lệ lỗi thật nhỏ hơn khoảng 3/n với độ tin cậy 95%: n = 100 ⇒ dưới 3%; n = 300 ⇒ dưới 1%. Báo cáo sẽ ghi con số cận trên này theo chương, không ghi "0%".

**V8: kiểm số học (tùy chọn, sau M4).** Ví dụ trang 458: `(4.9×10⁴ Pa)(1×10⁻⁴ m²) ≈ 5 N` được tính lại bằng code (có xử lý đơn vị). Chỉ áp cho biểu thức số đơn giản; không đạt thì `flagged`, đạt thì thêm một bằng chứng độc lập.

### 9.4 Cổng phát hành

`kb audit <book>` in, theo chương: tỷ lệ phủ (V1), số mục `verified / flagged / errata`, điểm V3 thấp nhất, cận trên sai số (V7), và trạng thái `RELEASE-READY` chỉ khi đạt A + B + C của 9.2. md2chunk chỉ nạp chương `RELEASE-READY` (chế độ `--allow-flagged` chỉ để thử nghiệm, chunk mang cờ).

### 9.5 Chưa biết và sẽ đo ở M2

- Tỷ lệ mục `flagged` sau S3–S6 trên chương 1–5, từ đó suy ra khối lượng duyệt tay cho cả sách. Nếu quá lớn thì **giảm bằng cách biến mỗi lỗi lặp lại thành một quy tắc/ô bảng font**, không hạ chuẩn.
- Hệ số thực của V4 (chi phí kiểm chứng kép) so với hạn mức 1000 request/ngày.
- Độ chính xác thực của ngưỡng V3 sau khi sửa ký hiệu (hiện chỉ đo trên text layer thô).

---

## 10. Các loại tài liệu (A–F), thứ tự thực hiện và cổng "xong" cho từng loại

Pipeline phải xử lý được cả sáu loại đã gặp: A, B, C ở mục 10.1–10.7; D, E (bài báo khoa học, giáo trình Word in ra PDF) ở mục 10.8–10.9; F (sách chụp từ điện thoại kèm ghi chú viết tay) ở mục 10.10. Mỗi loại đã được khám nghiệm bằng `kb_triage.py` (Phụ lục F) và `kb_vnmath.py` (Phụ lục G); số liệu dưới đây là số đo thật trên các file bạn đưa.

### 10.1 So sánh ba loại

| | **A. Sách giáo trình** | **B. Bài tập từ PowerPoint (mã Việt cũ)** | **C. Bài giảng slide** |
|---|---|---|---|
| File | Serway 9th (tiếng Anh) | `Bài_Tập_Cơ_Học_Chương_2.pdf` | `Bài_Giảng_Quang_Lượng_Tử.pdf` |
| Quy mô | 1622 trang, 55,7 MB | 14 trang 720×540 pt, 243 KB | 91 trang 720×540 pt, 4,3 MB |
| Nguồn tạo | calibre (2013) | PowerPoint 2010 → PDF | PowerPoint rồi qua Ghostscript 9.26 (2022) |
| Outline | 481 mục | không | không |
| Mã chữ | Unicode; lỗi ở font ký hiệu `WWDOC*` | **VNI** (`VNI-Times`): 11.918 ký tự, cả 14 trang | Unicode, chỉ 1 trang (69) lẫn **TCVN3** (`VnTimeBold`, 59 ký tự) và VNI (`Ñ`) |
| Công thức | font ký hiệu tùy biến, phân số xếp chồng | Symbol (235 ký tự), MT Extra (47 ký tự, mũi tên vectơ), phân số bằng thanh kẻ ngang | SymbolMT (423 ký tự, 182 là λ), phân số bằng thanh kẻ, ngoặc nhọn hệ phương trình vẽ bằng ký tự ghép |
| Hình | vector + 381 ảnh thật | vector thuần (13–46 lệnh vẽ/trang), nhãn A, B, C, D, N, P… là chữ | 174 ảnh ≥ 100 px, **nhiều ảnh chứa chữ trong pixel** (biểu đồ, sơ đồ pin mặt trời), 12 trang chỉ có ảnh |
| Lỗi đặc thù của text layer | toán sai im lặng | số thập phân bị đảo (`4,0` thay vì `0,4`); mũi tên vectơ rơi thành khoảng trống | **chữ dính nhau** (`xạtoàn`, `hệsốphát`) ở 124/1162 dòng (10,7%) |
| Đường xử lý chính | bảng font + chỉ số (mục 4) | giải mã VNI + sắp ký tự theo tọa độ + dựng phân số | khoảng trắng theo hình học + OCR ảnh + bảng |

Phân loại trang bằng `kb_triage.py profile` sau khi thêm nhãn `LEGACY_VN`:

| Loại | Phân bố |
|---|---|
| B | LEGACY_VN thuần 7 trang, LEGACY_VN+MATH 3, LEGACY_VN+MATH+FIGURE 3, LEGACY_VN+FIGURE 1 (đủ 14/14 trang có mã cũ) |
| C | FIGURE 55, TEXT 15, IMAGE_ONLY 12, MATH 4, MATH+FIGURE 2, BLANK 2, LEGACY_VN 1 |

### 10.2 Bốn phát hiện chung, đưa vào lõi S3 cho mọi loại

1. **Thứ tự ký tự trong một span có thể khác thứ tự hiển thị.** Ví dụ loại B trang 2: span lưu `4,0` nhưng tọa độ từng ký tự cho thấy `0` ở x = 303,1, dấu phẩy ở 311,4, `4` ở 315,5, tức hiển thị `0,4`. Quy tắc: dùng `rawdict`, nếu x của các ký tự không tăng dần thì sắp lại theo x. Sau khi sửa, `0,4`, `0,2.(−25)`, `0,3.10` đều đúng.
2. **Khoảng trắng phải dựng từ hình học, không tin ký tự trắng trong text layer.** Loại C: `phát xạtoàn phần (độtrưng của vật phát xạ)` được dựng lại thành `phát xạ toàn phần (độ trưng của vật phát xạ)`. Ngưỡng chèn trắng: khoảng cách giữa hai ký tự > 0,18 × cỡ chữ. Thử trên trang 10 với ngưỡng 0,12 và 0,18 ra kết quả đúng ở các dòng mẫu; ngưỡng 0,25 vẫn còn dính chữ. Ngưỡng 0,18 là giá trị chọn từ mẫu nhỏ, phải hiệu chỉnh trên golden set.
3. **Font Symbol/SymbolMT là chuẩn, không cần hiệu chỉnh.** Ký tự đến ở dạng vùng riêng `U+F0xx` = `0xF000 + mã Adobe Symbol` (ví dụ `U+F06C` = λ, `U+F044` = Δ, `U+F071` = θ). Bảng chuẩn (Hy Lạp, `= + − ± × ≤ ≥ ≈ → ⇒ ⇔ √ ∂ ∇ ∑ ∫`) nằm trong `kb_vnmath.py`. Ký tự chưa có trong bảng không bị đoán mà để `⟦symbol:XX⟧` (ví dụ `⟦symbol:ED⟧⟦symbol:EF⟧` là các mảnh của ngoặc nhọn hệ phương trình ở loại C trang 17). Wingdings: `U+F0E0` → `→`, `U+F0A7` → `▪` (mũi tên và gạch đầu dòng trong slide).
4. **Phát hiện mã chữ Việt cũ tự động.** `kb_triage.py profile` gắn `LEGACY_VN` khi tên font khớp `VNI*`, `VnTime*`, `.Vn*`. Giải mã theo **từng span** theo tên font, rồi ghép: một từ có thể lẫn hai bảng mã (loại C trang 69: `Đồng` = `Ñ` của `VNI-Times-Bold` + `ång` của `VnTimeBold`). Bộ phát hiện phụ: tỷ lệ âm tiết tiếng Việt hợp lệ trước và sau giải mã.

**VNI** có bảng tất định, đã kiểm trên 14 trang loại B: tỷ lệ âm tiết hợp lệ tăng từ 0,40–0,62 lên 0,71–0,99 (trang 1: 0,538 → 0,984; trang 14: 0,622 → 0,990). Trang thấp (trang 10: 0,705; trang 11: 0,769; trang 6: 0,824; trang 5: 0,868) do nhiều ký hiệu và viết tắt (`ab`, `ms`, `mg`, `cos`, `kg`…), không phải lỗi giải mã: các từ "không hợp lệ" còn lại chỉ gồm ký hiệu, viết tắt và hai lỗi chính tả có sẵn trong nguồn (`vậtt`, `lòxo`). Lần chạy đầu của mình sai ở dấu mũ kèm thanh (`luaät`, `khoái` không giải mã được; tỷ lệ sau giải mã chỉ đạt 0,64–0,88); lỗi được phát hiện bằng chính phép đo này và đã sửa.

**TCVN3** chưa có bảng đầy đủ đã kiểm chứng. `kb_vnmath.py` chỉ chứa 5 ô đã xác nhận bằng từ nhìn thấy trong bảng ở trang 69 (`Ê`→ấ, `¹`→ạ, `å`→ồ, `Ï`→ẽ, `«`→ô, đủ giải mã `Chất`, `Bạc`, `ồng`, `Kẽm`, `Nhôm`); ký tự khác ra `⟦tcvn3:X⟧` và đi qua `kb fontmap calibrate` như bảng font bình thường.

### 10.3 Loại B (thực hiện ngay sau loại A)

**Công thức.** Phân số là một đường kẻ ngang (nét stroke) cùng các span tử số phía trên và mẫu số phía dưới. `kb_vnmath.py frac` dựng LaTeX theo hình học: lấy hàng chữ gần thanh nhất, chỉ nhận chỉ số trên/dưới kề sát chữ trong hàng đó. Kết quả thật:

| Trang | Kết quả dựng |
|---|---|
| 1 | `a=\frac{v_{1}−v_{o}}{t}=\frac{15−25}{10}=−1m/s^{2}` |
| 1 | `s =\frac{v^{2}_{t}−v^{2}_{0}}{2a}=\frac{0−25^{2}}{2.(−1)}= 312,5 m` |
| 2 | `\frac{0,2.(−25)}{0,1}=50 m/s^{2}` |
| 11 | `μ=\frac{−100−200(−0,74)}{200.10}=0,024` |

Mình đối chiếu bằng mắt với ảnh trang: trong 13 hàng ở các trang 1, 2, 3, 6, 9, 11, **11 hàng đúng**. Hai hàng sai: trang 6 (`10^{−}_{2}`: số mũ âm bị tách làm hai) và trang 9 (`m/s^2` thành `ms_{2}`: dấu phân số chéo của đơn vị bị mất). Trang 10 sai nhiều (căn bậc hai vẽ bằng đường nên chỉ còn `\frac{2}{2}`, cộng thêm thanh ngang của hình vẽ bị nhận nhầm là phân số). Đây là mẫu nhỏ do mình đọc, không phải độ chính xác đo được.

**Các lớp lỗi đẩy sang hàng đợi vision (S4/S6):** căn bậc hai, dấu chéo `m/s` dạng chữ chồng, số mũ tách rời, ngoặc nhọn, và thanh ngang thuộc hình vẽ (phân số giả). Tín hiệu để đẩy: có đường vẽ trong dải công thức không phải thanh ngang đơn, hoặc ký tự `⟦…⟧`, hoặc hàng không khớp V3/V8.

**Chưa kiểm chứng:** mũ vectơ từ `MT Extra` (code đã gắn `\vec{}` vào chữ nằm ngay dưới ký tự dấu, nhưng chưa đối chiếu với ảnh).

**Hình và cấu trúc.** Hình là vector (13–46 lệnh vẽ/trang) kèm caption `Hình 2.9`, `Hình 2.9a/b/c`; áp dụng S5 theo caption `Hình x.y`, nhãn chữ trong hình giữ làm alt-text. Chunk theo **bài**: mỗi `Bài n` là một chunk gồm đề, tóm tắt, lời giải, đáp số và hình; lưu ý tiêu đề `Bài 4` xuất hiện nhiều lần trong file nên định danh chunk dùng `(chủ đề, số trang, Bài n)`.

**Lỗi trong nguồn: ghi `errata`, không sửa im lặng.** `kb audit` (V8, kiểm số học) bắt được:

- Trang 9 đề cho μ = 0,15 trên AB và BC, nhưng lời giải ở trang 10 dùng μ = 0,4 (`a_BC = −0,4·10·√2/2 + 10·√2/2 = 3√2`). Tính lại: với μ = 0,4 ra `a_BC = 4,243 m/s²`, `v_C = 18,57 m/s`, `μ_CD = 0,0243` (khớp lời giải); với μ = 0,15 như đề thì `a_BC = 6,010 m/s²`, `v_C = 19,87 m/s`, `μ_CD = 0,0295`. Tức đáp số trang 10–11 khớp một đề khác với đề in.
- Trang 6: dòng `k = mg/Δl = 0,3.10/3.10⁻² = 100 N/m` không khớp đề (m = 0,5 kg, Δl = 5 cm, tức `0,5.10/5.10⁻²`); kết quả 100 N/m vẫn đúng, chỉ số hiển thị sai.
- Hai lỗi chính tả: `vậtt`, `lòxo`.

Với bạn đang học từ file này, ba điểm trên là chỗ cần tự đối chiếu.

**Kiểm chứng OCR cho tiếng Việt.** Cần `vie.traineddata` (sandbox chỉ có `eng`; mình đã tải bản `tessdata_fast` của `vie` về để thử). Số đo V3 trên loại B, sau giải mã:

| Trang | Khớp từ | Khớp số |
|---|---|---|
| 1 | 98,3% | 51,4% |
| 3 | 92,9% | 60,0% |
| 6 | 85,7% | 61,1% |
| 10 | 85,4% | 51,2% |

Khớp số thấp ngay cả ở các trang mà văn bản đã dựng khớp với ảnh khi mình soi bằng mắt, nên **ngưỡng 90% của Serway sẽ báo giả hầu như mọi trang loại B**. Mình chưa tách được nguyên nhân (OCR đọc sai phân số xếp chồng, hay cách đếm số). Kết luận: ngưỡng V3 phải hiệu chỉnh riêng cho từng loại tài liệu trên golden set của loại đó.

**Nhãn chuẩn cho loại B:** `LEGACY_VN` → giải mã (S3a) → sắp ký tự + dựng khoảng trắng → Symbol/MT Extra → dựng phân số (S4) → phần dư lên vision.

### 10.4 Loại C (chỉ bắt đầu sau khi loại B đạt cổng 10.6)

- **Chữ Unicode** gần như dùng thẳng, nhưng phải dựng khoảng trắng theo hình học (mục 10.2).
- **Ảnh chứa chữ trong pixel** (trang 31 biểu đồ phổ, kích thước 840×575; trang 36 và 61 ảnh 1788×837 / 1672×837; trang 87 sơ đồ pin mặt trời; trang 91): chữ không có trong text layer, không thể tìm được trong kho nếu không xử lý. Cách làm: OCR `vie+eng` cục bộ (miễn phí), vision cho ảnh OCR kém, **sinh ghi chú theo kiểu lazy** (khi chunk chứa ảnh được truy xuất) để không đốt hạn mức; trang `IMAGE_ONLY` có hàng đợi riêng.
- **Công thức:** phân số và chỉ số kiểu `e_{λ}^{vatden}` (trang 17) dựng bằng cùng bộ `frac` của loại B; kết quả trang 17 đúng cho 3 phân số đầu, riêng hệ phương trình có ngoặc nhọn ra `⟦symbol:ED⟧⟦symbol:EF⟧` nên được gắn cờ (đúng thiết kế: không đoán).
- **Bảng** (trang 69): lưới vẽ bằng đường kẻ, ô chữ lẫn TCVN3 và VNI. Giải mã từng span ra `Chất | Bạc | Đ | ồng | Kẽm | Nhôm | Canxi | Natri | Kali` và các số `0,26 … 0,55`. Hai mảnh `Đ` + `ồng` nằm ở hai span khác font nên cần bước **ghép các span sát nhau cùng một hàng** trước khi xuất; chưa làm.
- **Thứ tự đọc slide:** tiêu đề (cỡ chữ lớn nhất, phía trên), khối chữ, chú thích mũi tên; sắp theo hình học. Mỗi slide là một đơn vị chunk; slide kế tiếp cùng tiêu đề có thể gộp.

**Chưa làm với loại C:** chưa chạy V3 (OCR) trên bài giảng này; chưa thử OCR ảnh; chưa dựng bảng; chưa thử chunk. Mình mới đo phần text, ký hiệu, font và khoảng trắng.

### 10.5 Thứ tự thực hiện và các mốc

Thứ tự: **A → B → C**. Loại C chỉ bắt đầu khi loại B đạt cổng 10.6. Mình hiểu "dạng trên" là loại B (bài tập mã VNI); nếu bạn muốn thứ tự khác thì chỉ cần đổi bảng này.

| Mốc | Loại | Thời lượng gợi ý | Nội dung |
|---|---|---|---|
| M0–M4 | A | như mục 7 | Serway, từ khung repo đến truy xuất |
| MB1 | B | 1–2 ngày | Nhận diện `LEGACY_VN`, giải mã VNI, Symbol/MT Extra/Wingdings, sắp ký tự và dựng khoảng trắng theo hình học; chạy `kb_vnmath.py decode/text` trên cả 14 trang |
| MB2 | B | 2–3 ngày | Dựng phân số, chỉ số, vectơ; hàng đợi vision cho căn bậc hai, dấu chéo, ngoặc nhọn; hình vector theo `Hình x.y`; chunk theo `Bài n` |
| MB3 | B | 1–2 ngày | V3 với `vie`, V8 kiểm số học, duyệt 100% 14 trang, lập errata nguồn |
| MC1 | C | 1 ngày | Văn bản Unicode, khoảng trắng hình học, Hy Lạp/Wingdings, slide thành đơn vị, tiêu đề slide |
| MC2 | C | 2–3 ngày | OCR ảnh có chữ, trang `IMAGE_ONLY`, dựng bảng, ghép span đa font, ngoặc nhọn qua vision |
| MC3 | C | 1–2 ngày | Hiệu chỉnh TCVN3, chunk theo slide, V3–V7, duyệt |
| MD1 | D (bài báo khoa học) | 1–2 ngày | Phân loại font theo tỷ trọng, hai cột, phân số kèm cổng vision, chữ trong biểu đồ vào sidecar của hình, đối chiếu tóm tắt với thân bài (đề xuất làm sau C; D nhỏ nên có thể đưa lên trước nếu bạn muốn) |
| MD2 | D | 1 ngày | DOI làm định danh, nối trích dẫn `[n]` với danh mục tài liệu tham khảo |
| ME1 | E (giáo trình Word in PDF) | 2–3 ngày | Heading đánh số (`7.2.3.`), số trang in, chỉ số hóa học theo hình học, bảng tuần hoàn |
| ME2 | E | 2–3 ngày | Ảnh cấu trúc Lewis/phổ (vision lazy), phương trình hóa học, chunk theo mục / ví dụ / bài tập |
| MF1 | F (sách chụp + ghi chú viết tay) | 1–2 ngày | Đường quét: `kb_triage.py scan` thành stage S2b (OCR cục bộ có độ tin cậy, chạy tiếp được), phân loại in / viết tay / trống, `printed_page`, heading theo regex trên dòng OCR |
| MF2 | F | 1–2 ngày | Vision cho trang viết tay (khoảng 18 request), duyệt tay 100% các trang đó, chunk theo mục, tách `source_kind: book` khỏi `source_kind: handwritten_note` |

Hạn mức API: loại B và C nhỏ (14 và 91 trang) nên **không cần vision cho văn bản**; vision chỉ cho các lớp lỗi công thức và ảnh khó. Số request thật phải đo ở MB2/MC2.

### 10.6 Cổng "xong" cho loại B (điều kiện để mở loại C)

1. Đủ 14/14 trang; mọi `Bài n` có đề, lời giải, đáp số (nếu có) và hình (V1).
2. 0 ký tự `⟦…⟧` chưa ánh xạ trong văn bản đã phát hành.
3. Văn xuôi: tỷ lệ âm tiết hợp lệ ≥ 0,95 trên các trang không dày công thức; các từ không hợp lệ còn lại chỉ là ký hiệu, viết tắt hoặc lỗi chính tả nguồn đã liệt kê.
4. Mọi hàng công thức ở trạng thái `verified` hoặc `errata`; `flagged = 0`.
5. Với tài liệu ≤ 20 trang, **duyệt 100% trang** đối chiếu ảnh gốc thay vì lấy mẫu (V7 chỉ dùng cho tài liệu lớn).
6. Danh sách errata nguồn đã ghi (hiện có 3 mục ở 10.3).
7. Ngưỡng V3 riêng cho loại B đã hiệu chỉnh trên golden set của loại B.

Cổng "xong" của loại C làm tương tự: 91/91 slide có mặt; mọi ảnh có ghi chú hoặc nhãn "không có chữ"; bảng trang 69 đúng 100% so với ảnh; V3 và duyệt theo mục 9.2 (91 trang nên dùng lấy mẫu theo V7 với tỷ lệ lấy cao hơn).

### 10.7 Giới hạn trung thực của phần này

- `kb_vnmath.py` là bản thử đã chạy được trên các trang kể trên, **chưa** là module sản xuất: chưa có test, chưa có dựng bảng, chưa ghép span đa font, chưa xử lý căn bậc hai/dấu chéo/ngoặc nhọn.
- Các tỷ lệ đúng/sai ở 10.3 là mẫu nhỏ do mình đối chiếu bằng mắt.
- Bảng TCVN3 mới có 5 ô đã xác nhận. Bảng VNI là bảng chuẩn, đã kiểm trên 14 trang nhưng chưa kiểm với văn bản VNI nào khác.
- Mũ vectơ `MT Extra`, OCR ảnh của loại C và V3 của loại C chưa kiểm.
- Ngưỡng khoảng trắng 0,18 và ngưỡng V3 là giá trị khởi đầu, không phải giá trị đã hiệu chỉnh.

### 10.8 Kiểm thử với ba file mới: bài báo khoa học (loại D) và giáo trình Hóa (loại E)

Ba file: `1__SPB-501-Dinh_Van_Phuc__1-7_.pdf` (bài báo, Tạp chí Xúc tác và Hấp phụ Việt Nam, 7 trang), `4972-BÃ_i_bÃ_o-14215-1-10-20230623.pdf` (bài báo, Tạp chí Khoa học Trường Đại học Cần Thơ, 8 trang) và `HOÁ_ĐC_1_GIÁO_TRÌNH.pdf` (giáo trình, 203 trang).

| | **D. Bài báo (2 file)** | **E. Giáo trình Hóa đại cương** |
|---|---|---|
| Nguồn tạo | Word 365 → PDF, hai cột, A4; 668 KB và 461 KB | Word → "Microsoft: Print To PDF" (2020), letter, 8,1 MB |
| Outline | không | không (có số mục trong thân: `3.1.1.1.`, `5.4.5.1.`, `7.2.3.`, `9.4.`) |
| Font | `SegoeUI-Light`, `CambriaMath`, `TimesNewRoman`, `SymbolMT`, `Arial` | 12 font bị đổi tên thành `CIDFont+F1` … `CIDFont+F12` |
| Mã chữ | Unicode chuẩn, 0 trang mã Việt cũ | Unicode chuẩn, 0 trang mã Việt cũ |
| Công thức | Word Equation (Cambria Math), chữ toán nghiêng Unicode (`𝑞𝑒`), phân số kẻ ngang | công thức dòng có chỉ số, bảng tuần hoàn vector (trang 61: 1257 lệnh vẽ), phương trình hóa học |
| Hình | 5 và 4 ảnh ≥ 100 px; biểu đồ vector (tối đa 67 và 40 lệnh vẽ/trang) | 238 ảnh ≥ 100 px (cấu trúc Lewis, phổ, ảnh chụp), 27 mảnh nhỏ |
| Phân loại trang (`profile`, sau khi sửa) | bài 1: FIGURE 5, MATH 2; bài 2: TEXT 6, FIGURE 2 | FIGURE 73, MATH+FIGURE 71, TEXT 40, MATH 18, BLANK 1 |

**Phát hiện từ lượt kiểm thử, theo thứ tự quan trọng:**

1. **Phân loại font theo tên bị hỏng trên 2 trong 3 file mới.** Giáo trình Hóa: không font nào khớp danh sách tên (0% ký tự), nên toàn bộ 203 trang bị gắn "có toán" (144 `MATH+FIGURE`, 58 `MATH`). Bài báo thứ nhất: `SegoeUI-Light` (font thân bài) không có trong danh sách nên 22.080 ký tự chữ thân bài bị đếm là ký hiệu. Sửa trong `kb_triage.py` (`ensure_roles`): nếu font khớp tên chiếm dưới 80% ký tự thì chuyển sang quy tắc tỷ trọng (font chiếm ≥ 1% ký tự là font thân, phần đuôi là ứng viên ký hiệu). Hồi quy: Serway vẫn dùng quy tắc tên (99% ký tự khớp) và ra đúng 283 cặp, 115 cặp phủ 99%. Hạn chế đã biết: quy tắc tỷ trọng đẩy cả font thường ít dùng (ví dụ `TimesNewRoman`, `Arial` với 55 và 33 ký tự ở bài báo thứ nhất) vào danh sách ứng viên; ứng viên chỉ được coi là cần bảng ánh xạ khi mã hóa là `Custom`/không chuẩn, không mặc định là ký hiệu.
2. **Tín hiệu `ToUnicode` không đủ để tin font.** Trong Serway, `WWDOC01` có `ToUnicode = yes` nhưng vẫn ánh xạ sai; ngược lại các font `WinAnsi, uni = no` ở bài báo hoàn toàn bình thường. Tín hiệu rủi ro đáng dùng hơn: mã hóa `Custom` (Type 1) kèm font thuộc đuôi tỷ trọng; mã chữ Việt cũ phát hiện thêm bằng tên (`VNI`, `VnTime`) và tỷ lệ âm tiết hợp lệ.
3. **Chữ toán Word dùng khối ký tự toán Unicode (`U+1D400`–`U+1D7FF`).** `kb_vnmath.py` đổi riêng khối này về chữ thường (`fold_math_alnum`) mà không dùng NFKC toàn chuỗi, vì NFKC làm mất chỉ số trên Unicode (`m²` thành `m2`). Kết quả: `q_{e}=\frac{C_{o}− C_{e}}{m}× V` (bài 1, công thức 1) và `X (%) =\frac{m_{1}−m_{2}}{m_{1}}× 100` (bài 2, công thức 1) đều đúng.
4. **Hai cột làm công thức dính chữ lân cận.** Lần chạy đầu ghép cả dòng văn xuôi của cột bên cạnh vào công thức (ví dụ `liệu than sinh học từ JA được tính theo công thức (1) và q_{e}=…`). Sửa: chỉ lấy dải liên tục theo x (tách ở khoảng trống > 1,3 × cỡ chữ) và nhận số hiệu `(n)` căn lề phải làm nhãn. Cổng chất lượng mới: tử/mẫu có từ ≥ 4 chữ cái, hoặc có dấu gạch chéo Unicode `⁄` (phân số lồng trong số mũ), thì xuất `⟦NEEDS_VISION⟧` kèm bản dựng thử thay vì LaTeX sai.
5. **Số hàng tự dựng và hàng chuyển vision, mọi tài liệu có phân số:**

| Tài liệu | Hàng có phân số | Tự dựng | Chuyển vision |
|---|---|---|---|
| B (bài tập, 14 trang) | 34 | 30 | 4 |
| C (bài giảng, 91 slide) | 25 | 17 | 8 |
| D bài 1 (7 trang) | 13 | 3 | 10 |
| D bài 2 (8 trang) | 6 | 3 | 3 |

"Tự dựng" không có nghĩa là đúng. Mình chỉ đối chiếu bằng mắt các trang có công thức đánh số: bài 1 trang 2–3 và bài 2 trang 3–4. Trong đó 5 hàng tự dựng đúng cấu trúc (bài 1: công thức (1) và (7); bài 2: (1), (2), (4)), còn công thức (3) và (5) của bài 1 (chỉ số trên và dưới chồng nhau, phân số lồng trong số mũ `C_e^{1/n_s}`) và công thức (5) của bài 2 (tử số bị lẫn văn xuôi) bị chuyển sang vision đúng chỗ. Phần còn lại của 13 và 6 hàng (kể cả các thanh ngang thuộc bảng hoặc trục biểu đồ) chưa được soi từng hàng. Với loại B, 4 hàng bị chuyển vision cũng chưa được đối chiếu với danh sách hàng sai đã biết (trang 6, 9, 10).

6. **Chữ trong biểu đồ lẫn vào dòng chữ thân bài.** Bài 2: số khối chữ nằm trọn trong cụm hình vẽ là 8 (trang 4), 25 (trang 5) và 26 (trang 6), phần lớn là nhãn trục và chú giải. Quy tắc cho S5: khối chữ nằm trọn trong cụm hình thì chuyển vào sidecar của hình (`chart_text`) và không đưa vào văn bản thân bài.
7. **Chỉ số hóa học bị dẹt trong text layer.** Bảng tuần hoàn (giáo trình, trang 61) cho `2s22p1` thay vì 2s²2p¹. Hình học khôi phục được số mũ (`3s^{1}`, `3s^{2}`), nhưng khi gom theo ô bảng còn lệch (`^{2}3p^{1}`). Đây là kết quả chưa sạch, cần dựng bảng theo đường kẻ trước.
8. **Số trang in nằm ở đầu trang.** Giáo trình: trang PDF 24 in số `22`, trang PDF 5 in số `3`. Lưu `printed_page` riêng khỏi `pdf_page` (chỉ kiểm hai trang này).
9. **Định danh tài liệu không dùng tên file.** Tên `4972-BÃ_i_bÃ_o-…` bị hỏng mã hóa và **không khôi phục được** (thử giải ngược ra ký tự thay thế `�`). Plan dùng DOI trích từ trang 1 (cả hai bài đều trích được: `10.51316/jca.2023.001`, `10.22144/ctu.jvn.2023.124`), nếu không có thì dùng băm nội dung. Metadata `Title` không đáng tin: bài 1 ghi chính DOI, bài 2 để trống.
10. **Kiểm tra nhất quán nội bộ cần so theo cặp (đối tượng, giá trị).** Bài 2 (vỏ sầu riêng và vỏ mít): tóm tắt nói sầu riêng ẩm 85%, mít 81,7%, hiệu suất than 39% và 39,7%; thân bài nói mít 85% / sầu riêng 81% và sầu riêng 39,7% / mít 39%, tức đảo ngược. Phép kiểm "số có trong tóm tắt mà không có trong thân bài" chỉ bắt được `81,7` và `53,4`; **không bắt được hai chỗ đảo** vì các con số đó có mặt ở cả hai nơi. Thêm trong bài này: câu dẫn "Độ ẩm … thể hiện trên Hình 2" trong khi biểu đồ độ ẩm là Hình 3.
11. **Nghi vấn lỗi nguồn ở bài 1 (ghi `errata` nghi vấn, không sửa):** công thức (2) in `H (%) = (C₀ − Cₑ)/m × 100` (chia cho khối lượng chất hấp phụ, đơn vị không phải %; dạng thường dùng là chia cho C₀); văn bản định nghĩa `n_F` trong khoảng (0, 1) nhưng báo cáo giá trị 2,19 và "n từ 1 đến 10"; Bảng 1 ghi `β` của Dubinin–Radushkevich theo mol²/J² trong khi E = 1/√(2β) = 2,84 ≈ 2,85 kJ/mol chỉ khớp nếu β tính theo mol²/kJ². Đây là các điểm mình thấy bất thường khi đọc, cần tác giả hoặc người đọc xác nhận.
12. **Nội dung do giao diện chat trích sẵn có thể chứa bản sao thừa.** Trong nội dung trích sẵn của bài 1, Bảng 1 xuất hiện hai lần (một bản dùng dấu phẩy thập phân, một bản dấu chấm). Khi trích bằng PyMuPDF chỉ có một bản. Pipeline phải dùng lượt trích riêng của mình, không dùng văn bản do nền tảng cung cấp.

**V3 (đối chiếu OCR `vie`) trên 12 trang của ba file mới:**

| Tài liệu | Trang | Khớp từ | Khớp số | Gắn cờ theo ngưỡng Serway (90% số, 97% từ) |
|---|---|---|---|---|
| D bài 1 | 1 / 3 / 4 / 5 | 95,2 / 85,7 / 100 / 100 | 72,9 / 73,0 / 97,6 / 90,4 | trang 1, 3 |
| D bài 2 | 1 / 2 / 4 / 5 | 87,8 / 93,7 / 93,1 / 96,0 | 96,4 / 91,0 / 73,9 / 86,8 | cả 4 trang |
| E | 5 / 24 / 61 / 100 | 92,3 / 100 / 90,0 / 100 | 77,8 / 93,3 / 62,5 / 67,5 | trang 5, 61, 100 |

Tổng cộng **9/12 trang bị gắn cờ**, trong khi văn bản đã dựng của hai bài báo khớp với ảnh khi mình đọc ở các trang đã soi. Kết luận giống mục 10.3: ngưỡng của Serway không dùng được cho loại tài liệu khác; V3 chỉ để xếp ưu tiên duyệt và ngưỡng phải hiệu chỉnh trên golden set của từng loại.

**Chưa kiểm thử:** thứ tự đọc hai cột (chưa so từng trang), phương trình hóa học và chỉ số `H₂O` trong giáo trình, ảnh cấu trúc Lewis và phổ, dựng bảng, chunk, và mọi request vision. Các công thức đã thử chỉ là mẫu nhỏ nêu ở mục 5 của danh sách trên.

### 10.9 Thay đổi rút ra cho lõi pipeline (đã cài trong hai script, trừ mục ghi "chưa cài")

1. S2: phân loại font theo tên, tự chuyển sang tỷ trọng khi tên không khớp (cài trong `kb_triage.py`).
2. S3: đổi khối ký tự toán Unicode về chữ thường (cài trong `kb_vnmath.py`).
3. S4: công thức chỉ lấy dải liên tục theo x, có số hiệu căn lề phải, có cổng chất lượng sang vision (cài).
4. S5: chữ nằm trong cụm hình vào sidecar của hình (chưa cài; mới đo được số khối chữ ở mục 6).
5. S1: định danh bằng DOI hoặc băm nội dung, `pdf_page` tách khỏi `printed_page` (chưa cài).
6. V8 mở rộng: so khớp theo cặp (đối tượng, giá trị) giữa tóm tắt và thân bài, và kiểm đơn vị/thứ nguyên của công thức (chưa cài).

### 10.10 Loại F: sách chụp từ điện thoại kèm ghi chú viết tay (`CNXHKH.pdf`)

Đây là loại không có text layer: đường xử lý chính là OCR, nên mình đo OCR trên **toàn bộ 293 trang** thay vì lấy mẫu.

**Hồ sơ.** 293 trang A4, 32,9 MB, do `iOS Version 27.3 Quartz PDFContext` tạo ngày 10/11/2026, không có outline, không gắn thẻ. 273 trang là một ảnh JPEG duy nhất cỡ khoảng 738×1283 px (ước tính 73–110 ppi), 19 trang không có ảnh mà chứa nét vẽ vector (ví dụ trang 133 và 286: 233 và 302 đường nét cùng 46 vùng tô), 1 trang (trang 1) là giấy kẻ dòng vẽ bằng vector. Nội dung nhìn thấy: giáo trình in *Chủ nghĩa xã hội khoa học* (Bộ Giáo dục và Đào tạo, Nhà xuất bản Chính trị quốc gia Sự thật, 2021) xen lẫn trang giấy kẻ dòng trống và **các trang ghi chú viết tay của người dùng**.

**Kết quả OCR bằng `tesseract` với `vie.traineddata` (`kb_triage.py scan`, `--psm 6`, 293/293 trang):**

| Loại trang (suy từ độ tin cậy `conf` và tỷ lệ âm tiết hợp lệ `syl`) | Số trang | Số đo |
|---|---|---|
| `PRINTED` (conf ≥ 80 và syl ≥ 0,85) | 272 | trung bình 303 từ/trang, conf 95,5, syl 0,988 |
| `PRINTED_LOW` | 1 (trang 5: danh sách Hội đồng biên soạn) | conf 92,6 nhưng syl 0,722 do tên riêng |
| `HANDWRITTEN_OR_HARD` | 18 (trang 133–135, 137–138, 149–150, 169, 284–293) | conf 34,4, syl 0,549, khoảng 39 "từ" rác/trang |
| `BLANK_OR_COVER` | 2 (trang 1 và 171) | dưới 5 từ |

Thời gian: 293 trang mất khoảng 9 phút trên **1 lõi CPU** trong sandbox (khoảng 1,7–1,9 giây/trang). Lần chạy đầu gom hết 293 trang trong một lệnh bị cắt ở giới hạn 300 giây, nên mình phải chia thành ba đợt có ghi kết quả dần ra file. Bài học áp dụng cho máy bạn: mỗi trang là một việc độc lập, ghi xong từng trang, chạy lại không làm lại việc đã xong (đã cài trong `scan`: kiểm tra chạy lại 5 trang xong thì xử lý thêm 0 trang).

**Phát hiện:**

1. **Trang viết tay là nét vẽ vector, phát hiện được miễn phí.** Cả 18 trang `HANDWRITTEN_OR_HARD` đều nằm trong 19 trang mà `kb_triage.py profile` gắn `FIGURE` (không ảnh, hàng trăm đường nét); trang thứ 19 (trang 171) là trang gần trống. Tức bộ phát hiện này bắt đủ 18/18 trang viết tay và báo nhầm 1 trang trống, chưa cần OCR.
2. **Text layer của trang viết tay là chữ nhận dạng từ nét viết của iOS và không dùng được.** Ví dụ trang 133: `- Ban ch la | nhan dan | sai +ni`; trang 286: `Co so | ... | giai pl`: mất dấu tiếng Việt và lẫn ký tự rác. `tesseract` cũng đọc rác trên các trang này (conf 28–32). Hướng đi: render trang, nhờ vision phiên âm chữ viết tay (18 request, khoảng 1,8% hạn mức một ngày nếu mỗi trang một request) và gắn `flagged` mặc định vì độ tin cậy của chữ viết tay thấp.
3. **Trang in đọc tốt ở 110 ppi.** Trang 50 mình đọc đối chiếu với ảnh: đoạn "là phạm trù trung tâm, nguyên lý xuất phát của chủ nghĩa xã hội khoa học…" và các tiêu đề (`I- QUAN ĐIỂM CƠ BẢN CỦA CHỦ NGHĨA MÁC - LÊNIN…`, `1. Khái niệm và đặc điểm…`, `a) Khái niệm giai cấp công nhân`) khớp. Tỷ lệ âm tiết hợp lệ chỉ cho biết văn bản có dạng tiếng Việt, **không chứng minh từng ký tự đúng**; mình chưa có bản đúng để so, và chưa thử phóng to ảnh hay đổi `--psm` (lần thử phóng to lỗi do cấu hình tesseract và chưa chạy lại).
4. **Số trang in khác số trang PDF.** Trang PDF 50 in số `52` ở góc dưới (chỉ nhìn một trang); cần đọc số này từ OCR và lưu thành `printed_page`.
5. **Cấu trúc nằm trong chữ, không có outline.** Heading theo mẫu `I-`, `1.`, `a)`; S1 dùng regex trên dòng OCR cộng một request xác nhận (chưa thử).
6. **Một file trộn hai loại nội dung.** Trang sách in và ghi chú cá nhân phải được tách: mỗi chunk mang `source_kind: book` hoặc `source_kind: handwritten_note`, vì ghi chú viết tay không phải nguồn trích dẫn của sách và độ tin cậy khác hẳn.

**Cổng "xong" cho loại F:** 293/293 trang có trạng thái; trang `PRINTED` có conf < 80 hoặc syl < 0,85 được duyệt; 100% trang viết tay được duyệt tay; bộ phát hiện trang viết tay giữ 18/18; nghiệm thu lấy mẫu mục 9.3 (V7) cho 272 trang in.

**Chưa kiểm:** độ chính xác ký tự của OCR (chưa có bản đúng), ảnh hưởng của phóng to và độ nghiêng ảnh, dựng heading, vision cho chữ viết tay, chunk và truy xuất.

---

## Phụ lục A: lệnh CLI

```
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

# Công cụ thử nghiệm đã chạy được (Phụ lục F và G):
python kb_triage.py inventory|profile|outline|fontcensus|spans|ocrcheck|repair|scan <pdf> ...
python kb_vnmath.py decode|spaces|frac|text <pdf> ...    # mã Việt cũ, khoảng trắng, phân số
```

## Phụ lục B: Ledger (rút gọn)

```python
# kb/core/ledger.py
import sqlite3, time

class Ledger:
    def __init__(self, db, budget_cfg):
        self.db, self.cfg = db, budget_cfg
        self.db.execute("""CREATE TABLE IF NOT EXISTS api_calls(
            ts REAL, provider TEXT, role TEXT, ok INT, cache_hit INT DEFAULT 0)""")

    def used_today(self, provider):
        start = time.time() - (time.time() % 86400)          # ngày UTC
        return self.db.execute(
            "SELECT COUNT(*) FROM api_calls WHERE provider=? AND ts>=? AND cache_hit=0",
            (provider, start)).fetchone()[0]

    def can_spend(self, provider):
        c = self.cfg.get(provider)
        if not c: return True                                 # provider cục bộ: không giới hạn
        return self.used_today(provider) < c["daily_limit"] - c["reserve"]

    def record(self, provider, role, ok, cache_hit=False):
        self.db.execute("INSERT INTO api_calls VALUES(?,?,?,?,?)",
                        (time.time(), provider, role, int(ok), int(cache_hit)))
        self.db.commit()
```

## Phụ lục C: sửa ký hiệu theo font và khôi phục chỉ số

**C.1 Dữ liệu quan sát được trên trang 458 (đối chiếu theo ngữ cảnh vật lý):**

| (font, ký tự trong text layer) | Ý nghĩa thật |
|---|---|
| (WWDOC01, `5`) | `=` |
| (WWDOC01, `3`) | `×` |
| (WWDOC01, `2`) | `−` |
| (WWDOC01, `r`) | `ρ` |
| (WWDOC03, `<`) | `≈` |

Các ô khác (ví dụ `D`→`Δ`, `S`→`→` ở một số font, `;`→`≡`) **phải xác nhận bằng ảnh glyph** ở bước hiệu chỉnh, không suy luận từ ngữ cảnh.

**C.2 Định dạng `fontmaps/serway-9.yaml`:**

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

**C.3 Luật chỉ số trên/dưới (từ số đo thật: thân 9,5 pt; chỉ số 6,4 pt; lệch −3,2 / +2,3 pt):**

```python
def level(span_size, span_y, base_size, base_y):
    if span_size < 0.8 * base_size:
        dy = span_y - base_y              # origin y của PyMuPDF: nhỏ hơn = cao hơn
        if dy < -0.20 * base_size: return "sup"
        if dy >  0.15 * base_size: return "sub"
    return "base"

def line_to_tex(spans, fontmap, base_size, base_y):
    out, prev = [], "base"
    for sp in spans:
        lv = level(sp["size"], sp["origin"][1], base_size, base_y)
        txt = "".join(map_char(sp["font"], ch, fontmap) for ch in sp["text"])
        if lv != prev:
            if prev in ("sup", "sub"): out.append("}")
            if lv == "sup": out.append("^{")
            if lv == "sub": out.append("_{")
            prev = lv
        out.append(txt)
    if prev in ("sup", "sub"): out.append("}")
    return "".join(out)

def map_char(font, ch, fontmap):
    f = font.split("+")[-1]               # bỏ tiền tố subset ABCDEF+
    m = fontmap.get(f, {}).get(ch)
    if m: return m["tex"]
    if f in fontmap or is_symbol_font(f): # font ký hiệu mà không có ô => KHÔNG đoán
        return f"⟦{f}:{ch}⟧"              # đánh dấu, hạ confidence
    return ch
```

Ví dụ kỳ vọng với trang 458: các span `10` (thân) + `2`(WWDOC01, mũ → `-`) + `4`(mũ) ⇒ `10^{-4}`. Việc bọc `$...$` quanh các đoạn "giống toán" (span font ký hiệu, chữ nghiêng biến, mũ/chỉ số, toán tử giữa chúng) là bước ghép riêng; kiểm bằng golden set, chưa coi là xong khi chưa qua tiêu chí mục 6.2.

## Phụ lục D: prompt vision cho crop công thức

```
Bạn nhận N ảnh crop công thức từ giáo trình vật lý. Với mỗi ảnh, trả về LaTeX chính xác.
Quy tắc:
- Chỉ phiên âm đúng những gì nhìn thấy; không sửa, không rút gọn, không giải thích.
- Giữ nguyên số hiệu công thức nếu có, ví dụ (2.10) -> đặt trong trường "label".
- Mỗi ảnh kèm "gợi ý văn bản thô" (có thể sai ký hiệu): dùng để đối chiếu chữ số/biến, KHÔNG sao chép ký hiệu từ đó.
- Nếu không đọc được: {"id": k, "latex": null, "reason": "..."}.
Chỉ trả JSON hợp lệ, không markdown:
[{"id": 1, "latex": "...", "label": "(2.10)"}, ...]
```

Kiểm tra sau khi nhận: JSON parse được; ngoặc `{}` cân bằng; tập chữ số và biến trong `latex` khớp gợi ý cục bộ; không khớp ⇒ giữ bản cục bộ + cờ `vision_mismatch`.

## Phụ lục E: schema

**Front matter mục MD**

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
flags: []             # ví dụ: ["unmapped_glyph", "vision_mismatch"]
stage_versions: { textmath: "1.0", figures: "1.0" }
---
```

**Chunk (một dòng trong `chunks.jsonl`)**

```json
{
  "chunk_id": "serway-9:ch02:2.3:ex2.4:a1b2c3",
  "book": "serway-9", "subject": "physics",
  "part": 1, "chapter": 2, "section": "2.3",
  "type": "example", "lang": "en",
  "pages": [66, 67],
  "text": "…markdown của chunk…",
  "equations": ["x_f = x_i + v_x t"],
  "figures": ["figures/fig-2.7.png"],
  "prev_id": "…", "next_id": "…", "parent_id": "serway-9:ch02:2.3",
  "flags": [],
  "source_file": "ch02-motion-in-one-dimension/02.3-particle-under-constant-velocity.md",
  "content_hash": "…"
}
```


## Phụ lục F: Cách khám nghiệm cuốn Serway (quy trình tái lập được)

### F.1 Mục đích

Biến cảm giác "hỗn độn" thành số đo **trước khi** viết pipeline. Mọi quyết định ở mục 0–5 xuất phát từ các bước dưới đây, và script `kb_triage.py` (F.6) tái lập lại các con số đó. Thời gian đo trong sandbox: `profile` ≈ 26 s, `fontcensus` ≈ 7 s cho 1622 trang; 0 request API.

### F.2 Nhật ký 9 bước: câu hỏi → lệnh → phát hiện → quyết định

| # | Câu hỏi | Lệnh | Phát hiện ở Serway | Quyết định thiết kế |
|---|---|---|---|---|
| 1 | Quy mô, nguồn gốc, có file đính kèm? | `inventory` (`pdfinfo`, `pdfdetach`) | 1622 trang, 55,7 MB, tạo bằng calibre 2013, 0 file đính kèm | Lập ngân sách theo trang; không có phụ kiện cần xử lý |
| 2 | Có text layer không? | `inventory` (`pdffonts`) | Có font nhúng, không phải scan | OCR không phải đường chính |
| 3 | Có cấu trúc sẵn không? | `outline` | 481 mục (cấp 1/2/3 = 25/52/404): Part, 46 chương, từng mục | S1 dùng outline, không nhờ LLM |
| 4 | "Có bao nhiêu hình?" | `inventory` + `profile` | `pdfimages -list` 13.106 dòng; PyMuPDF 42.661 mảnh; chỉ 381 ảnh ≥ 100 px | Không "extract all"; hình lấy theo caption + vùng vẽ |
| 5 | Mỗi trang thuộc loại nào? | `profile` | MATH 1109, FIGURE 1081, TEXT 168, còn lại là trang trắng/ảnh | Định tuyến S2; phần lớn trang cần đường toán/hình |
| 6 | Text layer có thật sự đúng? | `spans`, `repair`, đọc mẫu trang 68, 458 | `Pbot 2 P0 5 rgh` = P_bot − P₀ = ρgh; `1 3 1024 m2` = 1×10⁻⁴ m² | Phát hiện then chốt: lỗi im lặng ở font ký hiệu |
| 7 | Lỗi có theo quy luật không? | `spans` (font, size, y của từng span) | Lỗi gắn với font (WWDOC01…); mũ/chỉ số khác size (6,4 vs 9,5) và khác y | Hai luật xác định: bảng font + hình học |
| 8 | Bảng ánh xạ lớn cỡ nào? | `fontcensus` | 42 font, 283 cặp, 115 cặp phủ 99% | Hiệu chỉnh 1 lần/cuốn, khoảng 8–15 request |
| 9 | Sửa thử có hiệu quả không? Máy có tự bắt được trang hỏng không? | `repair`, `ocrcheck` | Trang 458 sửa đúng; trang 68 để lại `⟦font:char⟧` và sai ở phân số; OCR phân biệt 94% (trang 13) với 36% (trang 458) | S4 chuyển phân số sang vision; V3 làm bộ phát hiện bất đồng |

Ở bước 6 mình đối chiếu bằng **ngữ cảnh vật lý** (P_bot − P₀ = ρgh; 1 cm² = 1×10⁻⁴ m²), chưa mở ảnh trang để so từng ký hiệu. Việc so từng ô trong bảng font với ảnh glyph là việc của bước hiệu chỉnh ở M1.

### F.3 Bài học và bẫy đã gặp

- **Con số "số hình" tùy định nghĩa.** `pdfimages -list` (13.106) và PyMuPDF (42.661) cùng mô tả một file nhưng đếm khác nhau, và cả hai đều không phải số hình của sách. Số hình thật chỉ lấy được qua caption.
- **Heuristic regex là cách đo yếu.** Lần đầu mình đếm trang toán hỏng bằng regex trên text đã hỏng (` 5 `, `Dt`…) và ra ~1180 trang. Phép đo dựa trên tỷ lệ ký tự font ký hiệu ra 1109 trang. Hai số cùng bậc nhưng không bằng nhau; plan dùng số theo font vì tái lập được và không phụ thuộc kiểu lỗi riêng của một cuốn.
- **Danh sách font thân (`BODY_FONTS`) quyết định kết quả census.** Bản đầu thiếu Arial nên đếm thừa 396 ký tự chữ thường vào "ký hiệu" (303 cặp, 124 cặp phủ 99%); bản script hiện tại ra 283 và 115. Với mỗi sách mới, xem `fontcensus` trước rồi mới chốt danh sách này.
- **Dùng `import pymupdf`** (tên `fitz` đã bị đánh dấu lỗi thời). MuPDF in cảnh báo vô hại ở sách này ("Invalid Font Weight", "truncated sample function stream"); script tắt chúng bằng `mupdf_display_errors(False)`, bật lại khi cần gỡ lỗi.
- **Luật chỉ số trên/dưới chỉ đáng tin trên dòng một baseline.** Trên dòng phân số xếp chồng, chỉ số dưới `x` của `dv_x` bị đọc thành mũ (`dv^{x}`). Đó là lý do S4 tách các dòng xếp chồng sang vision.
- **Ngưỡng `ocrcheck` (90% số, 97% từ) mới dựa trên 3 trang.** Phải hiệu chỉnh trên golden set.
- **Thiếu gói ngôn ngữ tesseract làm `ocrcheck` ra 0% im lặng.** Khi đóng gói dữ liệu mình chạy `--lang eng` trong lúc `TESSDATA_PREFIX` trỏ tới thư mục chỉ có `vie`; kết quả 0% trông như "trang hỏng" chứ không như lỗi cấu hình. Đã sửa: `ocrcheck` và `scan` dừng và báo lỗi rõ khi tesseract không trả về văn bản (`scan` không ghi trang đó).

**Những gì CHƯA làm:** chưa mở ảnh render để so từng ký hiệu; chưa chạy request vision nào; chưa thử tách hình theo caption; chưa thử chunk/embed/truy xuất; mọi con số về hạn mức API là ước tính.

### F.4 Ánh xạ sang pipeline

| Lệnh trong `kb_triage.py` | Trở thành | Vai trò |
|---|---|---|
| `inventory` + `profile` + `outline` | `kb probe` (S0–S2) | hồ sơ tài liệu và bảng định tuyến |
| `fontcensus` | đầu vào của `kb fontmap calibrate` | lập bảng mẫu glyph cho hiệu chỉnh |
| `spans` | công cụ gỡ lỗi `kb debug spans` | soi font/size/y từng span |
| `repair` | lõi của `textmath.py` (S3) | sửa ký hiệu + chỉ số |
| `ocrcheck` | V3 trong `kb verify` | phát hiện bất đồng giữa ảnh và text layer |

Ở M0: đưa `kb_triage.py` vào repo làm điểm xuất phát, tách từng lệnh thành module, thêm test trên golden set.

### F.5 Checklist khám nghiệm tài liệu mới (áp dụng cho mọi nguồn, không riêng Serway)

| Quan sát | Hành động |
|---|---|
| `pdffonts` không có font nào | Tài liệu scan: đường OCR cục bộ (`kb_triage.py scan`, tesseract `vie`), trang khó mới gọi vision; đã đo ở mục 10.10 (272/293 trang in đạt conf TB 95,5) |
| Font `emb: no` hoặc encoding `Custom`/`Identity-H` không kèm ToUnicode | Text layer có thể sai: chạy `fontcensus` rồi lập bảng font, hoặc render + vision cho vùng đó |
| Tỷ lệ ký tự font ký hiệu cao, nhiều font tên lạ (kiểu `WWDOC`, `Pi`) | Bảng ánh xạ theo font (Phụ lục C) |
| Mảnh nhỏ ≫ ảnh lớn; nhiều lệnh vẽ | Không "extract all"; render vùng hình theo caption |
| Không có outline | Heuristic heading (cỡ chữ, in đậm, regex `^\d+\.\d+`, `Chương`) + 1 request xác nhận cây mục |
| Nhiều trang `chars < 50` có ảnh lớn | Slide hoặc scan hỗn hợp: phân loại `IMAGE_ONLY`, xử lý theo trang |
| `ocrcheck` trên ~10 trang ngẫu nhiên: tỷ lệ `FLAGGED` cao | Dự báo khối lượng duyệt tay; làm trước `kb fontmap calibrate` |
| Tài liệu tiếng Việt | Chuẩn hóa Unicode NFC. `profile` gắn `LEGACY_VN` khi gặp font `VNI*`, `VnTime*`, `.Vn*` (đã gặp ở loại B và C, xem mục 10); giải mã bằng `kb_vnmath.py` rồi kiểm tỷ lệ âm tiết hợp lệ trước/sau |

Quy trình: `inventory` → `outline` → `profile` → đọc mẫu 5 trang đại diện đối chiếu với ảnh trang (bằng mắt) → `fontcensus` nếu thấy dấu hiệu lạ → `ocrcheck` ~10 trang → ghi kết quả vào `profile.json` và `book.json` để S2 định tuyến.

### F.6 Mã nguồn `kb_triage.py` (đã chạy thử trên Serway)

Đã chạy đủ các lệnh `outline`, `spans`, `repair`, `ocrcheck`, `fontcensus`, `profile`, `inventory` trên file Serway; số liệu ở mục 0 và F.2 lấy từ các lần chạy này. Sau khi thêm nhãn `LEGACY_VN` và font `VNI|VnTime|.Vn` vào danh sách font thân, đã chạy lại `fontcensus` trên Serway và ra đúng số cũ (283 cặp, 115 cặp phủ 99%). Sau khi thêm quy tắc tỷ trọng (`ensure_roles`, mục 10.8), Serway vẫn dùng quy tắc tên (99% ký tự khớp) nên các số này không đổi. Lệnh `scan` (OCR cục bộ, chạy tiếp được) được dùng ở mục 10.10. `repair` chỉ chứa 5 ô bảng font đã xác nhận ở trang 458; ký tự font ký hiệu nào chưa có trong bảng được đánh dấu `⟦font:ký tự⟧`, không đoán.

```python
#!/usr/bin/env python3
"""kb_triage.py: khám nghiệm một PDF TRƯỚC KHI viết pipeline.

Tái lập đúng quy trình đã chạy trên Serway 9th. Cần: pymupdf, poppler-utils
(pdfinfo/pdffonts/pdfimages/pdfdetach), và tesseract nếu dùng `ocrcheck`.

  python kb_triage.py inventory  book.pdf
  python kb_triage.py profile    book.pdf --out profile.json
  python kb_triage.py outline    book.pdf
  python kb_triage.py fontcensus book.pdf --out pairs.json
  python kb_triage.py spans      book.pdf 458 --grep rgh
  python kb_triage.py ocrcheck   book.pdf 13 68 458 [--lang eng]
  python kb_triage.py repair     book.pdf 458 --grep rgh [--fontmap fm.json]
  python kb_triage.py scan       book.pdf --lang vie --first 1 --last 60 --out scan.jsonl [--max-seconds 250]
"""
import argparse
import collections
import json
import os
import re
import subprocess
import tempfile

import pymupdf

pymupdf.TOOLS.mupdf_display_errors(False)

# Font thân bài: chỉnh theo từng sách (xem `fontcensus`: font nhiều ký tự nhất thường là font thân).
# Mọi font KHÔNG khớp regex này được coi là font ký hiệu/ứng viên lỗi ánh xạ.
BODY_FONTS = (r"(NewBaskerville|Rotis|Kievit|MinionPro|UniversLT|GillSans|TimesLT|"
              r"Helvetica|Times|Arial|Calibri|Cambria|Garamond|Palatino|VNI|VnTime|\.Vn)")
# Font chữ Việt mã cũ (VNI-*, VnTime*, .Vn*): là font thân bài nhưng text layer sai mã, cần giải mã (kb_vnmath.py)
LEGACY_VN = re.compile(r"^(VNI|VnTime|\.Vn)")
CAPTION = re.compile(r"^(Figure|Active Figure|Hình)\s+\d+[.\-]\d+", re.M)

# Chỉ các ô đã XÁC NHẬN bằng ngữ cảnh vật lý ở trang 458. Ô khác: KHÔNG đoán.
DEFAULT_FONTMAP = {
    "WWDOC01": {"5": "=", "3": "\\times ", "2": "-", "r": "\\rho "},
    "WWDOC03": {"<": "\\approx "},
}


def strip_subset(name):
    return re.sub(r"^[A-Z]{6}\+", "", name)


ROLE = None  # None = phân loại theo tên font; dict = phân loại theo tỷ trọng ký tự (xem ensure_roles)


def is_body(name):
    f = strip_subset(name)
    if ROLE is not None and f in ROLE:
        return ROLE[f]
    return re.match(r"^" + BODY_FONTS, f) is not None


def ensure_roles(doc):
    """Danh sách tên font chỉ là heuristic: tài liệu đổi tên font (CIDFont+F1...) hoặc dùng font lạ (SegoeUI) sẽ làm
    mọi trang thành 'toán'. Nếu font khớp tên chỉ chiếm < 80% ký tự, chuyển sang quy tắc tỷ trọng:
    font nào chiếm >= 1% ký tự là font thân bài, phần đuôi còn lại là ứng viên font ký hiệu."""
    global ROLE
    cnt = collections.Counter()
    for p in doc:
        for sps in spans_of(p):
            for sp in sps:
                cnt[strip_subset(sp["font"])] += len(sp["text"])
    tot = sum(cnt.values()) or 1
    name_share = sum(n for f, n in cnt.items() if re.match(r"^" + BODY_FONTS, f)) / tot
    if name_share >= 0.8:
        ROLE = None
        return "name", name_share
    ROLE = {f: (n / tot >= 0.01) for f, n in cnt.items()}
    return "share", name_share


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True).stdout


def spans_of(page):
    d = page.get_text("dict", flags=pymupdf.TEXTFLAGS_TEXT)
    for b in d["blocks"]:
        for line in b.get("lines", []):
            yield line["spans"]


# ---------------------------------------------------------------- inventory
def cmd_inventory(a):
    for c in (["pdfinfo", a.pdf], ["pdffonts", a.pdf], ["pdfdetach", "-list", a.pdf]):
        out = run(c).splitlines()
        print("$", " ".join(c))
        print("\n".join(out[:25]))
        if len(out) > 25:
            print(f"... (+{len(out) - 25} dòng)")
        print()
    n = max(0, len(run(["pdfimages", "-list", a.pdf]).splitlines()) - 2)
    print(f"pdfimages -list: {n} dòng. CHƯA lọc mảnh nhỏ: đừng tin con số này, xem `profile`.")


# ------------------------------------------------------------------ profile
def classify(r):
    if r["chars"] < 50 and r["big"] == 0 and r["draw"] < 20:
        return "BLANK"
    if r["chars"] < 50 and r["big"] > 0:
        return "IMAGE_ONLY"
    cls = []
    if r["sym"] >= 20:
        cls.append("MATH")
    if r["caps"] or r["big"] or r["draw"] > 50:
        cls.append("FIGURE")
    if r.get("legacy", 0) >= 5:
        cls.insert(0, "LEGACY_VN")  # text layer dùng mã Việt cũ: phải giải mã trước khi dùng
    return "+".join(cls) or "TEXT"


def cmd_profile(a):
    doc = pymupdf.open(a.pdf)
    mode, ns = ensure_roles(doc)
    print(f"phân loại font theo: {mode} (font khớp danh sách tên chiếm {ns:.0%} ký tự)")
    rows = []
    for i, p in enumerate(doc):
        chars = sym = legacy = 0
        for sps in spans_of(p):
            for sp in sps:
                n = len(sp["text"])
                chars += n
                if not is_body(sp["font"]):
                    sym += n
                elif LEGACY_VN.match(strip_subset(sp["font"])):
                    legacy += n
        imgs = p.get_image_info()
        big = sum(1 for im in imgs if im["width"] >= 100 and im["height"] >= 100)
        r = dict(page=i + 1, chars=chars, sym=sym, legacy=legacy, imgs=len(imgs), big=big,
                 tiny=len(imgs) - big, draw=len(p.get_drawings()),
                 caps=len(CAPTION.findall(p.get_text("text"))))
        r["class"] = classify(r)
        rows.append(r)
    json.dump(rows, open(a.out, "w"))
    cnt = collections.Counter(r["class"] for r in rows)
    print(f"{len(rows)} trang. Phân loại:")
    for k, v in cnt.most_common():
        print(f"  {k:14s} {v:5d}  ({100 * v / len(rows):.0f}%)")
    print("trang có chữ Việt mã cũ (VNI/TCVN3):", sum(r["legacy"] >= 5 for r in rows),
          "| ký tự:", sum(r["legacy"] for r in rows))
    print("ảnh tổng:", sum(r["imgs"] for r in rows),
          "| ảnh thật (>=100px):", sum(r["big"] for r in rows),
          "| mảnh nhỏ:", sum(r["tiny"] for r in rows))
    print("trang nhiều mảnh nhỏ nhất:",
          [(r["page"], r["tiny"]) for r in sorted(rows, key=lambda r: -r["tiny"])[:5]])
    print("trang nhiều lệnh vẽ nhất:",
          [(r["page"], r["draw"]) for r in sorted(rows, key=lambda r: -r["draw"])[:5]])
    print("->", a.out)


# ------------------------------------------------------------------ outline
def cmd_outline(a):
    toc = pymupdf.open(a.pdf).get_toc()
    print("số mục outline:", len(toc))
    if not toc:
        print("KHÔNG có outline: dùng heuristic cỡ chữ/regex heading + 1 request xác nhận.")
        return
    print("phân bố theo cấp:", dict(collections.Counter(e[0] for e in toc)))
    for lvl, title, page in toc[:15]:
        print(f"  {'  ' * (lvl - 1)}{title.strip()}  (tr.{page})")
    print("  ...")
    for lvl, title, page in toc[-3:]:
        print(f"  {'  ' * (lvl - 1)}{title.strip()}  (tr.{page})")


# --------------------------------------------------------------- fontcensus
def cmd_fontcensus(a):
    doc = pymupdf.open(a.pdf)
    mode, ns = ensure_roles(doc)
    print(f"phân loại font theo: {mode} (font khớp danh sách tên chiếm {ns:.0%} ký tự)")
    pairs = collections.Counter()
    fonts = collections.Counter()
    body_total = 0
    pages_with = collections.defaultdict(set)
    for i, p in enumerate(doc):
        for sps in spans_of(p):
            for sp in sps:
                if is_body(sp["font"]):
                    body_total += len(sp["text"])
                    continue
                fn = strip_subset(sp["font"])
                fonts[fn] += len(sp["text"])
                pages_with[fn].add(i + 1)
                for ch in sp["text"]:
                    if ch.strip():
                        pairs[(fn, ch)] += 1
    total = sum(pairs.values())
    print(f"ký tự font thân: {body_total} | ký tự font ký hiệu: {total} | số font ký hiệu: {len(fonts)}")
    for fn, n in fonts.most_common(10):
        print(f"  {fn:28s} ký tự={n:7d} trang={len(pages_with[fn])}")
    cum = k = 0
    for _, n in pairs.most_common():
        cum += n
        k += 1
        if cum >= 0.99 * total:
            break
    print(f"cặp (font,ký tự) khác nhau: {len(pairs)} | cần {k} cặp để phủ 99% ký tự ký hiệu")
    json.dump([[f, c, n] for (f, c), n in pairs.most_common()], open(a.out, "w"), ensure_ascii=False)
    print("->", a.out, "(dùng để lập bảng mẫu glyph cho hiệu chỉnh)")


# -------------------------------------------------------------------- spans
def cmd_spans(a):
    p = pymupdf.open(a.pdf)[a.page - 1]
    for sps in spans_of(p):
        raw = "".join(sp["text"] for sp in sps)
        if a.grep in raw:
            print("LINE:", repr(raw))
            for sp in sps:
                print("   font=%-26s size=%.1f y=%.1f text=%r"
                      % (strip_subset(sp["font"]), sp["size"], sp["origin"][1], sp["text"]))


# ----------------------------------------------------------------- ocrcheck
def _words(t):
    return re.findall(r"[A-Za-z]{4,}", t.lower())


def _nums(t):
    return re.findall(r"\d+(?:\.\d+)?", t)


def cmd_ocrcheck(a):
    doc = pymupdf.open(a.pdf)
    with tempfile.TemporaryDirectory() as tmp:
        for pn in a.pages:
            p = doc[pn - 1]
            png = os.path.join(tmp, f"p{pn}.png")
            p.get_pixmap(dpi=200).save(png)
            r = subprocess.run(["tesseract", png, "-", "--psm", "3", "-l", a.lang], capture_output=True, text=True)
            if r.returncode != 0 or not r.stdout.strip():
                raise SystemExit(f"tesseract không trả về văn bản (lang={a.lang}): {r.stderr.strip()[:200]}\n"
                                 "Kiểm tra `tesseract --list-langs` và biến TESSDATA_PREFIX.")
            ocr = r.stdout
            ext = p.get_text("text")
            ow, ew = set(_words(ocr)), set(_words(ext))
            co, ce = collections.Counter(_nums(ocr)), collections.Counter(_nums(ext))
            wa = len(ow & ew) / max(1, len(ew))
            na = sum((co & ce).values()) / max(1, sum(ce.values()))
            flag = "FLAGGED" if (na < 0.90 or wa < 0.97) else "ok"
            print(f"trang {pn}: khớp từ={wa:.1%} khớp số={na:.1%} [{flag}] "
                  f"số chỉ có ở text layer={sorted(set(ce) - set(co))[:6]} "
                  f"chỉ có ở OCR={sorted(set(co) - set(ce))[:6]}")


# ------------------------------------------------------------------- repair
def level(size, y, base_size, base_y):
    if size < 0.8 * base_size:
        dy = y - base_y  # origin y nhỏ hơn = cao hơn
        if dy < -0.20 * base_size:
            return "sup"
        if dy > 0.15 * base_size:
            return "sub"
    return "base"


def map_char(font, ch, fm):
    f = strip_subset(font)
    m = fm.get(f, {}).get(ch)
    if m:
        return m
    if not is_body(font) and ch.strip():
        return f"⟦{f}:{ch}⟧"  # không đoán: đánh dấu để hiệu chỉnh/duyệt
    return ch


def line_tex(spans, fm):
    sizes = collections.Counter()
    for sp in spans:
        sizes[round(sp["size"], 1)] += len(sp["text"])
    base_size = sizes.most_common(1)[0][0]
    base_y = next(sp["origin"][1] for sp in spans if abs(sp["size"] - base_size) < 0.3)
    out, prev = [], "base"
    for sp in spans:
        lv = level(sp["size"], sp["origin"][1], base_size, base_y)
        if lv != prev:
            if prev != "base":
                out.append("}")
            if lv == "sup":
                out.append("^{")
            if lv == "sub":
                out.append("_{")
            prev = lv
        out.append("".join(map_char(sp["font"], c, fm) for c in sp["text"]))
    if prev != "base":
        out.append("}")
    return "".join(out)


def cmd_repair(a):
    fm = json.load(open(a.fontmap)) if a.fontmap else DEFAULT_FONTMAP
    p = pymupdf.open(a.pdf)[a.page - 1]
    for sps in spans_of(p):
        raw = "".join(sp["text"] for sp in sps)
        if a.grep in raw and any(not is_body(sp["font"]) for sp in sps):
            print("RAW :", raw.strip())
            print("FIX :", line_tex(sps, fm).strip())
            print()


# --------------------------------------------------------------------- scan (OCR cục bộ, chạy tiếp được)
def classify_ocr(words, conf, syl):
    if words < 5:
        return "BLANK_OR_COVER"
    if conf >= 80 and (syl or 0) >= 0.85:
        return "PRINTED"
    if conf >= 65:
        return "PRINTED_LOW"
    return "HANDWRITTEN_OR_HARD"


def cmd_scan(a):
    """OCR từng trang (ảnh nhúng, hoặc render 110 dpi nếu trang không có ảnh) bằng tesseract + độ tin cậy,
    ghi từng dòng JSON để dừng/chạy lại không mất việc. Cần `vie.traineddata` cho tiếng Việt (tesseract --list-langs)."""
    import csv, io, statistics, tempfile, time
    from PIL import Image
    try:
        from kb_vnmath import syl_ratio
    except Exception:
        syl_ratio = lambda t: None
    doc = pymupdf.open(a.pdf)
    done = set()
    if os.path.exists(a.out):
        done = {json.loads(l)["page"] for l in open(a.out, encoding="utf-8")}
    last = min(a.last or len(doc), len(doc))
    t0, n_new = time.time(), 0
    with open(a.out, "a", encoding="utf-8") as f:
        for pn in range(a.first, last + 1):
            if pn in done:
                continue
            if time.time() - t0 > a.max_seconds:
                print(f"dừng ở trang {pn} do hết --max-seconds; chạy lại cùng lệnh để tiếp tục")
                break
            p = doc[pn - 1]
            imgs = p.get_images(full=True)
            if imgs:
                im = Image.open(io.BytesIO(doc.extract_image(imgs[0][0])["image"])).convert("RGB")
            else:
                pix = p.get_pixmap(dpi=110)
                im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            with tempfile.TemporaryDirectory() as tmp:
                png = os.path.join(tmp, "p.png")
                im.save(png)
                r = subprocess.run(["tesseract", png, os.path.join(tmp, "o"), "-l", a.lang, "--psm", "6",
                                    "-c", "tessedit_create_tsv=1"], capture_output=True, text=True)
                if r.returncode != 0 or not os.path.exists(os.path.join(tmp, "o.tsv")):
                    raise SystemExit(f"tesseract lỗi ở trang {pn} (lang={a.lang}): {r.stderr.strip()[:200]}\n"
                                     "Kiểm tra `tesseract --list-langs` và biến TESSDATA_PREFIX. Trang này CHƯA được ghi.")
                ws = []
                try:
                    for r in csv.DictReader(open(os.path.join(tmp, "o.tsv"), encoding="utf-8"),
                                            delimiter="\t", quoting=csv.QUOTE_NONE):
                        if r.get("text", "").strip() and float(r["conf"]) >= 0:
                            ws.append((r["text"], float(r["conf"])))
                except OSError:
                    pass
            confs = [c for _, c in ws]
            txt = " ".join(w for w, _ in ws)
            conf = round(statistics.mean(confs), 1) if confs else 0.0
            sy = syl_ratio(txt)
            row = dict(page=pn, words=len(ws), conf=conf, syl=None if sy is None else round(sy, 3),
                       size=im.size, cls=classify_ocr(len(ws), conf, sy), text=txt[:120])
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
            n_new += 1
    rows = [json.loads(l) for l in open(a.out, encoding="utf-8")]
    cnt = collections.Counter(r["cls"] for r in rows)
    print(f"đã xử lý thêm {n_new} trang; tổng trong {a.out}: {len(rows)}/{len(doc)}; phân loại: {dict(cnt)}")


# --------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, fn, *args):
        sp = sub.add_parser(name)
        sp.add_argument("pdf")
        for arg, kw in args:
            sp.add_argument(arg, **kw)
        sp.set_defaults(fn=fn)

    add("inventory", cmd_inventory)
    add("profile", cmd_profile, ("--out", dict(default="profile.json")))
    add("outline", cmd_outline)
    add("fontcensus", cmd_fontcensus, ("--out", dict(default="pairs.json")))
    add("spans", cmd_spans, ("page", dict(type=int)), ("--grep", dict(default="")))
    add("ocrcheck", cmd_ocrcheck, ("pages", dict(type=int, nargs="+")), ("--lang", dict(default="eng")))
    add("repair", cmd_repair, ("page", dict(type=int)), ("--grep", dict(default="")),
        ("--fontmap", dict(default=None)))
    add("scan", cmd_scan, ("--lang", dict(default="vie")), ("--first", dict(type=int, default=1)),
        ("--last", dict(type=int, default=0)), ("--out", dict(default="scan.jsonl")),
        ("--max-seconds", dict(type=float, default=250)))
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
```

## Phụ lục G: `kb_vnmath.py` (mã Việt cũ, thứ tự ký tự, khoảng trắng và phân số theo hình học)

Đã chạy được trên các trang nêu ở mục 10 (loại B, C, D, E); xem mục 10.7 và 10.8 về những gì chưa làm.

```python
#!/usr/bin/env python3
"""kb_vnmath.py: giải mã chữ Việt mã cũ + dựng công thức từ hình học trang (PowerPoint/Word xuất PDF).

Thử trên: Bài_Tập_Cơ_Học_Chương_2.pdf (VNI + Symbol + MT Extra) và
          Bài_Giảng_Quang_Lượng_Tử.pdf (Unicode + SymbolMT + Wingdings + bảng TCVN3/VNI).
  python kb_vnmath.py decode book.pdf            # tỷ lệ âm tiết hợp lệ trước/sau giải mã, từng trang
  python kb_vnmath.py spaces book.pdf 10         # các dòng bị dính chữ và bản dựng lại khoảng trắng
  python kb_vnmath.py frac   book.pdf 1 2 3      # các hàng có phân số dựng thành LaTeX
  python kb_vnmath.py text   book.pdf 69         # văn bản thô đã giải mã của một trang
Cần: pymupdf.
"""
import collections
import re
import sys
import unicodedata

import pymupdf

pymupdf.TOOLS.mupdf_display_errors(False)
GAP_RATIO = 0.18  # khoảng cách giữa 2 ký tự > 0,18 x cỡ chữ thì chèn khoảng trắng (đo ở mục 10.2 của plan)


# ------------------------------------------------------------- VNI -> Unicode (bảng tất định)
def build_vni():
    t = {}
    T = ["ø", "ù", "û", "õ", "ï"]  # huyền, sắc, hỏi, ngã, nặng
    CIRC = ["à", "á", "å", "ã", "ä"]  # thanh đặt trên â/ê/ô: nền + ký tự này (không kèm ký tự dấu mũ)
    BREVE = ["è", "é", "ú", "ü", "ë"]  # thanh đặt trên ă

    def add(base, plain, accented, tones):
        t[base] = plain
        for tn, u in zip(tones, accented):
            t[base + tn] = u

    add("a", "a", "àáảãạ", T)
    t["aê"], t["aâ"] = "ă", "â"
    for tn, u in zip(BREVE, "ằắẳẵặ"): t["a" + tn] = u
    for tn, u in zip(CIRC, "ầấẩẫậ"): t["a" + tn] = u
    add("e", "e", "èéẻẽẹ", T)
    t["eâ"] = "ê"
    for tn, u in zip(CIRC, "ềếểễệ"): t["e" + tn] = u
    add("o", "o", "òóỏõọ", T)
    t["oâ"] = "ô"
    for tn, u in zip(CIRC, "ồốổỗộ"): t["o" + tn] = u
    add("ô", "ơ", "ờớởỡợ", T)
    add("u", "u", "ùúủũụ", T)
    add("ö", "ư", "ừứửữự", T)
    add("y", "y", "ỳýỷỹ" + "ỵ", T[:4] + ["î"])
    for k, v in zip("ìíæóò", "ìíỉĩị"): t[k] = v
    t["ñ"] = "đ"
    out = dict(t)
    for k, v in t.items():
        if k.upper() != k:
            out[k.upper()] = v.upper()
    return out


VNI = build_vni()
_MAXK = max(len(k) for k in VNI)


def vni_to_unicode(s):
    out, i = [], 0
    while i < len(s):
        for n in range(min(_MAXK, len(s) - i), 0, -1):
            if s[i:i + n] in VNI:
                out.append(VNI[s[i:i + n]]); i += n
                break
        else:
            out.append(s[i]); i += 1
    return unicodedata.normalize("NFC", "".join(out))


# TCVN3 (.VnTime...): CHỈ các ô đã xác nhận bằng từ nhìn thấy trong tài liệu (Chất, Bạc, Đồng, Kẽm, Nhôm).
# Ô khác để lộ ra thành ⟦tcvn3:X⟧ rồi hiệu chỉnh bằng `kb fontmap calibrate`; không đoán.
TCVN3_CONFIRMED = {"Ê": "ấ", "¹": "ạ", "å": "ồ", "Ï": "ẽ", "«": "ô"}


def tcvn3_to_unicode(s):
    return "".join(TCVN3_CONFIRMED.get(c, f"⟦tcvn3:{c}⟧" if ord(c) > 127 else c) for c in s)


# ------------------------------------------------------------- Symbol (Adobe Symbol, mã PUA = 0xF000 + mã gốc)
_GREEK_U = dict(zip("ABCDEFGHIKLMNOPQRSTUWXYZ", "ΑΒΧΔΕΦΓΗΙΚΛΜΝΟΠΘΡΣΤΥΩΞΨΖ"))
_GREEK_L = dict(zip("abcdefghiklmnopqrstuwxyz", "αβχδεφγηικλμνοπθρστυωξψζ"))
SYMBOL = {0x2B: "+", 0x2D: "−", 0x3D: "=", 0x28: "(", 0x29: ")", 0x2F: "/", 0x3C: "<", 0x3E: ">",
          0xB1: "±", 0xB4: "×", 0xB8: "÷", 0xA3: "≤", 0xB3: "≥", 0xB9: "≠", 0xBB: "≈", 0xB0: "°", 0xA5: "∞",
          0xAE: "→", 0xDE: "⇒", 0xDB: "⇔", 0xD6: "√", 0xB6: "∂", 0xD1: "∇", 0xE5: "∑", 0xF2: "∫"}
for ch, g in {**_GREEK_U, **_GREEK_L}.items():
    SYMBOL[ord(ch)] = g
WINGDINGS = {0xE0: "→", 0xA7: "▪"}  # mũi tên và gạch đầu dòng hay gặp trong slide


def map_pua(kind, ch):
    c = ord(ch)
    base = c - 0xF000 if 0xF020 <= c <= 0xF0FF else c
    tab = SYMBOL if kind == "symbol" else WINGDINGS
    return tab.get(base, f"⟦{kind}:{base:02X}⟧" if 0xF020 <= c <= 0xF0FF else ch)


def font_kind(name):
    f = name.split("+")[-1]
    if re.match(r"^VNI", f): return "vni"
    if re.match(r"^(VnTime|\.Vn)", f): return "tcvn3"
    if re.match(r"^Symbol", f): return "symbol"
    if re.match(r"^Wingdings", f): return "wingdings"
    if re.match(r"^MT Extra", f): return "mtextra"
    return "unicode"


# ------------------------------------------------------------- kiểm tra âm tiết tiếng Việt (bộ phát hiện, không phải trọng tài)
_V = "aăâeêioôơuưyàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ"
_ON = r"(?:ngh|ng|nh|ch|gh|gi|kh|ph|th|tr|qu|[bcdđghklmnpqrstvx])?"
_CO = r"(?:ch|ng|nh|[cmnpt])?"
SYL = re.compile(rf"^{_ON}[{_V}]+{_CO}$", re.I)


def syl_ratio(text):
    ws = re.findall(r"[^\W\d_]{2,}", text.lower())
    return None if not ws else sum(1 for w in ws if SYL.match(w)) / len(ws)


# ------------------------------------------------------------- chữ theo hình học: thứ tự + khoảng trắng
def chars_to_text(chars, size):
    xs = [c["origin"][0] for c in chars]
    if any(xs[i] > xs[i + 1] + 0.01 for i in range(len(xs) - 1)):  # thứ tự lưu != thứ tự hiển thị
        chars = sorted(chars, key=lambda c: c["origin"][0])
    out, prev = [], None
    for c in chars:
        if prev is not None and c["c"] != " " and prev["c"] != " " and c["bbox"][0] - prev["bbox"][2] > GAP_RATIO * size:
            out.append(" ")
        out.append(c["c"]); prev = c
    return "".join(out)


def fold_math_alnum(text):
    """Chữ/số 'toán in nghiêng' của Word (U+1D400-1D7FF, ví dụ 𝑞𝑒) -> chữ thường; KHÔNG dùng NFKC toàn chuỗi
    vì NFKC làm mất chỉ số trên/dưới Unicode (m² thành m2)."""
    return "".join(unicodedata.normalize("NFKC", c) if 0x1D400 <= ord(c) <= 0x1D7FF else c for c in text)


def decode_span(font, text):
    text = fold_math_alnum(text)
    k = font_kind(font)
    if k == "vni": return vni_to_unicode(text)
    if k == "tcvn3": return tcvn3_to_unicode(text)
    if k in ("symbol", "wingdings"): return "".join(map_pua(k, c) for c in text)
    return text


def atoms_of(page, geometry=True):
    d = page.get_text("rawdict", flags=pymupdf.TEXTFLAGS_TEXT)
    out = []
    for b in d["blocks"]:
        for l in b.get("lines", []):
            for sp in l["spans"]:
                f = sp["font"].split("+")[-1]
                k = font_kind(f)
                raw = chars_to_text(sp["chars"], sp["size"]) if geometry else "".join(c["c"] for c in sp["chars"])
                txt = "\x01ACC" if k == "mtextra" else decode_span(f, raw)
                if not txt.strip() and k != "mtextra":
                    continue
                x0, y0, x1, y1 = sp["bbox"]
                out.append(dict(x0=x0, y0=y0, x1=x1, y1=y1, size=sp["size"], oy=sp["origin"][1],
                                font=f, kind=k, text=txt))
    return out


# ------------------------------------------------------------- phân số từ thanh ngang
def hbars(page):
    return [(r.x0, r.x1, (r.y0 + r.y1) / 2) for r in (dr["rect"] for dr in page.get_drawings())
            if r.width >= 4 and r.height <= 1.6]


def frac_tokens(atoms, bars):
    toks, used = [], set()
    szs = [a["size"] for a in atoms if a["text"] != "\x01ACC"]
    modal = collections.Counter(round(z) for z in szs).most_common(1)[0][0] if szs else 16
    WIN = 2.5 * modal

    def pick(side, bx0, bx1, by):
        c = [i for i, a in enumerate(atoms) if i not in used and a["text"] != "\x01ACC"
             and bx0 - 3 <= (a["x0"] + a["x1"]) / 2 <= bx1 + 3]
        c = [i for i in c if (atoms[i]["y1"] <= by + 2 and atoms[i]["y0"] >= by - WIN)] if side == "num" else \
            [i for i in c if (atoms[i]["y0"] >= by - 2 and atoms[i]["y1"] <= by + WIN)]
        base = [i for i in c if atoms[i]["size"] >= 0.8 * modal]
        if not base: return []
        ref = max(atoms[i]["oy"] for i in base) if side == "num" else min(atoms[i]["oy"] for i in base)
        row = [i for i in base if abs(atoms[i]["oy"] - ref) <= 0.45 * modal]  # chỉ hàng gần thanh nhất
        small = [i for i in c if atoms[i]["size"] < 0.8 * modal and any(
            abs(atoms[i]["oy"] - atoms[j]["oy"]) <= 0.6 * modal
            and atoms[i]["x0"] - atoms[j]["x1"] <= 0.4 * modal and atoms[j]["x0"] - atoms[i]["x1"] <= 0.4 * modal
            for j in row)]  # chỉ số phải kề một chữ trong hàng đó
        return row + small

    for (bx0, bx1, by) in bars:
        top, bot = pick("num", bx0, bx1, by), pick("den", bx0, bx1, by)
        if top and bot:
            used.update(top); used.update(bot)
            toks.append(dict(x0=bx0, x1=bx1, y=by, num=top, den=bot))
    return toks, used


def render(idxs, atoms):
    seq = sorted(idxs, key=lambda i: atoms[i]["x0"])
    if not seq: return ""
    mx = max(atoms[i]["size"] for i in seq)
    base = collections.Counter(round(atoms[i]["size"]) for i in seq if atoms[i]["size"] >= 0.8 * mx).most_common(1)[0][0]
    ys = sorted(atoms[i]["oy"] for i in seq if abs(atoms[i]["size"] - base) < 1.5)
    base_y = ys[len(ys) // 2] if ys else atoms[seq[0]]["oy"]
    out, prev, last_x1 = [], "base", atoms[seq[0]]["x0"]
    for i in seq:
        a = atoms[i]
        lv = "base"
        if a["size"] < 0.8 * base:
            dy = a["oy"] - base_y
            lv = "sup" if dy < -0.2 * base else ("sub" if dy > 0.15 * base else "base")
        if lv != prev:
            if prev != "base": out.append("}")
            if lv == "sup": out.append("^{")
            if lv == "sub": out.append("_{")
            prev = lv
        elif out and lv == "base" and a["x0"] - last_x1 > 0.22 * base:
            out.append(" ")
        out.append(a["text"]); last_x1 = a["x1"]
    if prev != "base": out.append("}")
    return "".join(out).strip()


def equation_rows(page):
    atoms = atoms_of(page)
    fr, used = frac_tokens(atoms, hbars(page))
    acc = [i for i, a in enumerate(atoms) if a["text"] == "\x01ACC"]
    base_idx = [i for i in range(len(atoms)) if i not in used and i not in acc]
    for i in acc:  # mũi tên vectơ (MT Extra) nằm ngay trên chữ cái nó che
        a = atoms[i]
        c = [j for j in base_idx if 0 <= atoms[j]["y0"] - a["y0"] < 22
             and min(atoms[j]["x1"], a["x1"]) - max(atoms[j]["x0"], a["x0"]) > 0.3 * (a["x1"] - a["x0"])]
        if c:
            j = min(c, key=lambda j: atoms[j]["y0"] - a["y0"])
            atoms[j]["text"] = "\\vec{" + atoms[j]["text"].strip() + "}"
    szs = [a["size"] for a in atoms if a["text"] != "\x01ACC"]
    modal = collections.Counter(round(z) for z in szs).most_common(1)[0][0] if szs else 12
    rows, seen = [], set()
    for fi, f in enumerate(fr):
        sz = atoms[f["num"][0]]["size"]
        band = [j for j in base_idx if abs((atoms[j]["y0"] + atoms[j]["y1"]) / 2 - f["y"]) < 0.75 * sz and j not in used]
        toks = [("A", j, atoms[j]["x0"]) for j in band] + [("F", k, g["x0"]) for k, g in enumerate(fr)
                                                          if abs(g["y"] - f["y"]) < 0.75 * sz]
        toks.sort(key=lambda t: t[2])
        # Công thức là một dải liên tục theo x: tách ở khoảng trống lớn (rãnh giữa hai cột, số hiệu căn lề phải)
        groups, run_x1 = [[toks[0]]], (atoms[toks[0][1]]["x1"] if toks[0][0] == "A" else fr[toks[0][1]]["x1"])
        for t in toks[1:]:
            if t[2] - run_x1 > 1.3 * modal:
                groups.append([t]); run_x1 = 0
            groups[-1].append(t) if groups[-1] and groups[-1][-1] is not t else None
            run_x1 = max(run_x1, atoms[t[1]]["x1"] if t[0] == "A" else fr[t[1]]["x1"])
        grp = next((g for g in groups if ("F", fi) in [(x[0], x[1]) for x in g]), None)
        if not grp: continue
        key = tuple(sorted((t[0], t[1]) for t in grp))
        if key in seen: continue
        seen.add(key)
        label = ""
        gi = groups.index(grp)
        if gi + 1 < len(groups):
            nxt = "".join(atoms[t[1]]["text"] for t in groups[gi + 1] if t[0] == "A").strip()
            if re.fullmatch(r"\(\d+\)", nxt): label = "  " + nxt
        s_out, buf = "", []
        for kind, idx, _ in grp:
            if kind == "A":
                buf.append(idx)
            else:
                if buf: s_out += render(buf, atoms); buf = []
                g = fr[idx]
                s_out += "\\frac{" + render(g["num"], atoms) + "}{" + render(g["den"], atoms) + "}"
        if buf: s_out += render(buf, atoms)
        # cổng chất lượng: tử/mẫu có từ ≥ 4 chữ cái là văn xuôi bị gom nhầm; dấu gạch chéo Unicode (⁄) là phân số lồng trong số mũ.
        # Hai trường hợp này không dựng được bằng hình học: đẩy sang vision thay vì xuất LaTeX sai.
        bad = any(re.search(r"[^\W\d_]{4,}", render(g["num"], atoms) + render(g["den"], atoms))
                  for g in (fr[t[1]] for t in grp if t[0] == "F")) or "\u2044" in s_out
        rows.append(("⟦NEEDS_VISION⟧ " if bad else "") + s_out + label)
    return rows


# ------------------------------------------------------------- CLI
def page_text(page):
    return "\n".join(a["text"] for a in atoms_of(page) if not a["text"].startswith("\x01"))


def main():
    if len(sys.argv) < 3:
        print(__doc__); return
    cmd, pdf, rest = sys.argv[1], sys.argv[2], sys.argv[3:]
    doc = pymupdf.open(pdf)
    if cmd == "decode":
        for i, p in enumerate(doc):
            raw, dec = [], []
            for a in atoms_of(p, geometry=False):
                pass
            d = p.get_text("dict", flags=pymupdf.TEXTFLAGS_TEXT)
            for b in d["blocks"]:
                for l in b.get("lines", []):
                    for sp in l["spans"]:
                        if font_kind(sp["font"]) in ("vni", "tcvn3"):
                            raw.append(sp["text"]); dec.append(decode_span(sp["font"], sp["text"]))
            if raw:
                r, s = syl_ratio(" ".join(raw)), syl_ratio(" ".join(dec))
                print(f"trang {i + 1:2d}: âm tiết hợp lệ trước={None if r is None else round(r, 3)} sau={None if s is None else round(s, 3)}")
    elif cmd == "spaces":
        p = doc[int(rest[0]) - 1]
        d = p.get_text("rawdict", flags=pymupdf.TEXTFLAGS_TEXT)
        n = 0
        for b in d["blocks"]:
            for l in b.get("lines", []):
                chars = [c for sp in l["spans"] for c in sp["chars"]]
                if not chars: continue
                size = l["spans"][0]["size"]
                old, new = "".join(c["c"] for c in chars), chars_to_text(chars, size)
                if old != new and n < 8:
                    print("LƯU :", old); print("DỰNG:", new); n += 1
    elif cmd == "frac":
        for pn in map(int, rest):
            print(f"=== trang {pn} ===")
            for s in equation_rows(doc[pn - 1]): print("  ", s)
    elif cmd == "text":
        print(page_text(doc[int(rest[0]) - 1]))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
```
