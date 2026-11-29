# Vòng vận hành, phần 4: vòng chậm — tự gán nhãn và train lại theo điều kiện — thiết kế

Ngày 29/11/2026. Trạng thái: hoang duyệt ngày 29/11 (*"ok duyệt viết kế hoạch"*), sau một lượt đọc độc lập của người sẽ xây.

Liên quan:
- `2026-11-27-operations-loop-design.md`: bản thiết kế chung, hoang duyệt ngày 27/11. Mục 5.5 là phần này; mục 5.7 dòng 4 là tiêu chí "xong". Bản này cụ thể hoá mục 5.5 và đổi cổng đo (mục 5.8 dưới đây).
- `2026-11-25-auto-label-design.md`: tự gán nhãn (5.1–5.4b), frame review (5.5), nhãn và tập train Slide v4 (5.6), cổng 1 và cổng 2 (5.7).
- `2026-11-28-blind-flavour-labels-design.md`: nhãn mù.
- `2026-11-29-missed-flavour-not-visible-design.md`: lon sót "không thấy vị" (B1).
- Kế hoạch phần 1 (cửa lên live): `docs/superpowers/plans/2026-11-27-operations-loop-part1-backbone.md`.
- Kế hoạch phần 3 (chất lượng nhãn): `docs/superpowers/plans/2026-11-28-operations-loop-part3-label-quality.md`.

## 1. Vì sao làm

**hoang nêu ngày 27/11** (bản thiết kế chung, mục 1):
- Gán nhãn và train là việc lặp đi lặp lại; team cần bớt công đó.
- Người gán trên website muốn biết việc mình làm có làm model tốt lên không.
- Model phải được train lại ít nhất mỗi chu kỳ hai tuần.

**Hiện trạng, kiểm ngày 29/11, chỉ đọc:**
- **Chuỗi tự gán nhãn đã xây (25–26/11) nhưng chưa chạy thật lần nào.** Bảng audits chưa có frame `REV-` nào. Hai lần chạy tay ngày 25–26/11 chỉ ghi ra file trên HUYHOANG (`store_eval\autolabel_*`).
- **Slide chưa từng được train bằng ảnh thật.** Bản live là Slide v3 (`slide_pilot\runs_v3\best.pt`), train ngày 21/11 trên máy Long, chỉ bằng ảnh tổng hợp v2 và v3.
- **Frame trên HUYHOANG** (`store_frames\CAM-S01-A`) chỉ tới ngày 26/11; `manifest.jsonl` ghi lúc 26/11 14:47. Việc gom frame chạy tay.
- **Repo chưa có ba thứ cho Slide:** dựng tập train, train, và cổng 2. `dataset.py` và `evaluate.py` viết cho TH.
- **Nhãn của người** (bảng audits, 29/11 13:40):
  - 88 frame chấm điểm (AUD) đã xong;
  - 45 frame dạy (TRN) đã xong, 9 frame đang chờ;
  - 2 frame so sánh (CMP).
  - Trên frame dạy có 508 box Slide đã chấm: Sour Cream 238, Cheese 121, Original 96, Hot 53. Trong đó có 30 lần sửa Wrong SKU.
  - Có 175 điểm lon Slide sót: Hot 92, Sour Cream 65, Cheese 9, Original 9.
- **Nhãn vị gán trước khi có nhãn mù nghiêng theo gợi ý của v3:**
  - 89% câu trả lời theo đúng vị model gợi ý.
  - Trong 9 box "Cheese" được soát lại ngày 28/11, có 7 box là lon Original.
  - Nhãn mù dự kiến lên live cùng bản deploy đêm 29/11. Trước đó không có câu trả lời mù nào.
- **Tập giữ riêng của Slide** (`store_labels\slide\truth.json`):
  - 10 keyframe: 5 vào tối 23/11, 5 vào ngày 25/11;
  - 173 dòng, trong đó 126 dòng biết vị: Cheese 40, Sour Cream 56, Original 25, Hot 5.
  - Tập này chưa có các kiểu xếp từ 26/11: tầng dưới nằm dưới thùng Nestlé, thùng giấy nhìn từ trên xuống, tủ dời chỗ ngày 28/11.
- **Cửa lên live (phần 1) nhận ngay một bản mới.** milk-ops tự đăng ký và cho chạy song song mọi thư mục release mới. Trang Model live hiện dòng "Stopped: <lý do>" cho một bản bị dừng.
- **Phần 3 đã chừa chỗ cho phần này.**
  - Khi dòng của một bản trong bảng model-versions có `label_frames` và `labellers`, trang Model ghi "Trained with N labelled frames from M people".
  - Dòng "Your labels" chỉ ra bản live nào đã dùng nhãn của người.

**hoang quyết trong phiên này (29/11):**
- *"Cứ chạy như bình thường, đừng để ý demo"*: không xếp lần chạy nào theo buổi demo 02/12. Bản nào qua cổng thì đi qua cửa ngay.
- Cổng đo: cách C (mục 4.2 và 5.8).
- Cách xây: milk-ops quyết khi nào chạy, một tiến trình chu kỳ riêng làm việc nặng theo từng chặng (mục 4.1).

## 2. Mục tiêu, không làm, thất bại dù chạy

**Mục tiêu:**
1. Một lần train do điều kiện tự khởi động chạy hết chuỗi mà không ai gõ lệnh. Kết quả là một bản ứng viên đi qua cửa, hoặc một dòng "Stopped" có số. Đây là tiêu chí "xong" của phần 4.
2. Việc người làm đi vào model:
   - người chấm frame review trên trang Model;
   - nhãn sạch dạy vị;
   - bản mới ghi rõ nó dùng bao nhiêu frame của bao nhiêu người.
3. Lần train thật đầu tiên của Slide (Slide v4) bằng ảnh thật.
4. Không làm hại việc đếm đang chạy thật.

