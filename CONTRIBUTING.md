# Đóng góp

## Môi trường & kiểm thử

Repo Git có định dạng object SHA-256; dùng Git mới có hỗ trợ định dạng này. Python 3.10–3.12 nằm trong CI. Xem hướng dẫn Windows/Linux trong README.

1. Tạo môi trường ảo và chạy `python -m pip install -e . pytest`.
2. Chạy `python -m pytest` và `python -m kb check-golden` trên clone sạch.
3. Với lỗi pipeline, thêm test tái hiện hoặc PDF tổng hợp trước khi sửa; đừng commit PDF bản quyền, key, dữ liệu thư viện hoặc artifact cá nhân.
4. Không đánh dấu lỗi hoàn thành chỉ vì PR đã merge. Đối chiếu điều kiện của issue với test và code trên main.

## Phạm vi phát triển

Xem `docs/ROADMAP.md` và `docs/design/`. Tách thay đổi theo hạng mục, giữ hợp đồng dữ liệu và CLI tương thích. Golden bỏ qua PDF thật không có sẵn; kết quả đó không chứng minh độ chính xác trên tài liệu thật.
