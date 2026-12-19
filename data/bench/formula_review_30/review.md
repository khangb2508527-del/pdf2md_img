# Duyệt 30 công thức (P1.4) — KHÔNG ĐẠT

- Seed: 20261218 · ngày: 2026-12-19T02:20:07+00:00
- Người duyệt: **agent-vision: deepseek-v4.1-flash-free (AI đọc ảnh crop, KHÔNG phải người duyệt)**
- Kết quả: **12/30 đúng = 40.0%** (yêu cầu ≥95%) → **FAIL**
- Theo sách: Serway 5/20, Hóa 7/10
- Ghi chú: reviewer là agent đọc ảnh crop, không phải người duyệt độc lập; cần người duyệt lại trước khi tuyên bố 100%.

## Kết luận & nguyên nhân gốc

1. **Serway S3/S4 làm vỡ công thức hiển thị**: nhiều block math bị tách thành nhiều đoạn `$$...$$` rời, mất phân số/căn/chỉ số dưới (ví dụ #2, #3, #4, #6, #8, #9, #13, #14, #16, #17, #18, #19, #20).
2. **Hóa**: công thức nhiều dòng bị cắt ở dấu `=`/phân số cuối (#22, #29) và ký tự PUA/hard_glyph (#30).
3. Đây là lỗi nội dung thật, không phải thiếu cờ; đã ghi vào biên bản. Cần sửa S3/S4 (ghép lại math block nhiều dòng, giữ phân số/căn) rồi lấy mẫu lại seed mới.

| # | Sách | Trang | Loại | Eq# | LaTeX hiện tại | Đúng? | Ghi chú |
|---:|---|---:|---|---|---|---|---|
| 1 | serway-9 | 103 | numbered_display | 3.15 | `$$R_{x} = A_{x} + B_{x}$$` | ✓ | Đúng R_x = A_x + B_x (crop có cả R_y). |
| 2 | serway-9 | 124 | stacked_scripts |  | `$$(1) y T = y_{i T} + 102t - 1^{1}$$` | ✗ | Sai: crop y_T = y_iT + (0)t − ½gt²; LaTeX 'y T = y_{i T} + 102t - 1^{1}' mất phân số/căn. |
| 3 | serway-9 | 296 | stacked_scripts |  | `$$2_{2}m 1v/22 2 + 1^{1}$$` | ✗ | Sai: crop v' = ½m(v/2)²...; LaTeX '2_{2}m 1v/22 2 + 1^{1}' vỡ. |
| 4 | serway-9 | 301 | stacked_scripts | 9.27 | `$$K_{i} = K_{f} \to 1^{1}$$` | ✗ | Thiếu: crop K_i = K_f → ½m₁v_f²...; LaTeX chỉ 'K_{i} = K_{f} \to 1^{1}'. |
| 5 | serway-9 | 332 | numbered_display | 2.13 | `$$v_{f} = v_{i} + at$$` | ✓ | Đúng v_f = v_i + at (crop động học). |
| 6 | serway-9 | 354 | stacked_scripts |  | `$2_{2}$$I_{CM}$$\omega ^{2}$ represents the rotational kinetic energy of the object about its` | ✗ | Sai: crop K = ½I_CM ω² + ½M v_CM²; LaTeX chỉ '2_{2}I_{CM} ω²' + chữ. |
| 7 | serway-9 | 377 | numbered_display | 11.13 | `$$\int \tau$$` | ✗ | Thiếu: crop Στ_ext = dL/dt; LaTeX chỉ '$$\int \tau$$'. |
| 8 | serway-9 | 432 | stacked_scripts | 13.9 | `$$2 0 r^{\to} \times v^{\to}dt 0 = ^{1}$$` | ✗ | Sai: crop dA/dt = ½\|r×v\| = L/2M; LaTeX '2 0 r^{\to} \times v^{\to}dt 0 = ^{1}'. |
| 9 | serway-9 | 532 | stacked_scripts | 16.20 | `$$E_{\lambda} = U_{\lambda} + K \lambda = 1^{1}$$` | ✗ | Thiếu/sai: crop E_A = U_A + K_A = ½kA²...; LaTeX 'E_{λ}=U_{λ}+K λ = 1^{1}'. |
| 10 | serway-9 | 651 | numbered_display | 20.4 | `$$Q = mc \Delta T$$` | ✓ | Đúng Q = mcΔT. |
| 11 | serway-9 | 812 | stacked_scripts |  | `$$cal value 3k_{e}d 2^{2} mg/14RL24 1^{/2}.$$` | ✗ | Sai: crop là đoạn văn + công thức [k_e d²mg/(4RL)]^{1/2}; LaTeX 'cal value 3k_{e}d 2^{2} mg/14RL24 1^{/2}.'. |
| 12 | serway-9 | 870 | numbered_display | 28.1 | `$$\Delta V = \epsilon - Ir$$` | ✓ | Đúng ΔV = ε − Ir (crop pin). |
| 13 | serway-9 | 1021 | numbered_display | 32.28 | `$$dt = -i^{2}R$$` | ✗ | Sai: crop L di/dt = −i²R; LaTeX 'dt = -i^{2}R' mất L di/. |
| 14 | serway-9 | 1023 | numbered_display | 32.2 | `$$L = N\Phi ^{B}$$` | ✗ | Sai chỉ số: crop L = NΦ_B/i; LaTeX 'L = N\Phi ^{B}' (mũ thay vì dưới). |
| 15 | serway-9 | 1295 | numbered_display | 40.11 | `$$K max = hf - \phi$$` | ✓ | Đúng K_max = hf − φ (LaTeX 'K max' thiếu _ nhưng ký hiệu/số đúng). |
| 16 | serway-9 | 1346 | stacked_scripts |  | `$$3 be^{-2r/a0}d = 0$$` | ✗ | Sai: crop ∂P_1s/∂r = 0 dẫn xuất (4r²/a₀³)e^{-2r/a₀}...; LaTeX '3 be^{-2r/a0}d = 0'. |
| 17 | serway-9 | 1431 | numbered_display | 44.11 | `88Ra $\to$ 222` | ✗ | Thiếu: crop ²³⁸₉₂U → ²³⁴₉₀Th + ⁴₂He; LaTeX chỉ '88Ra → 222'. |
| 18 | serway-9 | 1440 | numbered_display | 44.26 | `$$6_{6}C + \gamma$$` | ✗ | Thiếu/sai: crop phản ứng ¹²₆C* + e⁻ + ν̄ → ¹²₆C + γ; LaTeX '6_{6}C + \gamma'. |
| 19 | serway-9 | 1455 | stacked_scripts |  | `$$2kBT \approx 3$$` | ✗ | Sai: crop ε = 3/2 k_B T ≈ ⅔(1.3...); LaTeX '2kBT \approx 3'. |
| 20 | serway-9 | 1462 | numbered_display | 45.4 | `$$1_{1}H  ​  ​ Q = 4.03 MeV$$` | ✗ | Sai: crop bảng phản ứng D-D/D-T Q=4.03 MeV; LaTeX '1_{1}H   Q = 4.03 MeV' (mất ký hiệu phản ứng). |
| 21 | hoa-dai-cuong-1 | 21 | numbered_display | 2.1 | `$$M = x_{1} m_{1}+ x_{2} m_{2}+ x_{3} m_{3}+ ...$$` | ✓ | Đúng M = x₁m₁ + x₂m₂ + x₃m₃ + ... |
| 22 | hoa-dai-cuong-1 | 31 | numbered_display | 3.8 | `$$E = E_{đ} + E_{t} =$$` | ✗ | Thiếu: crop E = E_đ + E_t = mv²/2; LaTeX dừng ở '='. |
| 23 | hoa-dai-cuong-1 | 31 | numbered_display | 3.10 | `$$m = 9.109 x 10^{–31} kg$$` | ✓ | Đúng giá trị m = 9.109×10⁻³¹ kg (LaTeX ghi 'x' thay '×'; ký hiệu đạt). |
| 24 | hoa-dai-cuong-1 | 152 | numbered_display | 7.9 | `$$R = PV/nT$$` | ✓ | Đúng R = PV/nT. |
| 25 | hoa-dai-cuong-1 | 153 | numbered_display | 7.11 | `$$n_{tổng} = n_{1} + n_{2} + n_{3} + ...$$` | ✓ | Đúng n_tổng = n₁ + n₂ + n₃ + ... |
| 26 | hoa-dai-cuong-1 | 153 | numbered_display | 7.12 | `$$P_{tổng} = P_{1} + P_{2} + P_{3} + ...$$` | ✓ | Đúng P_tổng = P₁ + P₂ + P₃ + ... |
| 27 | hoa-dai-cuong-1 | 153 | numbered_display | 7.14 | `$$x_{i} = n_{i} / n_{tổng} = P_{i} / P_{tổng}$$` | ✓ | Đúng x_i = n_i/n_tổng = P_i/P_tổng. |
| 28 | hoa-dai-cuong-1 | 153 | numbered_display | 7.14 | `$$x_{1} + x_{2} + x_{3} + ... = 1$$` | ✓ | Đúng x₁ + x₂ + x₃ + ... = 1. |
| 29 | hoa-dai-cuong-1 | 154 | numbered_display | 7.16 | `$$F(u) = 4π ($$` | ✗ | Thiếu: crop F(u) = 4π(M/2πRT)^{3/2} u² e^{-...}; LaTeX dừng ở 'F(u) = 4π('. |
| 30 | hoa-dai-cuong-1 | 186 | hard_glyph |  | `$$n = 25 mL ethanol ×$$` | ✗ | Thiếu: crop n = 25 mL ethanol × 0,789 g/mL / 46,07 g/mol; LaTeX dừng ở '×' (hard_glyph). |