**Không làm trong phần này:**
- **TH.** Nhãn TH mới từ website gần như chưa có, và model TH đang qua cổng (0,998 / 0,992 / 0,992). Chuỗi được viết theo nhóm hàng để TH vào sau.
- Kích hoạt khi KPI tụt; kích hoạt khi có sản phẩm mới (phần 5).
- Bảng điều khiển train đầy đủ trên trang Model. Lát 2 chỉ thêm nút "Train now" và một dòng tiến độ.
- Biến điểm lon sót thành box, ví dụ bằng YOLOE. Lần này điểm sót chỉ được che xám.
- Danh sách nhãn đáng ngờ sau mỗi lần train (spec chung 5.4).
- Chấm lại mù các frame chấm điểm (AUD) cũ.
- Xoá frame cũ trên HUYHOANG (ổ còn khoảng 730 GB trống).
- Nhiều camera, train trên cloud, nhiều ứng viên cùng lúc.

**Thất bại dù chạy:**
- Frame `AUD-`, hoặc frame của một cửa sổ hay ngày giữ riêng, lọt vào tập train, kho ảnh, hay nguồn quyết định để dùng lại.
- Một câu "Right" bấm theo gợi ý trước khi có nhãn mù dạy vị cho v4.
- Lon Slide nhìn thấy được mà không có nhãn và cũng không bị che, nằm trong ảnh train như nền.
- Thứ tự lớp của tập train khác thứ tự lớp của bản gốc đem ra train tiếp.
- Đổi hue hay saturation khi train.
- Train làm worker chậm tới mức ứng viên đang chạy song song bị dừng vì trễ, hoặc làm worker thiếu bộ nhớ GPU.
- Hàng chờ của người bị ngập vì frame review.
- Một lần chạy hỏng được thử lại mỗi phút, hoặc treo mãi mà không ai thấy.
- Trang Model ghi "Trained with N labelled frames" mà con số đó sai.
- Vòng chạy đều nhưng lần nào cũng ra "Stopped" mà không ai biết vì sao. Lý do phải ghi rõ trên dòng đó.

## 3. Ràng buộc

**HUYHOANG:**
- **GPU:** RTX 5090, 32,6 GB.
  - Lúc 13:40 ngày 29/11 đã dùng 14 GB: worker cộng các chương trình của người dùng máy. Máy này còn chạy Premiere Pro và game.
  - Lần train TH (batch 12, ảnh 1280) dùng khoảng 19 GB.
- **Smart App Control bật.** Không cài thư viện có DLL mới vào `.venv` của worker. Môi trường riêng thì mượn torch của `.venv` qua file `.pth`.
- **Môi trường có sẵn:**
  - `.venv` (của worker): torch 2.11, ultralytics 8.4.47, không có albumentations;
  - `.venv-label`: YOLOE, mượn torch;
  - `.venv-ops`: boto3, của milk-ops.
- **Profile `milk`** (kiểm ngày 29/11):
  - đọc được frame của hub trên S3, bảng captures, bảng audits;
  - ghi được dòng vào bảng audits (thử bằng lệnh ghi có điều kiện, không ghi gì);
  - ghi được bảng model-versions và bucket analytics (từ phần 1).
- **File cài đặt của ultralytics** trong `%APPDATA%\Ultralytics` dùng chung giữa các môi trường có phiên bản khác nhau, và bị đặt lại về mặc định (thấy ngày 29/11). Mọi lệnh train và đo phải truyền đường dẫn tuyệt đối.
- **Máy từng tắt đột ngột** (27/11). Mọi chặng phải chạy tiếp được sau khi máy khởi động lại.
- **Tiến trình chạy dưới SYSTEM.** milk-ops chạy dưới tài khoản SYSTEM với biến môi trường AWS do `run-ops.ps1` đặt. Tiến trình con thừa hưởng cả hai.

**Tiệm và camera:**
- Tiệm mở từ 06:00 đến 22:00. Ban đêm tủ Slide được cất.
- Tủ có thể dời chỗ: ngày 28/11 tủ dời sang mép trái rồi bị cất; ngày 29/11 đã về chỗ cũ.
- Vùng Slide trong `training/store_view/cameras/CAM-S01-A.json` là `880,120,1520,720`.
- Từ khoảng 26/11, nhiều lon Slide đứng ở tầng dưới, nằm dưới một thùng Nestlé, hoặc trong thùng giấy nhìn từ trên xuống, nên chỉ thấy nắp. Ngày 28/11, YOLOE trong vùng này chỉ khớp được 54% điểm lon sót; nới vùng thành `860,100,1560,900` thì khớp được 60%.
- Worker đọc luồng 30 giây mỗi 5 phút. Một ứng viên đang chạy song song bị dừng khi trễ ba cửa sổ liền.

**Dữ liệu:**
- Hub giữ frame 30 ngày. Frame AUD, TRN, REV có bản sao giữ mãi trong bucket analytics.
- Mỗi frame khoảng 0,8 MB, tức khoảng 1 GB một ngày. Tải từ S3 về tốn khoảng 1–2 USD cho 14 ngày.
- **Ảnh tổng hợp Slide nằm trên máy Long**, chưa có trên HUYHOANG:
  - `dataset_v2` và `dataset_v3` ở `/storage/datagent_archive/slide_pilot/`, nặng 2,6 GB và 2,5 GB;
  - mỗi bộ có 5.605 ảnh train và 323 ảnh val;
  - `dataset_v3mix` của v3 gồm phần train của cả hai bộ, phần val của v3.
- **Slide v3:**
  - lớp theo thứ tự `0 original145, 1 sourcream150, 2 cheese145, 3 hot160`;
  - train ở ảnh 1280, tiếp từ v2, 24 epoch, batch 12, hue và saturation để mặc định của ultralytics.
- **Chỗ lệch thứ tự lớp:** file cấu hình camera ghi lớp theo vần chữ cái (`cheese145, hot160, original145, sourcream150`), và `auto_label_labels.write_segment` đánh số lớp theo file cấu hình đó.
- **`harvest.py` ghi đè `manifest.jsonl`** chỉ bằng các ngày được hỏi.
- **Mã đoạn không ổn định:** `segments.py` đánh số đoạn theo vị trí (`seg-0001`…), nên mã đổi khi thêm frame. Trong khi đó mã frame review là `REV-<camera>-<mã đoạn>`, và `push` không bao giờ ghi đè.

