"""B8: MIME theo magic bytes, hạ kích thước ảnh, cache theo nội dung."""
import base64
import io

from PIL import Image

from kb.providers.or_client import _cache_messages, image_data_url, prepare_image


def _decode(url: str) -> tuple[str, bytes]:
    header, payload = url.split(",", 1)
    mime = header.split(";")[0].split(":", 1)[1]
    return mime, base64.b64decode(payload)


def test_small_png_keeps_png_mime(tmp_path):
    path = tmp_path / "small.png"
    Image.new("RGB", (40, 30), (10, 20, 30)).save(path, "PNG")
    url, mime, digest = prepare_image(path)
    assert mime == "image/png"
    assert url.startswith("data:image/png;base64,")
    assert len(digest) == 64


def test_large_png_is_shrunk_and_sent_as_jpeg(tmp_path):
    path = tmp_path / "big.png"
    Image.new("RGB", (3000, 1200), (200, 100, 50)).save(path, "PNG")
    url, mime, _digest = prepare_image(path, max_side=1536)
    assert mime == "image/jpeg"
    sent_mime, data = _decode(url)
    assert sent_mime == "image/jpeg"
    with Image.open(io.BytesIO(data)) as im:
        assert max(im.size) <= 1536
        assert im.format == "JPEG"


def test_mime_from_magic_bytes_not_extension(tmp_path):
    path = tmp_path / "actually-jpeg.png"
    Image.new("RGB", (10, 10), (1, 2, 3)).save(path, "JPEG")
    url, mime, _digest = prepare_image(path)
    assert mime == "image/jpeg"
    assert url.startswith("data:image/jpeg;base64,")


def test_image_data_url_matches_prepare(tmp_path):
    path = tmp_path / "x.png"
    Image.new("RGB", (8, 8), (255, 0, 0)).save(path, "PNG")
    assert image_data_url(path) == prepare_image(path)[0]


def test_cache_key_uses_content_hash_not_base64(tmp_path):
    a = tmp_path / "a.png"
    b = tmp_path / "copy.png"
    c = tmp_path / "other.png"
    Image.new("RGB", (9, 9), (5, 5, 5)).save(a, "PNG")
    b.write_bytes(a.read_bytes())
    Image.new("RGB", (9, 9), (6, 6, 6)).save(c, "PNG")

    def message(path):
        return [
            {
                "role": "user",
                "content": [{"type": "image_url", "image_url": {"url": image_data_url(path)}}],
            }
        ]

    first = _cache_messages(message(a))
    second = _cache_messages(message(b))
    third = _cache_messages(message(c))
    marker = first[0]["content"][0]["image_url"]["url"]
    assert marker.startswith("sha256:")
    assert "base64" not in marker
    assert first == second
    assert first != third
