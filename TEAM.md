# Team

LAB 19 · Dataset từ environment của bạn. Nhóm 1–3 người · 105 phút trong buổi · nộp 12:45–13:00.

Hai phần: **environment** (task + verifier) và **dataset** (sinh → chấm → lọc). Nộp ba thứ: code, dataset, README một trang. Cách chấm: [RUBRIC.md](RUBRIC.md).

## Thông tin nhóm

- Tên nhóm (`TenNhom`, không dấu, không khoảng trắng): `3ConSau`
- Lớp: `L3A`
- Nơi nộp (repo, notebook hoặc thư mục; hình thức tự do, miễn người khác mở ra và hiểu được): repo https://github.com/DungZai/K5-L3A-Track3-DAY19-3ConSau-SyntheticDatasetLab (bắt đầu đọc từ [README.md](README.md))
- Task nhóm chọn: tìm đường ngắn nhất trong mê cung lưới N×N. Model trả về chuỗi `U/D/L/R`, verifier dùng BFS để chấm `PASS`/`FAIL` kèm lý do.

## Thành viên

Họ tên đầy đủ và MSSV của mọi thành viên. Nhóm một người chỉ điền dòng 1; nhóm hai người để trống dòng 3.

Vai do nhóm tự chia theo hai phần của lab:

- **Environment:** task, `reset` / action / `step`, chỗ model làm việc.
- **Verifier:** code trả PASS hoặc FAIL kèm lý do, và một ca đã thử lừa verifier (kết quả, và cách vá nếu lách được).
- **Dataset và README:** số lượt sinh, số giữ, vài mẫu bị loại kèm lý do, giới hạn còn thiếu.

| STT | Họ và tên | MSSV | Vai |
| --: | --------- | ---- | --- |
|   1 | Hồ Văn Dũng | 2A202603458 | Environment + verifier (`maze.py`) |
|   2 | Kiều Văn Thắng | 2A202603424 | Dataset: model policy dạng bảng, sinh và lọc dữ liệu (`maze_policy.py`, `generate_dataset.py`). **Bản được chọn.** |
|   3 | Nguyễn Triều Dương | 2A202603524 | Dataset: model Qwen2.5-0.5B chạy trên máy (`run_dataset.py`, `prepare_model.py`), dùng để so sánh với bản của Thắng |
|   4 | Nguyễn Khắc Khánh | 2A202603472 | Thử lừa verifier, rà soát dataset, README (`redteam_verifier.py`, `check_dataset.py`, `README.md`) |

Thắng và Dương cùng phụ trách phần dataset. Mỗi người làm một hướng model riêng, sau đó nhóm so sánh và chọn bản của Thắng (xem bảng so sánh ở mục của Thắng).

## Cá nhân

## HoVanDung-2A202603458

### Phần việc phụ trách

Phần 1: environment và verifier, file [`maze.py`](maze.py).

### Đóng góp cụ thể

- `generate_maze(size, seed, wall_density)` sinh mê cung vuông theo seed. Khi đặt tường, mỗi bức tường làm mất đường đi từ `S` tới `G` sẽ bị gỡ lại, nên mê cung sinh ra luôn giải được.
- `verify_path(grid, output)` tính độ dài ngắn nhất bằng BFS, rồi đi lại từng bước của đáp án. Chỉ trả `PASS` khi đáp án đúng định dạng (chỉ gồm `U/D/L/R`), không ra ngoài lưới, không đâm tường, dừng đúng ở `G` và dài bằng đường ngắn nhất. Lý do FAIL gồm: `invalid_format`, `out_of_bounds`, `wall`, `wrong_destination`, `not_shortest`. Mê cung hỏng (thiếu `S`/`G`, hàng lệch độ dài, ký tự lạ, không có đường đi) bị báo `ValueError` chứ không được chấm.
- CLI: `python maze.py generate` và `python maze.py verify <moves>`, thoát với mã 0 chỉ khi `PASS`.
- Ví dụ gửi cho nhóm: mê cung `S.#/#../##G`, đáp án đúng `RDRD` (PASS), đáp án sai `RD` (FAIL `wrong_destination`).

### Bằng chứng

- Commit `d4eeb01`.
- Chạy lại: `python maze.py generate --size 5 --seed 1`, sau đó `python redteam_verifier.py` (31 ca, 0 ca lọt).

## KieuVanThang-2A202603424

### Phần việc phụ trách

Phần 2: sinh, chấm và lọc dữ liệu bằng model policy dạng bảng, file [`maze_policy.py`](maze_policy.py) và [`generate_dataset.py`](generate_dataset.py). Bản này được nhóm chọn làm dataset nộp.

### Đóng góp cụ thể

- `maze_policy.py` (`tabular_maze_policy_v1`): đếm các "bước ngắn nhất" theo trạng thái quan sát (hướng tới `G` và các ô kề đi được) trên 500 mê cung huấn luyện (seed 10000–10499, cỡ 4–6). Mê cung đánh giá được loại khỏi tập huấn luyện. Khi chạy, policy chọn bước ngẫu nhiên có trọng số (đếm + 1), nên lúc đúng lúc sai.
- `generate_dataset.py`: 12 mê cung (cỡ 4–5, seed 19–30) × 4 lượt = **48 lượt sinh**. Kết quả: **23 PASS** (47.9%), **25 FAIL** (tất cả là `not_shortest`), 7/12 mê cung có cả PASS lẫn FAIL. Sau khi bỏ các đáp án trùng, `passed.jsonl` **giữ 11 mẫu**. Mẫu bị loại nằm trong `rejected.jsonl`, kèm lý do.

