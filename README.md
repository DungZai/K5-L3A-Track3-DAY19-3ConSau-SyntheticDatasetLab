# LAB 19 · Dataset tìm đường ngắn nhất trong mê cung

Nhóm 3ConSau: **Dũng** (môi trường + verifier) · **Thắng** và **Dương** (mỗi người một model, so sánh rồi chọn bản policy của Thắng) · **Khánh** (thử lừa verifier, README, rà soát).
Đề bài gốc: [LAB.md](LAB.md) · cách chấm: [RUBRIC.md](RUBRIC.md) · phân công: [TEAM.md](TEAM.md).

## Bài toán và verifier

Model nhận một mê cung N×N (khoảng 35% là tường) và phải trả về **chỉ một chuỗi** `U/D/L/R` là đường ngắn nhất từ `S` tới `G`.

```
S.#
#..      đúng: RDRD  → PASS shortest_path
##G      sai:  RD    → FAIL wrong_destination     sai: D → FAIL wall
```

[`maze.py`](maze.py) sinh mê cung theo seed (luôn giải được) và chấm đáp án. Verifier tính độ dài ngắn nhất bằng BFS rồi đi lại từng bước của đáp án. Chỉ trả `PASS` khi đáp án đúng định dạng, không ra ngoài lưới, không đâm tường, dừng đúng ở `G` và dài bằng đường ngắn nhất. Đường ngắn nhất nào cũng được chấp nhận. Lý do FAIL gồm: `invalid_format`, `out_of_bounds`, `wall`, `wrong_destination`, `not_shortest`.

## Model

[`maze_policy.py`](maze_policy.py) (`tabular_maze_policy_v1`) là một policy xác suất dạng bảng, **không phải LLM**, chạy trên máy, miễn phí. Mỗi bước nó nhìn hướng tới G và các ô kề đi được, rồi chọn bước theo số đếm "bước ngắn nhất" học từ 500 mê cung huấn luyện (seed 10000–10499, cỡ 4–6). Mê cung đánh giá bị loại khỏi tập huấn luyện. Chọn ngẫu nhiên có trọng số (+1 smoothing) nên lúc đúng lúc sai.

Trước đó nhóm đã thử Qwen2.5-0.5B-Instruct (GGUF, llama.cpp): pass rate 0% không có ví dụ mẫu, 11% có 4 ví dụ mẫu. Nhưng 3/4 mẫu PASS là chép ví dụ mẫu, vì một mê cung đánh giá trùng hệt ví dụ trong prompt. Hướng này đã bỏ, code và dữ liệu vẫn còn ở commit `b0eedc3`.

## Cách chạy (Python 3.12, chỉ dùng thư viện chuẩn)

```powershell
python generate_dataset.py --output dataset_new   # sinh lại; mặc định seed 19, 12 mê cung 4–5, 4 lượt
python check_dataset.py                           # chấm lại mọi dòng, đếm lại, so với summary.json
python redteam_verifier.py                        # thử lừa verifier
```

Sinh lại bằng tham số mặc định cho ra `passed.jsonl`, `rejected.jsonl` và `summary.json` **giống hệt từng byte** với [`dataset/`](dataset/) (đã chạy hai lần để kiểm).

## Số liệu ([`dataset/summary.json`](dataset/summary.json), đã đếm lại bằng `check_dataset.py`)

| Mê cung | Lượt | PASS | FAIL | Tỉ lệ pass | Mê cung có cả PASS lẫn FAIL | Lý do FAIL |
|---|---|---|---|---|---|---|
| 12 (cỡ 4 và 5, seed 19–30) | 48 (4 lượt/mê cung) | 23 | 25 | 47.9% | 7/12 | `not_shortest` 25 |

