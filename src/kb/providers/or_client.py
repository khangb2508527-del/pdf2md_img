"""OpenRouter free-only client: key, pacing, retry, fallback, cache, ledger, JSON."""
from __future__ import annotations

import base64
import json
import os
import re
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import httpx

from ..core.cache import Cache, cache_key
from ..core.errors import (
    ConfigError,
    FatalProviderError,
    ModelRejected,
    ProviderError,
    QuotaExhausted,
    RateLimited,
)
from ..core.ledger import Ledger
from ..core.logging import log_event
from ..core.paths import ROOT
from .catalog import ModelCatalog, ModelInfo
from .free_gate import FreeModelGate

_KEY_RE = re.compile(r"(sk-[A-Za-z0-9_\-]{12,})")
DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"


def parse_key_file(text: str) -> str | None:
    """Tìm key trong file kiểu API.txt (dòng URL + dòng key) hoặc .env."""
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.upper().startswith("OPENROUTER_API_KEY="):
            line = line.split("=", 1)[1].strip().strip('"').strip("'")
        match = _KEY_RE.search(line)
        if match:
            return match.group(1)
    return None


def load_api_key(cfg: dict[str, Any], root: str | Path | None = None) -> tuple[str, str]:
    """Trả (key, nguồn). Không bao giờ ghi key ra log/exception."""
    root_p = Path(root) if root else ROOT
    env_name = str(cfg.get("api_key_env") or "OPENROUTER_API_KEY")
    env_value = os.environ.get(env_name)
    if env_value:
        return env_value.strip(), "env"

    # Chỉ env hoặc file key cấu hình; KHÔNG đọc API.txt legacy.
    value = cfg.get("api_key_file")
    if value:
        path = Path(value)
        if not path.is_absolute():
            path = root_p / path
        if path.exists():
            key = parse_key_file(path.read_text(encoding="utf-8", errors="replace"))
            if key:
                return key, "file"
    raise ConfigError(
        f"Không tìm thấy API key. Đặt biến môi trường {env_name} "
        "(hoặc file data/.openrouter_key nếu được cấu hình)."
    )


@dataclass
class ChatResult:
    text: str
    model: str
    usage: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    def to_dict(self) -> dict[str, Any]:
        return {"text": self.text, "model": self.model, "usage": self.usage}

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "ChatResult":
        return cls(text=str(value.get("text", "")), model=str(value.get("model", "")), usage=value.get("usage") or {})


def extract_json(text: str) -> Any:
    """Lấy JSON từ output model: bỏ fence, thử raw_decode từng vị trí."""
    if text is None:
        raise ValueError("Output rỗng")
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    decoder = json.JSONDecoder()
    first = True
    for idx, ch in enumerate(cleaned):
        if ch not in "{[":
            continue
        try:
            value, _ = decoder.raw_decode(cleaned[idx:])
            return value
        except json.JSONDecodeError as exc:
            # Opener đầu tiên hỏng ngay gần cuối chuỗi = output bị cắt cụt (hết max_tokens).
            # Cứu một object con ở giữa sẽ trả kết quả thiếu mà không báo lỗi.
            if first and (exc.msg.startswith("Unterminated") or exc.pos >= len(cleaned[idx:])):
                raise ValueError("JSON bị cắt cụt (output chưa đầy đủ)") from exc
            first = False
            continue
    raise ValueError("Không tìm thấy JSON hợp lệ trong output")


def _daily_quota_body(text: str) -> bool:
    lowered = (text or "").lower()
    return "free-models-per-day" in lowered or "per-day" in lowered


