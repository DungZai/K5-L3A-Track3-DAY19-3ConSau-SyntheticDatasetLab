# LAB 19 · Dataset tìm đường ngắn nhất trong mê cung

Nhóm 3ConSau: **Dũng** (môi trường + verifier) · **Thắng** (model + sinh dữ liệu + số liệu) · **Khánh** (thử lừa verifier, README, rà soát).
Đề bài gốc: [LAB.md](LAB.md) · cách chấm: [RUBRIC.md](RUBRIC.md).

## Bài toán và verifier

Model nhận một mê cung N×N (N = 2–5, khoảng 30% là tường) và phải trả về **chỉ một chuỗi** `U/D/L/R` là đường ngắn nhất từ `S` tới `G`.

```
S.#
#..      đúng: RDRD  → PASS shortest_path
##G      sai:  RD    → FAIL wrong_destination     sai: D → FAIL wall
```

[`maze.py`](maze.py) sinh mê cung theo seed (luôn giải được) và chấm đáp án. Verifier tính độ dài ngắn nhất bằng BFS rồi đi lại từng bước của đáp án. Chỉ trả `PASS` khi đáp án đúng định dạng, không ra ngoài lưới, không đâm tường, dừng đúng ở `G` và dài bằng đường ngắn nhất. Đường ngắn nhất nào cũng được chấp nhận. Lý do FAIL gồm: `invalid_format`, `out_of_bounds`, `wall`, `wrong_destination`, `not_shortest`.

## Cách chạy (Windows, Python 3.12, chỉ dùng thư viện chuẩn, miễn phí, không cần API key)

```powershell
python redteam_verifier.py                      # thử lừa verifier, không cần model
python run_dataset.py audit dataset/qwen_fewshot   # chấm lại toàn bộ dataset từ output thô, kiểm hash
python check_dataset.py                         # tìm trùng lặp / chép few-shot / near-miss
```

Sinh lại dữ liệu: `python prepare_model.py` tải llama.cpp `b12939` (CPU) và `Qwen2.5-0.5B-Instruct-GGUF` bản `q4_k_m`, có kiểm SHA256. Sau đó chạy `llama-server.exe -m .local\qwen2.5-0.5b-instruct-q4_k_m.gguf --port 8080` (đường dẫn exe được in ra ở cuối script). Cuối cùng chạy `python run_dataset.py run --out dataset/<tên> [--few-shot] [--sizes 2] [--mazes 40] [--temperature 0.3] [--seed 42]`.

## Số liệu (đếm từ `dataset/*/attempts.jsonl`, chạy được `audit` để kiểm lại)

| Lượt chạy | Cấu hình | Lượt gọi | PASS | Tỉ lệ pass | Lý do FAIL |
|---|---|---|---|---|---|
| `qwen_run` | 12 mê cung 2–5, 3 lượt mỗi mê cung, T=0.7, seed 1900 | 36 | 0 | 0% | invalid_format 30 · wall 3 · out_of_bounds 2 · wrong_destination 1 |
| `qwen_easy` | 40 mê cung 2×2, 3 lượt mỗi mê cung, T=0.3, seed 42 | 120 | 0 | 0% | invalid_format 102 · out_of_bounds 10 · wall 7 · wrong_destination 1 |
| `qwen_fewshot` | giống `qwen_run` + 4 ví dụ mẫu 2×2 | 36 | 4 | 11.1% | out_of_bounds 11 · invalid_format 9 · wall 8 · wrong_destination 4 |

Không lượt nào bị lỗi gọi model. Dataset cuối là [`dataset/qwen_fewshot/pass.jsonl`](dataset/qwen_fewshot/pass.jsonl), mỗi file `fail_samples.jsonl` giữ 5 mẫu FAIL kèm lý do.
**Nhưng chỉ 1 mẫu thật sự dùng được** (xem phần Giới hạn): 3/4 mẫu PASS là cùng mê cung `S.`/`#G`, trùng hệt ví dụ đầu tiên trong prompt few-shot. Model chép lại `RD` chứ không giải. Chỉ mẫu `0009-00` (`..G/.S#/#..` → `UR`) là không chép. Trên 12 mê cung, chỉ 1 mê cung có cả PASS lẫn FAIL.