**So sánh hai model (Thắng và Dương) và lý do chọn:**

| | Qwen2.5-0.5B (Dương) | Policy dạng bảng (Thắng) |
|---|---|---|
| Lượt sinh | 192 (3 lần chạy) | 48 |
| PASS | 4 (chỉ ở lần chạy có ví dụ few-shot), 0 khi không có ví dụ | 23 |
| Tỉ lệ pass | 0% / 0% / 11.1% | 47.9% |
| Mẫu dùng được | 1 (3/4 PASS là chép ví dụ few-shot) | 11 đáp án khác nhau |
| Mê cung có cả PASS và FAIL | 1/12 | 7/12 |
| Lỗi chính | `invalid_format` (in thêm `G`, `.`, `#`) | `not_shortest` (đi vòng) |

Nhóm chọn policy dạng bảng vì nó cho độ khó ở giữa (pass rate gần 50%) và nhiều mê cung có cả PASS lẫn FAIL, đúng điều lab yêu cầu. Qwen 0.5B gần như luôn sai, nên dataset gần như rỗng.

### Bằng chứng

- Commit `2cbdd74` (push từ tài khoản của Dũng), commit `e07ba11` (bỏ dòng PASS trùng).
- Chạy lại: `python generate_dataset.py --output dataset_new` cho ra các file giống hệt từng byte với [`dataset/`](dataset/). `python check_dataset.py` chấm lại toàn bộ và đếm lại số liệu (`CHECK PASS`).

## NguyenTrieuDuong-2A202603524

### Phần việc phụ trách

Phần 2: hướng model thứ hai để so sánh, gồm Qwen2.5-0.5B-Instruct (GGUF `q4_k_m`) chạy trên máy bằng llama.cpp `b12939`, file `prepare_model.py` và `run_dataset.py`.

### Đóng góp cụ thể

- `prepare_model.py` tải runtime và model, có kiểm SHA256 và ghi lại nguồn gốc (provenance). `run_dataset.py` gọi model nhiều lượt, chấm bằng `verify_path`, ghi `attempts.jsonl` / `pass.jsonl` / `fail_samples.jsonl` / `stats.json` / `manifest.json` (có hash), và có lệnh `audit` để chấm lại từ output thô.
- Ba lần chạy (192 lượt):
  - `qwen_run`: 36 lượt, 0 PASS;
  - `qwen_easy`: 120 lượt trên mê cung 2×2, 0 PASS;
  - `qwen_fewshot`: 36 lượt, 4 PASS.

  Phần lớn FAIL là `invalid_format`.
- Kết quả được dùng làm mốc so sánh (xem bảng ở mục của Thắng). Nhóm không chọn bản này, nên code đã được revert khỏi nhánh chính.

### Bằng chứng

- Commit `b0eedc3` (nhánh `duongnguyen`). Code và dữ liệu vẫn xem được ở commit đó.
- Chạy lại (cần checkout `b0eedc3`): `python run_dataset.py audit dataset/qwen_fewshot`.

## NguyenKhacKhanh-2A202603472

### Phần việc phụ trách

Thử lừa verifier, rà soát bài nộp, viết README: [`redteam_verifier.py`](redteam_verifier.py), [`check_dataset.py`](check_dataset.py), [`README.md`](README.md).

### Đóng góp cụ thể

- **Thử lừa verifier:** 31 đáp án gồm đáp án sai, sai định dạng (chữ thường, Unicode trông giống chữ thật, zero-width, list/bytes/None) và đáp án đúng kèm nội dung thừa (xuống dòng, code fence, `Answer:`). Thêm vào đó là 6 đường ngắn nhất khác nhau trên một mê cung, 7 mê cung hỏng, 300 mê cung sinh ngẫu nhiên và CLI. **0 ca lọt**, nên không phải vá `maze.py`.
- **Lỗi tìm được và đã sửa:**
  - bản Qwen: lệnh `audit` hỏng sau khi clone vì lệch line ending CRLF/LF;
  - bản policy: 12/23 dòng PASS trùng lặp, đã sửa `generate_dataset.py` để mỗi đáp án chỉ ghi một lần;
  - bản Qwen: 3/4 mẫu PASS là chép ví dụ few-shot, đã ghi vào README.
- `check_dataset.py` chấm lại mọi dòng, sinh lại mê cung từ seed, so số liệu với `summary.json`, báo dòng trùng và kiểm tra mê cung đánh giá không lọt vào tập huấn luyện.
- Có dùng AI coding assistant (Claude Code) để viết test, script rà soát và bản nháp README (đã ghi trong README).

### Bằng chứng

- Commit `16146e4`, `e07ba11`.
- Chạy lại: `python redteam_verifier.py` (31 ca, 0 ca lọt) và `python check_dataset.py` (`CHECK PASS`).