def image_mime(data: bytes) -> str:
    """MIME từ magic bytes, không tin đuôi file."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"GIF8"):
        return "image/gif"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"BM"):
        return "image/bmp"
    return "application/octet-stream"


def prepare_image(
    path: str | Path, *, max_side: int = 1536, quality: int = 82
) -> tuple[str, str, str]:
    """Chuẩn bị data URL: đúng MIME, hạ cạnh dài, JPEG nếu ảnh lớn.

    Trả ``(data_url, mime, sha256)`` với sha256 của **nội dung ảnh đã gửi**.
    """
    import hashlib
    import io

    from PIL import Image

    raw = Path(path).read_bytes()
    mime = image_mime(raw)
    data = raw
    try:
        with Image.open(io.BytesIO(raw)) as im:
            im.load()
            needs_shrink = max(im.size) > max_side
            needs_jpeg = mime not in ("image/jpeg", "image/png") or im.mode not in ("RGB", "L")
            if needs_shrink or needs_jpeg:
                im.thumbnail((max_side, max_side), Image.LANCZOS)
                if im.mode in ("RGBA", "LA", "P"):
                    background = Image.new("RGB", im.size, (255, 255, 255))
                    rgba = im.convert("RGBA")
                    background.paste(rgba, mask=rgba.split()[-1])
                    converted = background
                else:
                    converted = im.convert("RGB")
                out = io.BytesIO()
                converted.save(out, format="JPEG", quality=quality, optimize=True)
                data = out.getvalue()
                mime = "image/jpeg"
    except Exception:  # noqa: BLE001 - ảnh lạ: gửi nguyên bytes với MIME magic
        pass
    digest = hashlib.sha256(data).hexdigest()
    url = f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"
    return url, mime, digest


def image_data_url(path: str | Path, mime: str | None = None) -> str:
    """Giữ API cũ; MIME luôn lấy từ magic bytes (tham số ``mime`` bị bỏ qua)."""
    url, _mime, _digest = prepare_image(path)
    return url


def _cache_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Bản sao messages thay base64 ảnh bằng sha256 nội dung cho khóa cache."""
    import hashlib

    out: list[dict[str, Any]] = []
    for message in messages:
        content = message.get("content")
        if not isinstance(content, list):
            out.append(message)
            continue
        parts = []
        for part in content:
            if part.get("type") == "image_url":
                url = str((part.get("image_url") or {}).get("url") or "")
                marker = url
                if url.startswith("data:") and ";base64," in url:
                    payload = url.split(";base64,", 1)[1]
                    try:
                        digest = hashlib.sha256(base64.b64decode(payload)).hexdigest()
                    except Exception:  # noqa: BLE001
                        digest = hashlib.sha256(payload.encode("ascii", "ignore")).hexdigest()
                    marker = f"sha256:{digest}"
                parts.append({**part, "image_url": {"url": marker}})
            else:
                parts.append(part)
        out.append({**message, "content": parts})
    return out


def json_validator(schema: dict[str, Any] | None = None) -> Callable[[str], Any]:
    """Validator cho ``chat(accept=...)``: output phải parse được JSON (và khớp schema)."""

    def _validate(text: str) -> Any:
        value = extract_json(text)
        if schema is not None:
            import jsonschema

            jsonschema.validate(instance=value, schema=schema)
        return value

    return _validate


def _is_valid(validator: Callable[[str], Any], text: str) -> bool:
    try:
        validator(text)
        return True
    except Exception:  # noqa: BLE001 - mọi lỗi parse/schema đều là output hỏng
        return False