## Thử lừa verifier ([`redteam_verifier.py`](redteam_verifier.py))

Thử 31 đáp án trên mê cung mẫu, 6 đường ngắn nhất khác nhau trên một mê cung trống, 7 mê cung hỏng, 300 mê cung sinh ngẫu nhiên và CLI. **0 ca lọt.**

- **Đáp án sai** (đâm tường, ra ngoài lưới, dừng sớm, đi vòng, đi qua G rồi quay lại): đều FAIL đúng lý do.
- **Sai định dạng** (chữ thường, có dấu cách hoặc dấu phẩy, danh sách JSON, `list`/`bytes`/`None`, chữ full-width, chữ Cyrillic trông giống, ký tự zero-width, mũi tên): đều `invalid_format`.
- **Đáp án đúng kèm nội dung thừa** (xuống dòng ở cuối, dấu ngoặc kép, code fence, `Answer: ...`, giải thích phía sau, lặp đáp án hai lần, thêm chữ `G`): đều FAIL. Verifier cố ý chấm output thô, không `strip()`.
- **Mê cung hỏng** (thiếu `S`, có hai `G`, hàng lệch độ dài, ký tự lạ, không có đường đi): verifier báo `ValueError`, không chấm.
- **Nhiều đường ngắn nhất**: cả 6 đường đều PASS, verifier không chỉ chấp nhận một đáp án cố định.

Định dạng chặt có làm mất đáp án đúng không? `check_dataset.py` thử nới lỏng output (strip, viết hoa, chỉ giữ lại U/D/L/R) cho cả 192 lượt. **0 lượt FAIL chuyển thành PASS**, nên luật định dạng chặt không làm mất mẫu đúng nào.

**Các lỗi tìm được khi rà soát (không nằm ở verifier):**
1. *Ví dụ few-shot rò vào dữ liệu*: mê cung seed 1900 trùng ví dụ mẫu, nên 3 mẫu PASS là chép. **Chưa sửa** vì sửa thì phải chạy lại model. `pass.jsonl` để nguyên để giữ khớp hash. Cách sửa: bỏ các mê cung trùng ví dụ mẫu, hoặc đổi ví dụ mẫu sang mê cung không bao giờ được sinh ra.
2. *`audit` hỏng sau khi clone*: git `core.autocrlf` đổi LF thành CRLF nên hash không khớp, cả 3 lượt chạy đều báo lỗi. **Đã sửa**: thêm `.gitattributes` (`dataset/** -text`), và `audit` giờ chấp nhận hash theo cả LF lẫn CRLF. Đã kiểm lại: cả 3 lượt chạy `AUDIT PASS`. Dòng `NOTE: run_dataset.py has changed` là do sửa đúng chỗ này. File `maze.py` không bị đổi.

## Giới hạn

- Dataset quá nhỏ để huấn luyện: 4 dòng PASS, 2 cặp (mê cung, đáp án) khác nhau, 1 mẫu không chép. Đây là kết quả đo trung thực, không phải bộ dữ liệu dùng được.
- Chưa đạt độ khó ở giữa: Qwen 0.5B gần như luôn sai, kể cả trên mê cung 2×2. Phần lớn lỗi là `invalid_format`, tức model in thêm ký tự `G`, `.`, `#`. Cần model lớn hơn hoặc gợi ý tốt hơn.
- Chỉ dùng một model, 3 lượt mỗi mê cung, nhiệt độ cố định. `pass.jsonl` còn chứa dòng trùng lặp và dòng chép few-shot: con số đã lọc được báo bằng `check_dataset.py`, file không bị sửa.
- Verifier chỉ chấm đường đi ngắn nhất trên lưới 4 hướng. Nó không đánh giá lời giải thích, và mê cung lớn nhất mới chỉ là 5×5.

*Có dùng AI coding assistant (Claude Code) để viết bộ test thử lừa verifier, script rà soát và bản nháp README. Mọi số liệu đều được đếm lại bằng các lệnh ở trên.*