- 23 lượt PASS chỉ gồm **11 cặp (mê cung, đáp án) khác nhau**, vì policy hay chọn lại cùng một đường. `generate_dataset.py` vẫn đếm đủ 23 để tính tỉ lệ pass, nhưng chỉ ghi mỗi cặp một lần vào `passed.jsonl`: `passed_exported` = 11, `duplicate_passes_dropped` = 12.
- 9/12 mê cung có ít nhất một PASS. 3 mê cung (seed 20, 23, 28) không lần nào giải đúng.
- 0 mê cung đánh giá trùng với mê cung huấn luyện.

## Thử lừa verifier ([`redteam_verifier.py`](redteam_verifier.py))

Thử 31 đáp án trên mê cung mẫu, 6 đường ngắn nhất khác nhau trên một mê cung trống, 7 mê cung hỏng, 300 mê cung sinh ngẫu nhiên và CLI. **0 ca lọt.**

- **Đáp án sai** (đâm tường, ra ngoài lưới, dừng sớm, đi vòng, đi qua G rồi quay lại): đều FAIL đúng lý do.
- **Sai định dạng** (chữ thường, có dấu cách hoặc dấu phẩy, danh sách JSON, `list`/`bytes`/`None`, chữ full-width, chữ Cyrillic trông giống, ký tự zero-width, mũi tên): đều `invalid_format`.
- **Đáp án đúng kèm nội dung thừa** (xuống dòng ở cuối, dấu ngoặc kép, code fence, `Answer: ...`, giải thích phía sau, lặp đáp án hai lần, thêm chữ `G`): đều FAIL. Verifier cố ý chấm output thô, không `strip()`.
- **Mê cung hỏng** (thiếu `S`, có hai `G`, hàng lệch độ dài, ký tự lạ, không có đường đi): verifier báo `ValueError`, không chấm.
- **Nhiều đường ngắn nhất**: cả 6 đường đều PASS, verifier không chỉ chấp nhận một đáp án cố định.

**Các lỗi tìm được khi rà soát (không nằm ở verifier):**
1. Ở bản Qwen: ví dụ few-shot rò vào dữ liệu, và `audit` hỏng sau khi clone vì CRLF/LF. Bản này đã bị thay, nên không còn ảnh hưởng.
2. Ở bản của Dũng: 12/23 dòng trong `passed.jsonl` là đáp án trùng lặp. **Đã sửa**: `generate_dataset.py` giờ bỏ các dòng PASS trùng khi ghi file, và `summary.json` ghi rõ số dòng đã bỏ. `check_dataset.py` sẽ báo lỗi nếu còn dòng trùng. Sinh lại vẫn cho ra cùng các lượt như trước (`rejected.jsonl` không đổi).

## Giới hạn

- Policy chỉ đi vào ô hợp lệ, nên dữ liệu thật **không bao giờ** có lỗi `invalid_format`, `wall` hay `out_of_bounds`. Các nhánh đó của verifier chỉ được kiểm bằng `redteam_verifier.py`. Lỗi `wrong_destination` chỉ xuất hiện ở mê cung lớn, khi policy dùng hết giới hạn 2·N² bước: thử với cỡ 8–9 thì có 30/65 lượt FAIL vì lý do này, còn cỡ 4–5 hiện tại thì không có lượt nào.
- 3 mê cung (seed 20, 23, 28) cả 4 lượt đều FAIL. Đây không phải lỗi: task có độ khó ở giữa thì sẽ có mê cung model không giải được.
- Dataset nhỏ: 11 đáp án PASS khác nhau, trên 9 mê cung cỡ 4–5. Các đáp án đều do policy dạng bảng sinh ra nên chất lượng chỉ tương đương BFS, không có lời giải thích hay suy luận.
- Không có lời giải bằng ngôn ngữ tự nhiên. Muốn dùng để huấn luyện LLM thì phải tự đóng gói thành prompt và câu trả lời.
- Verifier chỉ chấm đường đi ngắn nhất trên lưới 4 hướng.

*Có dùng AI coding assistant (Claude Code) để viết bộ test thử lừa verifier, script rà soát và bản nháp README. Mọi số liệu đều được đếm lại bằng các lệnh ở trên.*