**Luật đã có, giữ nguyên:**
- Frame AUD và phần giữ riêng không bao giờ dùng để train, nạp kho hay chỉnh ngưỡng.
- Kho ảnh chỉ nhận nhãn của người.
- Box đang tranh chấp không hiện gợi ý.
- Một bản chạy không bao giờ bị ghi đè.
- Mỗi lúc chỉ một ứng viên.
- Chỉ team_admin đưa một bản lên live, sau khi người chấm đã cho kết luận.
- Mọi thay đổi trên live cần hoang OK.

## 4. Các cách đã cân nhắc

### 4.1 Ai điều khiển chuỗi train

| Cách | Được | Mất |
|---|---|---|
| **1. milk-ops quyết khi nào, tiến trình chu kỳ riêng làm theo chặng** (hoang chọn 29/11) | Máy khởi động lại thì chạy tiếp từ chặng dở. Việc nặng nằm ngoài tiến trình giữ cửa. "Train now" đi theo đường yêu cầu đã có | Hai mảnh phải ăn khớp nhau |
| 2. milk-ops tự làm từng bước nhỏ trong `decide.py` | Chỉ một máy trạng thái | Phần giữ cửa, đang chạy thật, phình to và dễ vỡ |
| 3. Một task riêng chạy cả chuỗi mỗi đêm | Đơn giản nhất | Trái spec (máy chạy việc điều khiển chuỗi). Một tiến trình phải sống qua cả ngày chờ người chấm |

### 4.2 Cổng đo

| Cách | Được | Mất |
|---|---|---|
| A. Cổng 2 như đã viết (đúng vị ≥ live + 10 điểm) cho mọi lần | Ít lần chạy song song | Lần sau lại phải hơn bản đang live 10 điểm nữa, nên vòng hầu như chỉ ra "Stopped" |
| B. Cổng chỉ chặn bản hỏng hoặc kém hơn; "tốt hơn" do chạy song song và người chấm quyết | Đúng vai của cửa phần 1 | Nhiều lần chạy song song hơn, thêm tối đa 8 frame so sánh mỗi ngày |
| **C. +10 điểm cho lần đầu, B cho các lần sau** (hoang chọn 29/11) | Lần đầu là ảnh thật so với v3 chỉ train bằng ảnh tổng hợp, nên phải hơn rõ | — |

### 4.3 Lần chạy đầu và buổi demo

Đã hỏi ba cách: chạy trước demo; chạy trước demo nhưng chặn cửa tới sau demo; hay chạy sau demo. hoang trả lời: cứ chạy như bình thường, demo không liên quan. Không có ngày nào được giữ lại vì demo.

### 4.4 Nhãn vị gán trước khi có nhãn mù

| Cách | Được | Mất |
|---|---|---|
| Dùng hết như nhãn của người | Nhiều nhãn nhất | v4 học lại lỗi Original bị gọi thành Cheese/Hot của v3 |
| Chỉ che xám | Không học lỗi | Mất khoảng 500 box Slide |
| **Che xám, và đưa 47 frame dạy cũ cho người chấm lại theo kiểu mù** (đề xuất của Claude, hoang không phản đối) | Không học lỗi; lấy lại số box đó với khoảng 45 phút gán | Thêm việc cho người gán, một lần |

## 5. Thiết kế

### 5.1 Toàn cảnh

```
milk-ops (mỗi phút; điều kiện train xét mỗi 30 phút)
  điều kiện bật: đủ 14 ngày | đủ 300 nhãn vị sạch mới | "Train now" (lát 2)
  và: không có lần train nào đang chạy; không có ứng viên đang chạy song song hay đang chờ
        │ khởi động
        ▼
tiến trình chu kỳ, chặng 1 (đêm đầu tiên)
  gom frame ngày mới → chia đoạn ngày mới → dựng kho ảnh từ nhãn sạch
  → tự gán nhãn ngày mới (A: Slide đang live, B: YOLOE) → cổng 1 → hàng chờ → đẩy tối đa 20 frame review
        │ người chấm trên trang Model (ngày hôm sau, tới 21:00)
        ▼
tiến trình chu kỳ, chặng 2 (đêm kế tiếp)
  xuất quyết định của người → viết nhãn (che xám chỗ chưa rõ) → tập train Slide
  → kiểm dữ liệu → train (tối đa 4 giờ, giới hạn VRAM) → đo trên phần giữ riêng → cổng
        │
        ├─ qua cổng: thư mục release mới → milk-ops cho chạy song song → người chấm → team_admin Put live
        └─ trượt hoặc lỗi: dòng "Stopped: <số hoặc lý do>" trên trang Model
```

### 5.2 Khi nào một lần train bắt đầu

**Điều kiện bật** (chỉ cần một):
- **Lịch:** đã 14 ngày kể từ lần train trước của nhóm hàng.
  - "Lần train trước" là lần chạy gần nhất đã tới chặng 2.
  - Khi chưa có lần nào, mốc là ngày của file weights Slide đang live. Với v3 là 21/11, nên lần đầu theo lịch rơi vào 05/12.
- **Đủ nhãn sạch mới:** kể từ lúc lần train trước đọc nhãn, có ít nhất 300 nhãn vị sạch (mục 5.4) cho nhóm hàng trên các frame phía train. Ngưỡng này ghi trong cấu hình.
- **"Train now"** của team_admin (lát 2, mục 5.13).

**Điều kiện chặn** (không được có cái nào):
- Có một lần train đang chạy hoặc đang chờ người chấm.
- Có một ứng viên đang chạy song song, hoặc một bản đang chờ vào chạy song song.
  - Lý do: train làm worker chậm, và ứng viên bị dừng khi trễ ba cửa sổ liền.
  - Điều kiện bật vẫn được giữ và xét lại khi lần chạy song song kết thúc.