class ORFreeClient:
    def __init__(
        self,
        cfg: dict[str, Any],
        gate: FreeModelGate,
        ledger: Ledger,
        cache: Cache | None = None,
        *,
        catalog: ModelCatalog | None = None,
        root: str | Path | None = None,
        http_client: Any | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.cfg = cfg or {}
        self.gate = gate
        self.ledger = ledger
        self.cache = cache
        self.catalog = catalog or gate.catalog
        self.root = Path(root) if root else ROOT
        self.base_url = str(self.cfg.get("base_url") or DEFAULT_BASE_URL).rstrip("/")
        self.timeout = float(self.cfg.get("timeout_sec", 240))
        self.rpm = float(self.cfg.get("requests_per_minute", 10) or 10)
        self.retry_transport = max(1, int(self.cfg.get("max_attempts_per_model", self.cfg.get("retry_transport", 2))))
        # Tổng số lần thử trên MỌI model cho một lệnh gọi (429 theo phút).
        self.max_total_attempts = int(self.cfg.get("max_total_attempts", 6) or 6)
        self.trust_rate_headers = bool(self.cfg.get("trust_rate_headers", False))
        # Retry-After quá dài (vd. 3600 s) không được làm lệnh CLI ngủ hàng giờ.
        self.max_retry_after = float(self.cfg.get("max_retry_after_sec", 60) or 60)
        # Tuỳ chọn định tuyến OpenRouter, vd. {"data_collection": "deny"} để không gửi ảnh trang sách
        # tới nhà cung cấp lưu/huấn luyện trên prompt. Mặc định: không gửi (giữ hành vi cũ).
        prefs = self.cfg.get("provider_preferences")
        self.provider_preferences = dict(prefs) if isinstance(prefs, dict) and prefs else None
        self._rate_header_logged = 0
        # Một httpx.Client dùng lại cho mọi request: giữ kết nối TLS (keep-alive) thay vì
        # bắt tay lại ở mỗi lần gọi như httpx.post().
        self._own_http = http_client is None
        self.http_client = http_client if http_client is not None else httpx.Client(timeout=self.timeout)
        self.sleep_fn = sleep_fn
        self.clock = clock
        self._last: deque[float] = deque(maxlen=max(2, int(self.rpm)))
        self._lock = threading.Lock()
        self.api_key, self.key_source = load_api_key(self.cfg, self.root)

    # ---------------------------------------------------------------- models
    def models_for(self, task: str) -> list[ModelInfo]:
        items = self.gate.allowed(task)
        if not items:
            raise ModelRejected(f"Không có model free hợp lệ cho task={task}")
        return items[:5]

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "X-Title": "pdf2md-kb",
            "HTTP-Referer": "https://local.pdf2md",
        }

    def _pace(self) -> None:
        if self.rpm <= 0:
            return
        interval = 60.0 / self.rpm
        with self._lock:
            now = self.clock()
            if self._last:
                wait = interval - (now - self._last[-1])
                if wait > 0:
                    self.sleep_fn(wait)
                    now = self.clock()
            self._last.append(now)

    def _post(self, payload: dict[str, Any]) -> httpx.Response:
        self._pace()
        url = f"{self.base_url}/chat/completions"
        return self.http_client.post(url, headers=self._headers(), json=payload, timeout=self.timeout)

    # ------------------------------------------------------------------ call
    def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        task: str = "text",
        model: str | None = None,
        json_mode: bool = False,
        temperature: float = 0.0,
        max_tokens: int | None = None,
        cache_extra: dict[str, Any] | None = None,
        stage: str | None = None,
        ttl: int | float | None = None,
        accept: Callable[[str], Any] | None = None,
    ) -> ChatResult:
        """``accept(text)`` kiểm tra output (ném lỗi nếu không hợp lệ). Output không đạt KHÔNG được
        ghi cache và chuyển sang model kế tiếp, tránh cache giữ mãi một phản hồi hỏng."""
        candidates = [model] if model else [m.id for m in self.models_for(task)]
        last_error: Exception | None = None
        skipped_for_budget = False
        total_attempts = 0

        for model_id in candidates:
            info = self.gate.validate(model_id, task)
            ck = cache_key(
                "chat",
                task,
                model_id,
                _cache_messages(messages),
                json_mode,
                temperature,
                max_tokens,
                cache_extra or {},
            )
            if self.cache is not None:
                hit = self.cache.get(ck)
                if hit is not None:
                    cached = ChatResult.from_dict(hit)
                    if accept is None or _is_valid(accept, cached.text):
                        self.ledger.record(model=model_id, role=task, cache_hit=True, stage=stage)
                        return cached
                    self.cache.delete(ck)  # entry hỏng từ lần trước: bỏ để gọi lại
            payload: dict[str, Any] = {
                "model": model_id,
                "messages": messages,
                "temperature": temperature,
            }
            if max_tokens is not None:
                payload["max_tokens"] = int(max_tokens)
            if self.provider_preferences:
                payload["provider"] = self.provider_preferences
            if json_mode and ("response_format" in info.supported_parameters or "structured_outputs" in info.supported_parameters):
                payload["response_format"] = {"type": "json_object"}

            for attempt in range(1, self.retry_transport + 1):
                if total_attempts >= self.max_total_attempts:
                    raise ProviderError(
                        f"Đã thử {total_attempts} lượt trên mọi model; dừng để tiết kiệm hạn mức"
                    ) from last_error
                slot = self.ledger.reserve_slot(model=model_id, role=task, stage=stage)
                if slot is None:
                    skipped_for_budget = True
                    break
                total_attempts += 1
                try:
                    try:
                        resp = self._post(payload)
                    except (httpx.TimeoutException, httpx.TransportError) as exc:
                        self.ledger.finish_slot(slot, ok=False, error_code=type(exc).__name__)
                        last_error = exc
                        if attempt < self.retry_transport:
                            self.sleep_fn(min(2 ** (attempt - 1), 10))
                            continue
                        break

                    status = int(resp.status_code)
                    self._apply_rate_headers(resp, task=task, model_id=model_id)
                    if status == 200:
                        try:
                            data = resp.json()
                        except Exception as exc:  # noqa: BLE001
                            self.ledger.finish_slot(slot, ok=False, http_status=status,
                                               error_code="bad_json_response")
                            last_error = exc
                            break
                        usage = data.get("usage") or {}
                        cost = usage.get("cost", data.get("cost", 0))
                        try:
                            self.gate.assert_zero_cost(cost, model_id)
                        except ModelRejected as exc:
                            self.ledger.finish_slot(slot, ok=False, http_status=status,
                                               cost=float(cost or 0), error_code="nonzero_cost")
                            raise FatalProviderError(str(exc)) from exc
                        choices = data.get("choices") or []
                        if not choices:
                            self.ledger.finish_slot(slot, ok=False, http_status=status,
                                               error_code="no_choices")
                            last_error = ProviderError("Response không có choices")
                            break
                        content = (choices[0].get("message") or {}).get("content") or ""
                        if isinstance(content, list):  # một số nhà cung cấp trả danh sách phần
                            content = "".join(str(p.get("text", "")) if isinstance(p, dict) else str(p) for p in content)
                        bad_reason = None
                        if choices[0].get("finish_reason") == "length":
                            bad_reason = "truncated"
                        elif accept is not None:
                            try:
                                accept(content)
                            except Exception as exc:  # noqa: BLE001 - output không đạt kiểm tra
                                bad_reason = f"invalid_output: {type(exc).__name__}"
                        if bad_reason:
                            self.ledger.finish_slot(slot, ok=False, http_status=status,
                                               error_code=bad_reason.split(":")[0])
                            last_error = ProviderError(f"Output {bad_reason} (model={model_id})")
                            break
                        result = ChatResult(
                            text=content,
                            model=str(data.get("model") or model_id),
                            usage=usage if isinstance(usage, dict) else {},
                            raw=data,
                        )
                        self.ledger.finish_slot(
                            slot, ok=True, http_status=status,
                            tokens_in=int(usage.get("prompt_tokens") or 0) if isinstance(usage, dict) else 0,
                            tokens_out=int(usage.get("completion_tokens") or 0) if isinstance(usage, dict) else 0,
                        )
                        if self.cache is not None:
                            self.cache.put(ck, result.to_dict(), ttl=ttl, stage=stage, model=model_id)
                        return result

                    # lỗi
                    if status in (401, 402, 403):
                        self.ledger.finish_slot(slot, ok=False, http_status=status,
                                           error_code=f"http_{status}")
                        raise FatalProviderError(f"HTTP {status}: key/quyền/credit (model={model_id})")
                    if status == 429:
                        body = str(getattr(resp, "text", "") or "")
                        if _daily_quota_body(body):
                            # Hết hạn mức NGÀY: dừng ngay, không thử lại, không đổi model.
                            # A daily-limit rejection is not an accepted request.
                            self.ledger.finish_slot(slot, sent=False)
                            used = self.ledger.used_today()
                            self.ledger.set_runtime_limit(used, source="http429.free-models-per-day")
                            raise QuotaExhausted(
                                f"Hết hạn mức free-models-per-day (model={model_id}); chạy lại ngày mai"
                            )
                        self.ledger.finish_slot(slot, ok=False, http_status=status,
                                           error_code="rate_limited")
                        last_error = RateLimited(f"429 model={model_id}")
                        retry_after = resp.headers.get("Retry-After")
                        wait = float(retry_after) if retry_after and retry_after.replace(".", "", 1).isdigit() else min(2 ** attempt, 30)
                        if wait > self.max_retry_after:
                            raise RateLimited(f"429: Retry-After {wait:.0f}s vượt trần {self.max_retry_after:.0f}s; chạy lại sau")
                        if total_attempts < self.max_total_attempts:
                            self.sleep_fn(wait)
                            continue
                        raise RateLimited(
                            f"429 theo phút; đã thử {total_attempts} lượt, chờ Retry-After rồi chạy lại"
                        )
                    if status >= 500:
                        self.ledger.finish_slot(slot, ok=False, http_status=status,
                                           error_code=f"http_{status}")
                        last_error = RateLimited(f"HTTP {status} model={model_id}")
                        if attempt < self.retry_transport:
                            self.sleep_fn(min(2 ** (attempt - 1), 10))
                            continue
                        break
                    # 400/404/422: model/context/schema -> fallback
                    self.ledger.finish_slot(slot, ok=False, http_status=status,
                                       error_code=f"http_{status}")
                    last_error = ProviderError(f"HTTP {status} model={model_id}")
                    break
                finally:
                    # Unexpected parsing or transport exceptions still consume a reserved attempt.
                    self.ledger.finish_slot(slot, ok=False, error_code="unexpected_error")
            if skipped_for_budget:
                break

        if skipped_for_budget:
            raise QuotaExhausted("Hết ngân sách ngày (ledger)")
        raise ProviderError(f"Tất cả model free lỗi: {last_error}")

    # --------------------------------------------------------------- vision
    def vision_json(
        self,
        images: list[str | Path],
        prompt: str,
        *,
        system: str | None = None,
        schema: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> Any:
        content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
        for image in images:
            content.append({"type": "image_url", "image_url": {"url": image_data_url(image)}})
        messages: list[dict[str, Any]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": content})
        def _accept(text: str) -> None:
            parsed = extract_json(text)
            if schema is not None:
                import jsonschema

                jsonschema.validate(instance=parsed, schema=schema)

        result = self.chat(messages, task="vision", json_mode=True, accept=_accept, **kwargs)
        return extract_json(result.text)

    # -------------------------------------------------------------- key info
    def _log_rate_headers(self, headers: dict[str, Any], *, task: str, model_id: str) -> None:
        """Ghi tối đa 20 bộ header đầu tiên (đã loại khóa) để người dùng kiểm tra."""
        if self._rate_header_logged >= 20:
            return
        try:
            safe = {
                str(k): str(v)
                for k, v in headers.items()
                if str(k).lower() not in ("authorization", "cookie", "x-api-key")
            }
            row = {"ts": self.clock(), "task": task, "model": model_id, "headers": safe}
            path = self.root / "data" / "logs" / "rate_headers.jsonl"
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            self._rate_header_logged += 1
        except Exception:  # noqa: BLE001 - log không được làm hỏng lệnh gọi
            return

    def _apply_rate_headers(self, resp: Any, *, task: str, model_id: str) -> None:
        """Chỉ hạ trần theo header khi được bật và cửa sổ là ngày (reset > 1 giờ)."""
        headers = getattr(resp, "headers", {}) or {}
        self._log_rate_headers(headers, task=task, model_id=model_id)
        if not self.trust_rate_headers:
            return
        try:
            limit = headers.get("X-RateLimit-Limit") or headers.get("x-ratelimit-limit")
            remaining = headers.get("X-RateLimit-Remaining") or headers.get("x-ratelimit-remaining")
            reset = headers.get("X-RateLimit-Reset") or headers.get("x-ratelimit-reset")
            if limit is None or remaining is None or reset is None:
                return
            reset_seconds = float(reset)
            if reset_seconds > 1e9:  # epoch -> khoảng còn lại
                reset_seconds -= self.clock()
            if reset_seconds <= 3600:
                return
            used = self.ledger.used_today()
            runtime = int(float(remaining)) + max(0, used - 1)
            configured = int(self.ledger.budget.get("daily_limit", 1000))
            if runtime < configured or self.ledger.runtime_limit is None:
                self.ledger.set_runtime_limit(runtime, source="header.X-RateLimit.day")
                if runtime < configured:
                    log_event(
                        "runtime_limit_lowered",
                        task=task,
                        model=model_id,
                        configured=configured,
                        runtime=runtime,
                    )
        except (TypeError, ValueError):
            return

    def key_info(self) -> dict[str, Any] | None:
        url = f"{self.base_url}/key"
        try:
            resp = self.http_client.get(url, headers=self._headers(), timeout=self.timeout)
            if resp.status_code != 200:
                return None
            data = resp.json()
            return data.get("data", data) if isinstance(data, dict) else None
        except Exception:
            return None

    def sync_runtime_limit(self) -> int | None:
        """Đọc hạn mức request/ngày thật từ /key; bỏ qua credit USD.

        OpenRouter trả ``free_model_daily_requests`` (dùng cho model free) và
        ``limit_remaining`` tính bằng USD. Chỉ số USD không phải hạn mức
        request: key free có thể có ``limit_remaining = 0`` trong khi vẫn còn
        đủ 1000 request/ngày. Vì vậy chỉ dùng khối request, không dùng credit.
        """
        info = self.key_info()
        if not info:
            return None
        daily = info.get("free_model_daily_requests")
        if isinstance(daily, dict):
            remaining = daily.get("remaining")
            if isinstance(remaining, (int, float)) and remaining >= 0:
                runtime = int(remaining) + self.ledger.used_today()
                self.ledger.set_runtime_limit(runtime, source="key.free_model_daily_requests")
                return runtime
        rate_limit = info.get("rate_limit")
        if isinstance(rate_limit, dict):
            requests = rate_limit.get("requests") or rate_limit.get("limit")
            if isinstance(requests, (int, float)) and requests > 0:
                self.ledger.set_runtime_limit(int(requests), source="key.rate_limit")
                return int(requests)
        return None

    def close(self) -> None:
        if self._own_http and hasattr(self.http_client, "close"):
            self.http_client.close()

    def __enter__(self) -> "ORFreeClient":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()
