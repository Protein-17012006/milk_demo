# Độ bền khi tiệm thay đổi: dữ liệu thật trước — thiết kế

- Ngày 09/12/2026. Người yêu cầu: hoang. Trạng thái: hoang chọn hướng A và yêu cầu xây ngay (*"thực hiện hướng A và triển khai buil luôn"*), không qua vòng duyệt bản thiết kế; mọi lựa chọn ngoài câu đó là của người viết và được liệt kê ở mục 7 để hoang sửa.
- Nhánh `feat/robustness-bench`, tách từ `main` 63b0963. Worktree `C:\Users\huyho\milk_wt\robust-bench`.
- Nguồn: báo cáo nghiên cứu `Milk_Demo\reports\Độ bền model cửa hàng.md` và ghi chú `Milk_Demo\research_notes\Độ bền model cửa hàng\` (ngoài repo).
- Liên quan: spec P4 `2026-11-29-operations-loop-part4-slow-loop-design.md`; spec tự chấm `2026-12-02-self-labelling-loop-design.md`.

## 1. Vì sao làm

hoang, 09/12:
> "chúng tôi cần cải thiện model khả năng nhận diện sản phẩm khi có sự thay đổi trong cửa hàng ví dụ (ánh sáng, chỗ tối, kệ dời, trời mưa, vân vân,...) chúng tôi đã thử nghiệm thêm model mới là yolo 26m và cũng như thử thêm dựng 1 số case khó trong 3D thì vẫn chưa thấy model có dấu hiệu cải thiện khả năng."

Số đo của chính dự án (08–09/12) và tài liệu cho cùng một cách đọc:

- Thước đo hiện có không phân biệt được các phương án: nhóm ca khó có 6, 10 và 33 lon từ 3–5 khung hình gần giống nhau; chênh 1–3 lon là nhiễu.
- Vòng tự gán nhãn chỉ nhận 561 trên 1.781 track (31%) làm nhãn; 43% bị tô xám, 20% (ghost) bị dạy thành nền. Ca khó không vào được tập train.
- 155 ảnh 3D × 6 epoch bằng khoảng 0,2% số lượt ảnh đã tạo nên v4real. YOLO26m tìm đủ lon dễ, không thêm gì ở ca khó.
- Tập train thật là một cửa sổ 1280 cố định, tô xám bên ngoài, từ 8 ngày 23/11–01/12; ngày kệ dời bị loại hẳn (`days.json`, `usable` sai).

## 2. Mục tiêu, ngoài phạm vi

**Mục tiêu.** Model Slide giữ được tỷ lệ tìm thấy và đọc đúng vị khi ánh sáng đổi, có vùng tối, kệ dời, trời mưa; và nhóm *thấy được* một cải thiện khi nó có thật.

**Ba phần, làm lần lượt, mỗi phần một kế hoạch riêng và tự chạy được:**

1. **Thước đo** (bản này tả chi tiết ở mục 4).
2. **Vòng nhãn**: ghost chưa xác minh thành vùng bỏ qua; chép nhãn theo vị trí trong một đoạn tĩnh sang khung model không thấy; đưa các ngày sau 01/12 vào; chọn khung duyệt theo bất đồng. Thiết kế chi tiết viết khi phần 1 đã cho số.
3. **Công thức train**: cửa sổ ngẫu nhiên trên toàn khung; dán lon thật và vật che thật (làm lúc dựng bộ ảnh vì `copy_paste` của Ultralytics 8.4.47 không làm gì với nhãn box); đổi nhiệt độ màu và làm tối bằng gamma kèm nhiễu, không đụng hue; train đủ liều, có nhóm đối chứng, ít nhất 3 seed. Thiết kế chi tiết viết sau phần 2.

**Ngoài phạm vi.** Đổi kiến trúc model; dựng thêm ảnh 3D; đếm theo thời gian cho tầng dưới; cài đặt camera; đưa v4real lên live. Mỗi việc là một quyết định riêng của hoang.

**Điều làm hỏng việc dù code chạy đúng.** Một bảng số trông chắc chắn trên vài khung hình; khung của bộ đo lọt vào tập train; một bước cần agent hay LLM trong vòng chạy đều; một thay đổi nào đó chạm vào worker hay vòng vận hành đang chạy.

## 3. Ràng buộc

- Không có agent hay LLM trong pipeline chạy đều. Gán nhãn một lần cho bộ đo là việc ngoài pipeline, do người làm hoặc do hoang quyết.
- Không đổi hue, saturation khi train (vị = màu).
- Mọi thay đổi trên hệ thống live cần hoang OK. Phần 1 không chạm vào bản clone đang chạy trên HUYHOANG, không ghi vào thư mục của vòng (`store_labels\`, `training\`, `releases\`), không ghi lên backend.
- Máy của Long chỉ đọc. Không in `worker.env`.
- Số đo phải đi qua đúng đường đếm của worker (`long+slide`), nạp bản phát hành như worker nạp.
- Python 3.12, pytest, ruff (120 cột). Thư viện đã có: numpy, OpenCV. Không thêm gói mới.

## 4. Phần 1 — thước đo

### 4.1 Đơn vị độc lập là "đoạn" (episode)

Một đoạn là khoảng thời gian cùng những lon đứng cùng chỗ. Repo đã có khái niệm này: `segments.split` và `day_segments` (`seg-YYYYMMDD-nnn`). Bộ đo dùng lại đúng phép chia đó, nhưng chạy vào thư mục riêng của nó với vùng `860,100,1560,900` (vùng có cả tầng dưới, `truth_lower.REGION`), vì thư mục của vòng chỉ ghi một lần và loại ngày kệ dời.

Khung không thuộc đoạn nào của ngày nó: lấy đoạn cùng ngày có khoảng thời gian chứa nó; nếu không có thì mọi khung như vậy của một ngày gộp thành một đoạn `day-YYYYMMDD-other` (gộp là phía thận trọng: ít đơn vị hơn).

### 4.2 Tệp bộ đo

Một tệp JSON, `{"version": 1, "camera", "region", "sealed_days", "train_days", "records": [...]}`. `region` là vùng mà bên trong đó nhãn của một khung `complete` là đủ (roi của bộ khung nhóm; `None` là cả khung); hai danh sách ngày là ngày giữ riêng và ngày đã train lúc nhập. Mọi lệnh đọc tệp qua `bench_manifest.load`, tức là qua `validate`. Mỗi record là một khung hình:

| Trường | Nghĩa |
|---|---|
| `capture_id`, `day` (YYYY-MM-DD, ICT), `hour` | từ mã khung `CAP-<store>-YYYYMMDD-HHMMSS[-n]`; khung nhóm ghi dưới mã kiểm định `AUD-<camera>-YYYYMMDD-HH` được nhập dưới mã khung lưu trữ có cùng sha256 khi tìm thấy |
| `episode` | mục 4.1 |
| `set` | `sealed` nếu ngày nằm trong các ngày giữ riêng của vòng, ngược lại `dev` |
| `source` | nơi nhãn đến (`team-20261209`, `picked`, …) |
| `complete` | đúng khi mọi lon nhìn thấy trong vùng đều có nhãn; chỉ khi đó mới đếm box thừa và sai số đếm |
| `tags` | nhãn của cả khung (`moved`, `rain`, tên nhóm gốc) và đúng một trong hai: `train-day` khi ngày thuộc tập train và khung nằm ngoài các cửa sổ giữ riêng cố định của vòng, ngược lại `not-train-day` |
| `file`, `sha256` | tên tệp trong thư mục khung của bộ đo, mã băm khi có |
| `units` | danh sách đơn vị theo `slide_gate.Unit` (`box`, `point`, `sku`, `can`, `ignore`) thêm `tier` (`upper`/`lower`/không rõ), `visible` (`clear`/`partial`/`hidden`/không rõ), `tags` |

Khung trống là record `complete` không có lon nào. Một khung chưa có nhãn (`complete` sai, không đơn vị) được giữ trong tệp nhưng không vào số nào.

`validate` từ chối tệp sai hình dạng thay vì đọc sai trong im lặng: `tags` của khung hoặc của đơn vị không phải danh sách chữ, đơn vị không phải đối tượng, `tier` hoặc `visible` ngoài các từ ở bảng trên, `box` không phải bốn số, `point` không phải hai số, `region` không phải `[x0, y0, x1, y1]` với `x0 < x1` và `y0 < y1`.

Nguồn đầu tiên là bộ 238 khung nhóm đã dựng ngày 08–09/12 (`frames.json`, các danh sách đơn vị có tên): hợp các danh sách của một khung, bỏ trùng, tên danh sách thành `tags` của đơn vị, `tier` là `lower` khi có tên danh sách kết thúc bằng `lower`. Nhóm `prior_human_reference` và các nhóm đêm là `complete`; `actual_shadow` và `protected_05_08` thì không (chỉ có các lon đã xác nhận). Khung của nhóm thuộc ngày giữ riêng (03/12, 07/12: 30 khung, 9 lon) bị bỏ khỏi lần nhập: nhóm đã dùng chúng để chọn model ngày 08–09/12, nên chúng không thể là `sealed`, và một ngày không được chia giữa hai tập.

Nguồn thứ hai là các khung của `picks.json` (mục 4.5) do một lượt agent gán nhãn (hoang quyết ngày 09/12): tệp nhãn vào bộ đo bằng lệnh `add-labels`, `source` riêng, `complete` sai cho tới khi một người soát xong khung đó; khung thuộc ngày giữ riêng vào tập `sealed`. Sau khi soát, cùng lệnh đó với `--replace` thay nhãn của đúng nguồn ấy. Lệnh kiểm tệp nhãn theo cùng các luật hình dạng và ghi qua một tệp tạm rồi đổi tên, nên ghi đè lên chính tệp bộ đo không thể để lại một tệp cụt.

### 4.3 Chấm

Luật ghép giữ nguyên của cổng (`slide_gate.match`): box chắc hơn đi trước, một-một; box nhận lon khi tâm box nằm trong box của lon, hoặc điểm của lon nằm trong box. Bộ đo ghi kết quả **từng lon** (tìm thấy, tên được gọi) để ghép cặp giữa hai model.

Mỗi lát cắt (tất cả; `tier`; khung giờ sáng 05–09, trưa 10–14, chiều 15–17, tối 18–23; mỗi tag) cho một hàng:

- số ngày, số đoạn, số lon; tỷ lệ tìm thấy kèm khoảng Wilson 95% tính trên cỡ mẫu hiệu dụng (`n / (1 + (m − 1) × ICC)`, `m = Σn²/Σn`; ICC ước lượng trên các đoạn khi có ít nhất 6 đoạn nhưng không lấy thấp hơn 0,2, ngược lại giả định 0,2);
- tỷ lệ tìm thấy trên lon không mang `visible = hidden`;
- đúng vị trên số lon tìm thấy có vị đã biết;
- số lon thuộc đoạn dự phòng `day-…-other`;
- cờ **"chỉ mô tả"** khi lát cắt có dưới 6 đoạn hoặc dưới 6 ngày.

Một bảng chỉ chấm một tập: mặc định `dev`; với `--sealed` chỉ `sealed`, tên tệp kết quả thêm `-sealed`. Không có lát cắt theo tập.

So hai model trên cùng bộ đo: hiệu tỷ lệ tìm thấy, khoảng 95% bằng bootstrap theo đoạn (2.000 lần, cùng hạt giống), giá trị p của phép thử đổi dấu chính xác trên hiệu từng đoạn (`p`) và trên tổng hiệu từng ngày (`p_days`), số lon được thêm và mất. Kết luận hơn/kém chỉ được in khi khoảng không chứa 0 **và** `p < 0,05` **và** `p_days < 0,05`; thiếu một điều thì là "no difference shown". Lát cắt "chỉ mô tả" không in khoảng và không in kết luận hơn/kém.

Theo khung: box thừa mỗi khung trên khung `complete` có lon, chỉ tính box có tâm trong `region`; box Slide có tên trên 100 khung trống, tính trên cả khung (khung trống đã được soát là không có lon nào); sai số đếm theo vị (trung bình trị tuyệt đối, tỷ lệ cặp khung–vị lệch không quá 1) tính trong `region`, bỏ khung có lon chưa rõ vị. Mỗi số đi kèm số khung, số đoạn và số ngày đứng sau nó. Kết quả từng lon không phụ thuộc `region`.

Mọi tệp JSON kết quả ghi nguồn gốc: sha256 của tệp bộ đo, số record đã chấm, tập; tên, seed, bản phát hành và sha256 trọng số của từng tệp dự đoán.

Nhiễu seed: cùng một công thức train với nhiều seed cho mỗi lát cắt giá trị trung bình, nhỏ nhất, lớn nhất, độ lệch chuẩn. Chênh lệch giữa hai phương án nhỏ hơn khoảng này là không đọc được.

Thiếu khung nào của bộ đo trong tệp dự đoán thì việc chấm dừng với lỗi nêu số khung thiếu (bảng số không được âm thầm nhỏ đi).

Tệp dự đoán làm trên những khung khác với tệp bộ đo đang chấm (cùng mã khung nhưng ảnh khác, hoặc thêm bớt khung) bị từ chối trước khi chấm và trước khi ghi bất cứ tệp nào, cho cả `table`, `compare` và `seeds`: so `frames_sha256` của tệp dự đoán (mục 4.4) với dấu vân tay các khung của tệp bộ đo. Sửa nhãn không đổi dấu vân tay, nên sau lượt soát của người không phải chạy lại model. Tệp dự đoán cũ chưa có khoá này thì so `bench_sha256` với mã băm của cả tệp.

### 4.4 Chạy model

`bench_predict` nạp bản phát hành live như cổng nạp (`milk.release.load_release`, `slide_gate.release_env`, `_pipeline`), tuỳ chọn thay `MILK_SLIDE_WEIGHTS`, đọc từng khung của bộ đo và ghi `{"name", "seed", "release", "weights", "weights_sha256", "bench_sha256", "frames_sha256", "frames", "boxes": {capture_id: [[x, y, w, h, conf, sku], …]}}`. `frames_sha256` là dấu vân tay các khung của tệp bộ đo: sha256 của danh sách cặp (mã khung, sha256 của ảnh) xếp theo mã khung, không phụ thuộc nhãn. Mọi khung được tìm và so `sha256` trước khi nạp model: thiếu khung hoặc tệp trên đĩa khác mã thì dừng ngay.

### 4.5 Chọn khung để gán nhãn

Từ các đoạn ban ngày của những ngày được nêu: mỗi đoạn lấy khung có độ sáng trung vị của vùng kệ, và thêm khung tối nhất nếu nó tối hơn 0,6 lần khung trung vị (cùng cách bày, điều kiện sáng khác). Bỏ khung đã có trong bộ đo. Đoạn của ngày kệ dời mang tag `moved`. Kết quả là `picks.json`; việc ai gán nhãn và bằng đường nào là quyết định của hoang (mục 6).

### 4.6 Bản sao làm hỏng có kiểm soát

Từ các khung `complete` của tập `dev`: tám họ (`gamma_dark`, `low_contrast`, `warm`, `cool`, `blur`, `noise`, `jpeg`, `shadow`), ba mức. `jpeg` và `shadow` không bao giờ được dùng làm augmentation lúc train (họ giữ riêng). Mỗi bản sao giữ nhãn và đoạn của khung gốc, mang tag `corrupt:<họ>-<mức>`, nên so với khung gốc là so ghép cặp hoàn hảo. Bản sao được ghi bằng JPEG chất lượng 95, nên mức của họ `jpeg` chỉ là gần đúng. Mép bóng của họ `shadow` là một đường chéo đặt theo `region` của tệp bộ đo (theo cả khung khi tệp không có `region`), để bóng đổ ngang qua vùng lon; lần chạy đầu đặt mép theo cỡ khung thì bóng nằm dưới tầng trên và không đổi số nào. Đây là cổng chặn thoái lui, không phải đích.

## 5. Các hướng đã cân nhắc

- **A. Dữ liệu thật trước** (hoang chọn, 09/12): sửa thước đo, sửa vòng nhãn, train lại đủ liều; giữ YOLO26s. Bằng chứng trực tiếp nhất: phép thử duy nhất làm số nhích lên ngày 08–09/12 là 44 ảnh cắt từ ca khó thật; tài liệu camera cố định chỉ cùng hướng.
- **B. 3D làm cho đúng**: dựng hàng nghìn ảnh có nhiễu và nén như camera, pretrain rồi fine-tune. Không cần nhãn người cho tập train, nhưng 400 nghìn ảnh dựng vẫn thua 760 ảnh thật trong nghiên cứu gần nhất, và vòng nhãn vẫn dạy ca khó thành nền.
- **C. Đổi kiến trúc** (RF-DETR, hoặc tách tìm lon và đọc vị): lợi khoảng 3 mAP trên dữ liệu nhỏ theo số của chính hãng làm model; chưa có bằng chứng cho ca tối hay che khuất; phải làm lại phần chạy.

## 6. Việc cần hoang quyết (không chặn phần code)

1. Ai gán nhãn các khung của `picks.json` (người qua label studio, hay một lượt agent một lần như ngày 02–04/12 rồi người soát). **hoang, 09/12: agent.**
2. Chạy 3 lần train công thức hiện tại (mỗi lần 4 giờ ban đêm trên HUYHOANG) để đo nhiễu seed. **hoang, 09/12: cho phép chạy.**
3. Các quyết định ngoài phạm vi ở mục 2.

## 7. Lựa chọn của người viết

- Bộ đo dùng lại luật ghép của cổng, không dùng IoU: nhãn hiện có một phần là điểm, và số đo phải so được với cổng.
- Bộ 238 khung của nhóm vào tập `dev`, không `sealed`: nó đã được dùng để chọn model ngày 08–09/12.
- Tập `sealed` là các ngày giữ riêng của vòng (đã bị loại khỏi train), không tạo danh sách ngày mới.
- ICC giả định 0,2 khi lát cắt có dưới 6 đoạn; ngưỡng "chỉ mô tả" là 6 đoạn và 6 ngày.
- Khung giờ: 05–09, 10–14, 15–17, 18–23.
- Ngưỡng khung tối 0,6; các mức của tám họ làm hỏng (ghi trong kế hoạch).
- Không đưa đường chạy "guard+roi" của thử nghiệm 08/12 vào bộ đo: nó chưa có trong repo; bộ đo chấm đường đếm của worker.
- Sau lần review toàn nhánh (09/12): kết luận hơn/kém cần cả khoảng, `p` theo đoạn và `p_days` theo ngày (mô phỏng cho thấy chỉ riêng khoảng gọi sai "hơn" ở 7–14% lần so không có khác biệt với cỡ mẫu này); ICC dùng không thấp hơn 0,2 (khoảng 95% chỉ phủ 0,88–0,93 khi ước lượng bị cắt về 0 với 6–10 đoạn); khung nhóm của ngày giữ riêng bị bỏ khỏi bộ đo; số theo khung tính trong roi của nhóm; `train-day` xét cả cửa sổ giữ riêng cố định của vòng.
- Nhãn do agent gán vào bộ đo với `complete` sai: lon nó ghi được tính vào tỷ lệ tìm thấy và đúng vị, còn box thừa và sai số đếm thì chờ người soát.
- Sau lần review phần thêm sau (Task 8–9, ngày 09/12): tệp dự đoán gắn với các khung bằng dấu vân tay (mã khung và mã băm ảnh), không bằng mã băm của cả tệp bộ đo, vì sửa nhãn không được làm mất hiệu lực các lần chạy model; `validate` kiểm hình dạng; `add-labels` ghi qua tệp tạm.
- Họ `low_contrast` kéo mức xám về trung bình của cả khung, không của vùng kệ: giữ nguyên. Đã đo trên 24 khung `complete` có lon: vùng kệ sáng hơn cả khung ở mọi khung (trung bình 120 so với 103), nên họ này không làm vùng kệ sáng lên.

## 8. Để lại cho người xây

Tên hàm nội bộ, cách in bảng Markdown, cách đọc tham số dòng lệnh, cách tổ chức test, miễn là các chữ ký và giá trị ghi trong kế hoạch được giữ.