- Lần chạy trước bị lỗi chưa quá 24 giờ.
  - Nếu hai lần liền bị lỗi thì chỉ chạy lại ở mốc 14 ngày kế tiếp, hoặc khi có "Train now".

milk-ops xét các điều kiện mỗi 30 phút, vì việc đếm nhãn phải đọc cả bảng audits.

### 5.3 Hai chặng

Tiến trình chu kỳ (`python -m ops.cycle --run <id> --stage 1|2`):
- Do milk-ops khởi động ở mức ưu tiên thấp, chạy tách khỏi milk-ops.
- Mỗi bước ghi kết quả và một dấu "xong" vào thư mục của lần chạy. Khi chạy lại, bước đã xong được bỏ qua.
- Tiến trình ghi nhịp sống mỗi phút. Nếu milk-ops thấy nhịp ngừng quá 10 phút mà chặng chưa xong, nó khởi động lại chặng đó; tối đa hai lần, rồi ghi lỗi.
- Thư mục làm việc là `C:\Users\huyho\Datagent\training\CAM-S01-A\`, ngoài repo và ngoài OneDrive. Frame vẫn nằm ở `store_frames\CAM-S01-A\`.

**Giờ chạy:** bước nào dùng GPU chỉ chạy trong khung đêm, từ 22:00 tới 06:00. Gom frame và chia đoạn chạy giờ nào cũng được.

**Chặng 1** bắt đầu ngay khi điều kiện bật; các bước dùng GPU chờ tới khung đêm.
1. **Gom frame** các ngày mới, từ ngày cuối đã có trên HUYHOANG tới hết hôm qua (`harvest.py`, profile `milk`).
   - Manifest được gộp theo `capture_id`, không ghi đè.
   - `audit_ids` của mọi dòng được đọc lại mỗi lần, vì frame chấm điểm sinh ra mỗi giờ.
2. **Chia đoạn** từng ngày đã trọn, mỗi ngày đúng một lần rồi giữ nguyên.
   - Mã đoạn mang ngày, ví dụ `seg-20261130-007`, nên không đổi giữa các lần chạy và mã frame review không trùng nhau.
   - Đoạn nào chứa một keyframe của `truth.json` thì lấy chính frame đó làm keyframe, để đáp án vẽ tay vẫn dùng được.
   - Các ngày 22–29/11 được chia lại một lần theo cách mới. Chưa có frame review nào dùng mã cũ.
3. **Bỏ những ngày tủ ra khỏi vùng.**
   - Ngày nào có dưới 90% box Slide chắc chắn của bản live (độ tin ≥ 0,8, lấy từ bảng captures) nằm trong vùng Slide thì không đưa vào tự gán nhãn. Sổ ghi lại lý do.
   - Nếu không còn ngày nào dùng được, lần chạy dừng với lý do đó.
4. **Dựng kho ảnh màu** từ nhãn sạch (mục 5.4), chỉ phía train, không có ngày giữ riêng.
5. **Tự gán nhãn** các đoạn ban ngày phía train của những ngày chưa có đề xuất.
   - Nguồn A là weights Slide đang live; nguồn B là YOLOE với box mẫu của camera.
   - **Đề xuất của một ngày làm đúng một lần rồi giữ.** Đề xuất gồm lon, box, chỗ A và B thấy nó, và màu. Mỗi lần chạy chỉ tính lại quyết định, bằng CPU, với kho ảnh mới và các quyết định mới của người.
     - Nhờ vậy mã lon (`seg-…-tN`) không đổi, nên câu trả lời đến muộn trên frame review vẫn khớp đúng lon của nó.
     - Nếu một đêm không đủ cho các ngày mới, chặng 1 làm tiếp vào đêm sau.
   - Luật quyết định và luật dùng lại theo thiết kế auto-label (5.4, 5.4b), dùng lại trong cùng ngày.
   - Quyết định đem dùng lại chỉ lấy từ nhãn sạch.
6. **Cổng 1** (thiết kế auto-label 5.7) chạy lại ở mỗi lần.
   - Chạy trên các đoạn giữ riêng có đáp án vẽ tay, với kho ảnh và cách đặt của chính lần chạy này. Kho ảnh không được thấy phần giữ riêng.
   - Đủ năm ngưỡng như đã duyệt.
   - Trượt thì lần chạy dừng trước khi đẩy frame review, và dòng "Stopped" ghi số của cổng 1.
   - Lý do chạy lại: lần chạy này đổi kho ảnh (chỉ nhãn sạch), cách chia đoạn và vùng Slide, trong khi máy tự chấp nhận lon là đường duy nhất để một vị vào tập train mà không có người xem.
   - Giới hạn: đáp án chỉ phủ vùng cũ cộng các dòng lower, nên phần vùng mới nới ra chưa đo được bằng cổng 1.
7. **Hàng chờ và frame review.**
   - Tối đa 20 frame mỗi lần chạy; đoạn có nhiều lon chưa quyết nhất được ưu tiên.
   - Lon của các đoạn vượt quá số đó bị che xám, không hỏi.
   - Frame review lên trang Model theo thiết kế auto-label 5.5. Vì có nhãn mù, mọi box Slide trên đó hiện không tên, kể cả lon máy đã chấp nhận.

**Chặng 2** chạy vào đêm đầu tiên thoả cả ba điều kiện:
- (a) mọi frame review của lần chạy đã xong, hoặc đã tới 21:00 của ngày sau đêm đẩy frame;
- (b) ngày giữ riêng mới nhất của chu kỳ (mục 5.9) đã qua, và frame chấm điểm của nó đã chấm xong hoặc đã quá 48 giờ;
- (c) không có ứng viên nào đang chạy song song.

Các bước:
8. **Xuất quyết định** trên frame review (`auto_label_review export`).
9. **Viết nhãn** cho frame của mọi đoạn phía train từ 22/11 tới nay, cộng dồn qua các lần chạy: lon được chấp nhận hoặc đã được người quyết thì có box; chỗ chưa rõ bị che xám (mục 5.4).
10. **Dựng tập train Slide** (mục 5.6).
11. **Kiểm dữ liệu** (cuối mục 5.6).
12. **Train** (mục 5.7).
13. **Đo và áp cổng** (mục 5.8).
14. **Ghi kết quả** (mục 5.10) và sổ của lần chạy (mục 5.11).

### 5.4 Nhãn nào dạy gì

Áp cho nhóm hàng có các sản phẩm trông giống nhau; với Slide là 4 vị.
- Nguồn được dùng: frame dạy (TRN), frame review (REV), frame so sánh (CMP), đáp án vẽ tay phía train.
- Không bao giờ dùng: frame chấm điểm (AUD), frame của ngày hay cửa sổ giữ riêng.

| Câu trả lời trên một box | Dạy |
|---|---|
| Có `blind: true` (Right hoặc Wrong SKU chọn khi không thấy tên) | vị đã chọn |
| Wrong SKU không có `blind` (người chủ động sửa, trước khi có nhãn mù) | vị người sửa |
| Box "?" của frame review hay frame so sánh (không hiện gợi ý) | vị đã chọn |
| Right không có `blind`, trên box thuộc nhóm trông giống nhau (bấm theo gợi ý) | chỉ "có lon ở đây": che xám |
| Out of scope | che xám |
| Not our SKU | nền |
| Điểm lon sót, có vị hay "không thấy vị" (B1) | che xám quanh điểm, bán kính 40 px |
| Dòng đáp án vẽ tay biết vị / `unknown` hay `ignore` | vị / che xám |

- "Nhãn vị sạch", dùng để đếm cho điều kiện bật, là các dòng dạy vị trong bảng trên.
- Kho ảnh màu và các quyết định đem dùng lại chỉ nhận dòng dạy vị.
- Sản phẩm không có hàng giống (TH-00): mọi câu trả lời đều dạy, như hiện nay.

**Người gán có độ khớp thấp.** hoang quyết ngày 27/11; ruling 8 của phần 3 chuyển việc giữ nhãn sang phần 4.
- Phần 4 dựng chỗ lọc theo người gán, đọc ngưỡng độ khớp từ cấu hình. Khi chưa có ngưỡng thì không giữ nhãn nào.
- Ngưỡng do Claude đề xuất sau vài tuần có số độ khớp từ các phiếu kiểm của phần 3 (spec chung 5.4), và hoang duyệt. Phiếu kiểm chỉ bắt đầu từ bản deploy đêm 29/11, nên các lần chạy đầu chưa có ngưỡng.
- Khi đã có ngưỡng, nhãn vị của một người dưới ngưỡng trong tuần họ gán chỉ được dùng như "có lon ở đây" (che xám). Cho tới khi một người khác chấm cùng frame và chọn giống, nhãn đó:
  - không được đếm cho điều kiện bật;
  - không vào kho ảnh;
  - không thành quyết định đem dùng lại.
- Đường đưa frame cho người thứ hai chấm được xây khi bật ngưỡng, vì cần sửa backend và trang gán nhãn. Bây giờ chưa xây.

**Chấm lại mù các frame dạy cũ:** mọi frame dạy (TRN) và frame so sánh (CMP) đã xong mà câu trả lời trên box Slide không mang `blind`. Lúc 29/11 13:40 có 47 frame như vậy (45 TRN và 2 CMP); các frame đang chờ mà được gán trước khi nhãn mù lên live cũng thuộc diện này.
- Làm một lần, trước lần train đầu, khi hoang OK.
- Các frame đó được đặt về `pending`; câu trả lời cũ được chép sang trường `verdicts_before_blind_json`.
- Khi mở lại, box Slide không hiện tên và không hiện câu trả lời cũ (nhãn mù đã làm như vậy). Box TH và các điểm sót cũ vẫn hiện.
- Lưu lại thì câu trả lời mới mang `blind: true`.
- Ước tính khoảng 45 phút gán.

### 5.5 Frame review

- Mỗi đoạn tối đa một frame; mỗi lần chạy tối đa 20 frame. Thứ tự hàng chờ trên trang Model giữ như cũ: chấm điểm, dạy, rồi review.
- **Không điền sẵn "Right".** Với nhãn mù, lon máy đã chấp nhận cũng hiện không tên, nên người chọn vị cho mọi lon Slide trên frame review, và câu trả lời của người thắng quyết định của máy.
  - Đây là câu trả lời cho câu hỏi còn mở "frame REV mất chữ Right điền sẵn": giữ như vậy, vì một chữ Right điền sẵn chính là một lời gợi ý.
- Hết giờ chờ mà frame review chưa xong: lon chưa quyết của đoạn đó bị che xám, lon máy đã chấp nhận vẫn có nhãn, và lần train vẫn chạy.
- Frame review còn chờ khi lần chạy kết thúc thì vẫn nằm trên trang Model; câu trả lời đến sau vào lần chạy sau.

### 5.6 Tập train Slide

- **Vùng Slide được nới một lần trước lần chạy đầu,** để gồm cả tầng dưới.
  - Đo trên box chắc chắn của bản live và điểm lon sót của người trong các ngày 26–29/11.
  - Vùng mới ghi vào cấu hình camera; sổ của mỗi lần chạy ghi vùng đã dùng.
- **Ảnh thật:** frame có nhãn của mọi đoạn phía train (bước 9), cắt thành cửa sổ 1280 ở kích thước gốc như `dataset.py` của TH. Val chọn theo đoạn (10%), không theo frame.
  - Tập ảnh thật cộng dồn mọi ngày, không chỉ các ngày mới, để model đem ra train tiếp không quên các kiểu xếp cũ.
- **Không để lon nào làm nền.** Phần ảnh ngoài vùng Slide có thể có lon không ai gán (lon trên quầy, tủ dời chỗ).
  - Phần ngoài vùng (cộng một lề) chỉ được giữ nguyên khi đã kiểm là không có lon: bản live ở ngưỡng thấp và YOLOE đều không thấy gì.
  - Còn lại bị che xám.
- **Ảnh nền ban đêm,** khoảng 10–20% số cửa sổ thật, để model không vẽ box trên nền xi măng dưới đèn xe máy.
  - Lấy từ frame lúc tủ đã cất, khi bản live vẽ dưới 3 box chắc chắn và YOLOE không thấy lon nào trong vùng.
  - Box của bản live lấy từ bảng captures, không lấy từ `ai_boxes_json` của frame gộp.
- **Ảnh tổng hợp.**
  - Phần train của `dataset_v2` và `dataset_v3`, chép một lần từ máy Long sang HUYHOANG (khoảng 5 GB).
  - Phần val của `dataset_v3` dùng làm val phụ.
  - Nếu không chép được thì train chỉ bằng ảnh thật, và sổ ghi lại.
- **Thứ tự lớp** lấy từ weights đem ra train tiếp (`model.names`), không lấy từ file cấu hình camera.
- **Kiểm dữ liệu trước khi train.** Dừng, và ghi lý do trên dòng "Stopped", khi:
  - có frame AUD hay frame giữ riêng trong tập;
  - một lớp của nhóm hàng có 0 box;
  - số box của một lớp ít hơn một nửa so với lần chạy trước. Vì tập cộng dồn, luật này chỉ bật khi chuỗi có lỗi, không bật khi tiệm bày ít một vị;
  - S2 (mục 5.8) có dưới 100 lon biết vị. Luật này chỉ tính trên S2: S1 lúc nào cũng có 126 lon, nên nếu tính gộp thì luật không bao giờ bật, và một lần chạy có thể qua cổng mà không đo được kiểu xếp nào từ 26/11.

### 5.7 Train

- Train tiếp từ weights Slide đang live; lần đầu là v3.
- Ảnh 1280; `hsv_h = 0`, `hsv_s = 0`. Độ sáng, co giãn và ghép mosaic để mặc định. Seed cố định.
- Tối đa 4 giờ (tham số `time`), và phải xong trước 05:30.
- **VRAM:** tiến trình bị giới hạn khoảng 16 GB (`torch.cuda.set_per_process_memory_fraction`); batch chọn cho vừa giới hạn đó. Ưu tiên CPU là Idle.
- Trước khi train, nếu GPU còn trống dưới 18 GB (người dùng máy đang chạy chương trình nặng) thì chờ sang đêm sau, và sổ ghi lại.
- Chạy trong môi trường `.venv` của worker: chỉ dùng, không cài gì thêm.

### 5.8 Đo và cổng

**Ba tập đo.** Cả bản live và bản mới chạy qua cùng đường đếm (sữa và Slide gộp như worker gộp), trên cùng các frame.
- **S1:** 10 keyframe giữ riêng của `truth.json`.
  - Dòng face, lid, partial, lower là lon.
  - Dòng `ignore` không tính là lon, và box nằm trên đó cũng không tính là box thừa.
- **S2:** frame chấm điểm (AUD) và frame dạy (TRN) của mọi ngày giữ riêng đã rút tới nay (mục 5.9, cộng dồn), đã chấm bằng nhãn mù. Đơn vị gồm:
  - box đã chấm: Right hay Wrong SKU là lon có vị nếu câu trả lời sạch; Right không mù là lon không rõ vị; Out of scope thì bỏ qua; Not our SKU không phải lon;
  - điểm sót: là lon; biết vị nếu điểm có ghi vị.
- **S3:** frame ban đêm của các ngày giữ riêng, chọn như ảnh nền ban đêm.

**So khớp:**
- Một box của model khớp một lon còn trống khi tâm box nằm trong box của lon (S1, box đã chấm của S2), hoặc khi điểm sót nằm trong box của model.
- Box chắc hơn được khớp trước, một đổi một. Hoà thì lấy lon có tâm gần nhất (luật của `evaluate.match`).

**Số đo**, cho từng bản, từng tập, và gộp S1 với S2:
- **Tìm thấy:** lon được khớp / tổng lon.
- **Đúng vị:** trong các lon được khớp và biết vị, tỉ lệ gọi đúng vị.
- **Đúng vị từng vị:** như trên, chỉ cho vị có ít nhất 20 lon biết vị.
- **Box thừa mỗi frame** (chỉ S1): box có tâm trong vùng Slide cũ `880,120,1520,720`, không khớp lon nào và không nằm trên dòng `ignore`. Dùng vùng cũ vì đáp án S1 chỉ vẽ trong vùng đó (cộng các dòng lower), nên một lon thật ở ngoài không bị tính là box thừa.
- **Box ban đêm** (S3): số box Slide có tên trên 100 frame.
- **TH:** số của cổng TH (`evaluate.py`) trên cửa sổ giữ riêng 25/11, cho đường đếm có Slide mới.

**Cổng** (hoang chọn C):

| | Lần đầu: Slide đang live là v3 | Các lần sau: Slide đang live đã train bằng ảnh thật |
|---|---|---|
| Tìm thấy (gộp) | ≥ live | ≥ live − 2 điểm |
| Đúng vị (gộp) | ≥ live + 10 điểm | ≥ live − 2 điểm |
| Đúng vị từng vị (vị có ≥ 20 lon) | không vị nào thấp hơn live quá 5 điểm | như bên trái |
| Box thừa (S1) | ≤ 0,3 mỗi frame | như bên trái |
| Box ban đêm (S3) | ≤ live + 1 trên 100 frame | như bên trái |
| TH | vẫn qua cổng TH | như bên trái |

- **"Lần đầu"** kéo dài chừng nào Slide đang live còn là v3: lần đầu trượt thì lần sau vẫn phải đạt mức +10.
- Kết luận "tốt hơn" không do cổng này nói. Việc đó thuộc về chạy song song và người chấm (cửa phần 1).
- Điều kiện "vị có từ 20 lon" là của Claude: S1 chỉ có 5 lon Hot, nên lệch một lon là lệch 20 điểm.

### 5.9 Ngày giữ riêng mỗi chu kỳ

- **Rút ngày:** đầu mỗi chu kỳ (lúc phần này bật lần đầu, rồi ngay sau mỗi lần train kết thúc), máy rút ngẫu nhiên một ngày trong 3 ngày tới, với seed được ghi lại.
  - Rút trong 3 ngày để ngày đó đã qua và đã được chấm trước lần train sớm nhất có thể.
- **Danh sách** ngày giữ riêng ghi vào `training\CAM-S01-A\holdout_days.json` trên HUYHOANG, chỉ thêm, không bao giờ xoá. `segments.holdout()` đọc danh sách này cùng hai cửa sổ cũ.
- **Frame của ngày đó** không bao giờ vào tập train, kho ảnh, hay nguồn quyết định đem dùng lại.
  - Frame dạy của ngày đó vẫn được sinh ra và người vẫn gán như thường, vì ingest không biết ngày nào bị giữ riêng.
  - Câu trả lời trên các frame đó là đáp án cho S2.
- Ngày giữ riêng đầu tiên phải rơi vào sau khi nhãn mù lên live.

### 5.10 Kết quả

**Qua cổng:**
- Tạo thư mục `releases\<id>\`, chứa `release.json` và weights `slide.pt` chép vào cùng thư mục.
- **Id:** lấy từ id bản live, thay phần `+slide-…`. Lần đầu là `long-store-v1-det+slide-v4real-<YYYYMMDD>`, các lần sau là `v5real`, …; nếu trùng thì thêm `-2`.
- **Nội dung `release.json`:**
  - `kind: "detector"`, `parent` là bản live;
  - `env` của bản live, với `MILK_SLIDE_WEIGHTS` trỏ vào `slide.pt` mới;
  - tiêu chí mặc định (3 ngày, 30 frame);
  - thêm `label_frames`, `labellers`, `training_run`, `quick_numbers`.
- **milk-ops đăng ký bản mới** và chép `label_frames`, `labellers`, `training_run`, `quick_numbers` vào dòng của nó (một chỗ sửa nhỏ ở `_do_register`).
  - Trang Model ghi "Trained with N labelled frames from M people".
  - Rồi milk-ops cho nó chạy song song như mọi ứng viên khác.

**Trượt cổng:**
- Không tạo thư mục release; weights giữ trong thư mục của lần chạy.
- Ghi một dòng vào bảng model-versions gồm `status: "stopped"`, `kind: "detector"`, `parent`, `created_at`, `training_run`, `quick_numbers`.
- `stopped_reason` là một dòng có số, ví dụ "Training 20261203: flavour 74% vs live 71%, needs 81%; found 92% vs 86%".

**Lỗi:** ghi một dòng `status: "stopped"` với lý do "Training <run> stopped at <bước>: <lỗi ngắn>", rồi theo luật chờ ở mục 5.2.

**Cách đếm:**
- `label_frames` là số frame người gán (TRN, REV, CMP) có ít nhất một câu trả lời đã vào nhãn hay vùng che của lần train.
- `labellers` là số người khác nhau đã gán các frame đó.

### 5.11 Sổ của mỗi lần chạy

File `training\CAM-S01-A\runs\<run id>\run.json` ghi:
- id, nhóm hàng, điều kiện đã bật, giờ bắt đầu và kết thúc từng bước, commit của code;
- dữ liệu vào:
  - các ngày, số đoạn, id các frame có nhãn, id các audit đã dùng theo loại;
  - nhãn theo lớp và theo nguồn, số vùng che;
  - frame review đã đẩy, đã chấm, và giờ chốt;
  - số ảnh tổng hợp, vùng Slide đã dùng, các ngày bị bỏ vì tủ ra khỏi vùng;
- cách train và số epoch đã chạy;
- số đo S1, S2, S3 của cả hai bản; cổng đã áp (lần đầu hay lần sau); kết quả;
- kết quả cuối: id bản mới, hoặc lý do dừng.

### 5.12 milk-ops

- **Phần giữ cửa không đổi,** trừ việc chép thêm trường ở `_do_register`. Yêu cầu của website (Put live, Roll back, Discard) luôn được làm trước việc train.
- **Bước mới trong `ops.decide.next_steps`,** vẫn là hàm thuần có test:
  - bắt đầu một lần chạy;
  - gọi chặng 2;
  - khởi động lại một chặng đã ngừng;
  - ghi dòng kết quả khi lần chạy trượt hoặc lỗi.
- Việc train không bao giờ sửa `live.json` hay khởi động lại worker.
- Trạng thái của lần chạy nằm trong thư mục của nó. milk-ops chép một bản tóm tắt (bước đang ở, đang chờ gì, chờ tới giờ nào) vào trường `training` của dòng `#state`, để lát 2 hiện được.
- **Ghi `fed_back_to_model` (spec chung 5.4).** Khi một bản do vòng chậm train được Put live, milk-ops ghi `fed_back_to_model = true` và id bản đó vào các lần sửa trong bảng corrections mà frame của chúng đã được dùng trong lần train.
  - Phải kiểm trước profile `milk` có quyền ghi bảng corrections không. Nếu không có, việc này chuyển sang lát 2 và do backend làm.

