# Ngưỡng V3 theo lớp (đo local, 0 request)

Sinh lúc: 2026-12-19T02:17:28.615298+00:00 · phương pháp: threshold = floor(min_observed * 0.98, 2 decimals); digit 0 if any observed 0; 0 request (tesseract local)

| Lớp | n trang | word min (đo) | digit min (đo) | ngưỡng word | ngưỡng digit | phương pháp | ghi chú |
|---|---:|---:|---:|---:|---:|---|---|
| textbook_en | 10 | 0.9286 | 0.5192 | 0.91 | 0.5 | text_layer_vs_ocr200 | Serway 10 trang golden (text layer vs tesseract 200dpi) |
| exercise_vn | 14 | 0.0889 | 0.4762 | 0.08 | 0.46 | text_layer_vs_ocr200 | B 14/14 trang (LEGACY_VN: text layer mã hóa cũ, OCR đọc tiếng Việt → khớp từ thấp; ngưỡng sàn) |
| slide | 7 | 0.4615 | 0.0 | 0.45 | 0.0 | text_layer_vs_ocr200 | C 7 trang text/math (trang slide thưa chữ/số; ngưỡng số = 0 vì có trang OCR không ra số) |
| article | 15 | 0.9118 | 0.7571 | 0.89 | 0.74 | text_layer_vs_ocr200 | D1 7/7 + D2 8/8 trang |
| textbook_vi | 16 | 0.75 | 0.3333 | 0.73 | 0.32 | text_layer_vs_ocr200 | Hóa + KTCT + Động học (text layer vs tesseract 200dpi) |
| scan_book | 7 | 0.9685 | 0.8333 | 0.94 | 0.81 | stability_200_300dpi | F 7 trang scan in (ổn định OCR 200dpi vs 300dpi) |
| handwritten_note | 4 | 0.0 | 0.5556 | 0.0 | 0.54 | stability_200_300dpi | F 4 trang viết tay (ổn định OCR 200dpi vs 300dpi; chữ viết tay OCR không đáng tin → luôn cần duyệt) |

## Theo sách

| Nhóm | n | word min/med/max | digit min/med/max |
|---|---:|---|---|
| textbook_en/serway-9 | 10 | 0.9286/0.971/0.9804 | 0.5192/0.8091/1.0 |
| exercise_vn/co-hoc-bai-tap-ch2 | 14 | 0.0889/0.14/0.225 | 0.4762/0.5987/0.8 |
| slide/quang-luong-tu | 7 | 0.4615/0.8947/1.0 | 0.0/0.8/1.0 |
| article/jca-bai-bao | 7 | 0.9343/0.9943/1.0 | 0.7571/0.9722/0.9787 |
| article/ctu-bai-bao | 8 | 0.9118/0.9583/0.9825 | 0.7692/0.8655/0.9825 |
| textbook_vi/hoa-dai-cuong-1 | 6 | 0.9375/0.9846/1.0 | 0.4545/0.6854/0.875 |
| textbook_vi/ktct-mac-lenin | 5 | 0.916/0.9362/0.9689 | 1.0/1.0/1.0 |
| textbook_vi/dong-hoc-chat-diem | 5 | 0.75/0.8235/0.9143 | 0.3333/0.4/0.5763 |
| scan_book/cnxhkh | 7 | 0.9685/0.9817/1.0 | 0.8333/1.0/1.0 |
| handwritten_note/cnxhkh | 4 | 0.0/0.0/0.0 | 0.5556/0.7104/1.0 |

## Giới hạn trung thực

- `exercise_vn` (B) dùng font LEGACY_VN: text layer là mã hóa cũ nên khớp từ với OCR thấp (~0.09–0.23); ngưỡng chỉ là sàn phát hiện hỏng nặng, không phải chứng nhận chất lượng.
- `slide` (C) có trang thưa chữ, OCR không đọc được số → ngưỡng số 0; chất lượng dựa vào V7/duyệt ảnh.
- `handwritten_note` (F) OCR không đọc đáng tin (word ổn định 0.0); không bao giờ auto-verify chỉ bằng V3.
- `scan_book` và `handwritten_note` đo bằng độ ổn định OCR giữa 200dpi và 300dpi (không có text layer).