### 5.13 Lát 2: "Train now" và dòng tiến độ (cần deploy)

- **Backend:**
  - thêm hành động `train` vào `model_versions.ACTIONS`, chỉ team_admin được gọi;
  - không cho gọi khi một lần train đang chạy hay một ứng viên đang chạy song song, kèm câu nói lý do;
  - milk-ops trả lời trong vòng 30 phút: "sẽ bắt đầu lúc 22:00" hoặc lý do không được.
- **Website**, trong khối "Model versions":
  - nút "Train now", chỉ team_admin thấy;
  - một dòng tiến độ gồm: lần train gần nhất và kết quả; lần đang chạy và nó đang chờ gì (ví dụ "waiting for 6 review frames until 21:00"); lần theo lịch kế tiếp; số nhãn vị sạch mới so với ngưỡng (ví dụ "120 / 300").
- **Lên live:** website trước, backend sau, chỉ khi hoang OK.

### 5.14 Lần chạy đầu tiên

- **Sớm nhất:** điều kiện bật khi đủ 300 nhãn sạch, tức ngay sau khi 47 frame cũ được chấm lại mù, hoặc sau vài ngày có nhãn mù. **Muộn nhất:** 05/12, theo lịch.
- Chặng 2 chờ ngày giữ riêng đầu tiên (một ngày trong khoảng 30/11–02/12) đã qua và đã được chấm.
- Cổng lần đầu đòi đúng vị cao hơn v3 ít nhất 10 điểm. Lần đo 25/11 cho v3 khoảng 71% đúng vị trên 121 lon tầng trên của S1.
  - Trượt: trang Model ghi số, và lần sau chạy khi đủ nhãn mới.
  - Qua: bản đó chạy song song ít nhất 3 ngày và cần 30 frame được chấm trước khi team_admin có thể Put live.

### 5.15 Cài lên HUYHOANG (lát 1)

- Cập nhật bản clone của repo bằng git bundle như các lần trước, rồi khởi động lại `milk-ops`. Worker không cần khởi động lại.
- Cài boto3 vào `.venv-label` nếu chưa có (thư viện Python thuần, không có DLL).
- Chép `dataset_v2` và `dataset_v3` từ máy Long.
- Cập nhật `TRAINING.md` trên HUYHOANG: vòng chậm hoạt động thế nào, cách tắt (một cờ trong cấu hình), cách chạy tay một chặng khi cần.
- Mỗi bước trên cần hoang OK, như mọi thay đổi trên live.

## 6. Những điều hoang đã quyết, và những điều Claude tự quyết

**hoang quyết:**
- Ngày 27/11 (bản chung): cách A với hai vòng; bản mới chạy song song rồi một người duyệt; máy chạy việc dùng profile `milk`.
- Ngày 29/11: không xếp việc theo buổi demo; cổng C; cách xây 1.

**Claude tự quyết** (hoang đổi được):
- Lần này chỉ làm Slide.
- **Điều kiện bật:**
  - 14 ngày, tính từ lần chạy trước đã tới chặng 2; lần đầu tính từ ngày của file v3, nên là 05/12;
  - 300 nhãn vị sạch;
  - xét mỗi 30 phút.
  - KPI tụt và sản phẩm mới để sau.
- Không train khi có ứng viên đang chạy song song hay đang chờ.
- **GPU:**
  - chỉ dùng ban đêm, 22:00–06:00;
  - train tối đa 4 giờ và xong trước 05:30;
  - VRAM khoảng 16 GB; GPU còn trống dưới 18 GB thì chờ đêm sau.
- Luật nhãn sạch (mục 5.4) và việc chấm lại mù 47 frame cũ.
- **Frame review:** tối đa 20 mỗi lần chạy; giờ chốt 21:00 ngày sau; giữ nhãn mù trên frame review.
- **Ngày giữ riêng:** rút trong 3 ngày đầu chu kỳ; S2 lấy cả frame chấm điểm lẫn frame dạy của ngày đó.
- **Cổng:**
  - "lần đầu" kéo dài chừng nào Slide live còn là v3;
  - luật từng vị chỉ áp cho vị có ít nhất 20 lon;
  - cổng các lần sau cho lệch 2 điểm.
- Mã đoạn mang ngày; ngày đã chia xong thì không chia lại.
- Nới vùng Slide để gồm tầng dưới; ngày tủ ra khỏi vùng bị bỏ; phần ảnh ngoài vùng chưa kiểm là trống thì bị che xám.
- Bản trượt cổng không thành thư mục release, chỉ là một dòng "Stopped".
- Luật chờ sau khi lỗi.
- Ghi `fed_back_to_model` khi Put live.
- **Người gán có độ khớp thấp:** dựng sẵn chỗ lọc; chưa có ngưỡng thì không giữ nhãn nào; đường cho người thứ hai chấm được xây khi bật ngưỡng.
- **Tập ảnh thật cộng dồn mọi ngày.** Đề xuất của mỗi ngày làm một lần rồi giữ, quyết định tính lại ở mỗi lần chạy.
- **Cổng 1 chạy lại ở mỗi lần**, đủ năm ngưỡng; trượt thì dừng trước khi đẩy frame review.
- **S2 cộng dồn mọi ngày giữ riêng**; mức tối thiểu 100 lon biết vị chỉ tính trên S2.

## 7. Để người làm tự quyết

- Tên module, dạng file trạng thái và dấu "xong", và tiến trình chu kỳ gọi từng bước trong môi trường nào.
- Cách che phần ngoài vùng và lề rộng bao nhiêu; cách chọn ảnh nền ban đêm.
- Cách đo để nới vùng Slide, và lề của vùng mới.
- Tỉ lệ trộn ảnh tổng hợp, batch, số worker của bộ nạp ảnh, các augment ngoài hue và saturation.
- Cách tính seed khi rút ngày giữ riêng.
- Câu chữ của các dòng "Stopped".
- Cách viết test: pytest; moto cho AWS; giả lập tiến trình con và GPU.

## 8. Để sau

- Đưa TH vào vòng chậm khi có nhãn TH mới từ website.
- Kích hoạt khi KPI tụt; kích hoạt khi có sản phẩm mới (phần 5).
- Biến điểm lon sót thành box: dùng YOLOE quanh điểm. Ngày 28/11, với vùng đã nới, 57% điểm sót trên frame dạy khớp được với một box của YOLOE.
- Thêm keyframe mẫu cho YOLOE từ các lon người đã quyết, cho các kiểu xếp mới.
- Danh sách nhãn đáng ngờ sau mỗi lần train (spec chung 5.4).
- Đường đưa frame của người có độ khớp thấp cho người thứ hai chấm, khi đã có ngưỡng.
- Chấm lại mù các frame chấm điểm cũ, để số trên trang Model không nghiêng theo model.
- Hạn giữ frame trên ổ đĩa HUYHOANG.
- Một bảng riêng cho các lần train, nếu các dòng "Stopped" làm lịch sử phiên bản trở nên rối.
