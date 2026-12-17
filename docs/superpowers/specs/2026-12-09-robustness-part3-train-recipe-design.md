# Độ bền khi tiệm thay đổi, phần 3: công thức train — thiết kế

- Ngày 09/12/2026. Người yêu cầu: hoang (*"làm tiếp phần 3 trong lúc chờ train"*). Như phần 1 và 2, không qua vòng duyệt bản thiết kế (*"thực hiện hướng A và triển khai buil luôn"*); mọi lựa chọn ngoài các câu của hoang là của người viết, liệt kê ở mục 8 để hoang sửa.
- hoang, 09/12 khoảng 21:45: *"tôi thấy đổi seed như vậy có vẻ không có lợi gì nhiều, tôi thấy nên train thẳng luôn để có kết quả model tốt nhất rồi deploy"*. Vì vậy phần 3 nhắm tới một model đưa lên live được, mỗi công thức train một lần; không còn "ít nhất 3 seed" của bản thiết kế chung.
- Nhánh `feat/robustness-recipe`, tách từ `main` be1dedb (đã có phần 1 và 2). Worktree `C:\Users\huyho\milk_wt\robust-recipe`.
- Bản thiết kế chung: `2026-12-09-robustness-data-first-design.md` (mục 2 nêu phần 3 bằng một dòng). Bản này là thiết kế chi tiết của phần 3 và thay dòng đó ở những chỗ số đo bên dưới bác nó.
- Liên quan: phần 2 `2026-12-09-robustness-part2-label-loop-design.md` (nhãn v2, lần train V5 đang chạy đêm 09/12).
- Đã qua một lượt đọc soát của một agent đóng vai người xây (09/12, 22:20). Ba chỗ sửa theo lượt đó: luật đóng sạp thêm điều kiện `display_visible` và có số đo kèm cỡ mẫu (mục 1, 5.1); phép đổi ánh sáng không còn làm lệch hue (mục 5.2); khoá của vòng tách khỏi khoá `night` (mục 5.4).

## 1. Vì sao làm

**Thứ đang chặn việc đưa model mới lên live.** Ngày 08/12 vòng vận hành tự dừng v4real vì box ban đêm nhiều hơn bản live 17,5 trên 100 khung. Trên 136 khung trống của bộ đo, v4real vẽ 62 box trên 61 khung, gần hết ở mép trên khung (thùng lạnh đỏ góc trên trái, hũ nắp cam bị cắt ở mép trên). Lý do đọc được từ code:

- Worker chạy model trên **cả khung** 2560×1440 (`slide_adapter`, `imgsz` 2560).
- Mỗi ảnh thật của tập train là **một cửa sổ 1280 ở cùng một chỗ**, mọi thứ ngoài vùng kệ (nới 40 px) tô xám (`slide_dataset.build`), trừ box đem dạy (từ 17/12/2026). Khung đêm trống cũng bị cắt và tô xám y như vậy. Model chưa từng thấy thùng lạnh, hũ, bàn, nền nhà trong ảnh thật.

**Dòng "cửa sổ ngẫu nhiên trên toàn khung" của bản thiết kế chung không dùng được cho khung ban ngày.** Số đo và ảnh ngày 09/12 trên 2.096 khung của tập nhãn v2 (22/11–01/12):

- Lon Slide thật đứng ngoài vùng gán nhãn `818,113,1520,720` ngay trong các ngày train: trưa 27/11 một thùng khoảng 15 lon (nắp hướng lên) trên bàn sạp và một thùng dưới đất; tối 08/12 một thùng hàng dưới đất; chiều 26/11 kệ đứng sát mép trái khung; ngày 28/11 kệ ở bên trái.
- Bản đọc live (v3) chỉ thấy 1–4 trong khoảng 20 lon của thùng ngày 27/11. Bỏ tô xám thì các lon còn lại bị dạy thành nền; che từng box mà model thấy thì vẫn sót phần lớn.
- Bộ gán nhãn chỉ nhìn trong vùng. Muốn dùng cả khung ban ngày thì bộ gán nhãn phải nhìn cả khung trước; đó là việc của vòng nhãn, không phải của bước dựng ảnh (mục 4, hướng D).

**Khung đêm đã đóng sạp thì dùng cả khung được.** Số đo ngày 09/12 trên `manifest.jsonl` của camera (17 ngày 22/11–08/12, 25.784 khung, bản đọc live):

- Camera chỉ có khung từ 05:50 đến khoảng 23:05 (hub tắt ở giữa). Trong 22:00–06:00 vì vậy chỉ có hai quãng: 22:00–23:05 và 05:50–06:00.
- Từ 24/11 (15 đêm): 1.032 khung trong 22:00–23:05 và 72 khung trong 05:50–06:00. Không khung nào được worker ghi là "kệ trong khung" (`display_visible`), không khung nào có từ 3 box dáng lon trong vùng kệ.
- Buổi tối, khung cuối cùng còn từ 3 box dáng lon trong vùng: muộn nhất 21:10 (ngày 01/12), các ngày khác 20:25–21:00. Buổi sáng, khung đầu tiên: sớm nhất 06:15. Khung giờ 22:00–06:00 cách hai mốc đó 50 phút và 15 phút.
- Bộ đo (nhãn người và agent): 80 khung ở giờ 22 (05/12, 06/12, 08/12) và 60 khung ở giờ 21, không khung nào có lon. Giờ 06 thì 12 trên 16 khung đã có lon.
- **Hai ngày 22/11 và 23/11 là ngoại lệ:** 1.412 khung trong khung giờ đêm đều được ghi `display_visible = true` mà bản đọc không có box Slide nào (hai ngày dựng thử, kệ còn bày ban đêm). Luật chỉ theo giờ và box sẽ coi chúng là "đã đóng sạp". Vì vậy luật ở mục 5.1 đòi thêm `display_visible = false`.
- Bản đọc live vẽ box trên khung đêm, nhưng đó là đốm sáng trên nền: 157 trên 165 box ngoài vùng ở khung đêm của tập v2 có chiều cao dưới nửa chiều rộng, trong khi 98,3% box trong vùng ở khung có kệ (lon thật) có chiều cao từ nửa chiều rộng trở lên. Từ 24/11, 90 trên 1.104 khung đêm có một box "dáng lon" (cao 0,5–0,65 lần rộng, vị trí đổi theo từng khung: ánh đèn, vệt phản chiếu); luật loại cả các khung này cho chắc.

Giới hạn của số đo: chưa có khung nào trong 23:05–05:50; "không có lon" ở đây dựa trên bản đọc live và 140 khung có nhãn, không phải trên việc người nhìn từng khung. Với R1, controller nhìn **mọi** cửa sổ cả khung trước khi train (mục 5.6).

**Ánh sáng.** Lúc train, ánh sáng chỉ được đổi bằng `hsv_v` (nhân độ sáng 0,6–1,4). Trên bản sao làm hỏng của bộ đo (160 khung, 374 lon), ở mức mạnh nhất: làm tối v3 0,735 → 0,503 và v4real 0,869 → 0,765; ngả lạnh 0,559 và 0,829. Bóng thật của tiệm là lát cắt tệ nhất của bộ đo (27 lon, 1 ngày: v3 0/27, v4real 9/27).

## 2. Mục tiêu, ngoài phạm vi

**Mục tiêu.**

1. Bước dựng tập train đưa được khung đêm đã đóng sạp vào dưới dạng **cả khung, không tô xám**, để model học rằng thùng lạnh, hũ, bàn, nền là nền.
2. Bước dựng tập train viết thêm **bản sao đổi ánh sáng** của khung có nhãn: tối đi kèm nhiễu, hoặc bẹt tương phản; hue và độ bão hoà giữ nguyên.
3. `slide_train` có tuỳ chọn `--seed`.
4. Vòng vận hành bật được hai thứ trên bằng khoá cấu hình, mặc định không có khoá thì mọi thứ như hôm nay.
5. Dựng tập "v3" (nhãn v2 cộng hai thay đổi trên) và train một đêm (gọi là R1), chấm trên bộ đo, so với V5 và v4real.

**Ngoài phạm vi của phần 3.**

- Cửa sổ trên toàn khung cho khung ban ngày (số đo ở mục 1).
- Dán lon thật và vật che thật: nhãn chỉ có box, không có mặt nạ, nên miếng dán là hình chữ nhật mang theo nền cũ; chưa có số đo nào bảo nó giúp, và nó dễ dạy model bám vào đường viền miếng dán. Để lại.
- Gán nhãn ngày kệ dời (28/11, 08/12): cần bộ gán nhãn nhìn ngoài vùng cố định (hướng D).
- Cài gói `albumentations`; đổi kiến trúc; dựng thêm ảnh 3D.
- Bật khoá trên vòng đang chạy; đưa model nào lên live. Đó là quyết định của hoang (mục 7).

**Điều làm hỏng việc dù code chạy đúng.** Một lon thật bị dạy thành nền; khung của bộ đo lọt vào tập train; một phép biến đổi làm đổi hue; lệnh hiện có đổi hành vi khi không truyền tuỳ chọn mới; một bước cần agent hay LLM; một lệnh của phần 3 ghi vào thư mục của vòng.

## 3. Ràng buộc

Như bản thiết kế chung (mục 3) và phần 2 (mục 3), thêm:

- Mọi lệnh hiện có cho ra đúng kết quả cũ khi không truyền tuỳ chọn mới; mọi khoá cấu hình mới mặc định là không có.
- Việc vận hành chạy trong `C:\Users\huyho\Datagent\_robust_bench\recipe_p3\` trên HUYHOANG; thư mục của vòng chỉ đọc. Không chạy việc GPU nào khi lần train V5 còn chạy.
- Hai họ `jpeg` và `shadow` của bộ đo không bao giờ được dùng lúc train (`bench_corrupt.HELD_OUT`).
- Lúc train không đổi hue, không đổi độ bão hoà (màu là vị).
- Không sửa `slide_gate.py`, `auto_label.decide`, `backend/`, `frontend/`, `server/`.
- Không thêm gói mới: chỉ numpy và OpenCV.

## 4. Các hướng đã cân nhắc

- **A. Khung đêm đã đóng sạp dùng cả khung, cộng bản sao đổi ánh sáng, làm lúc dựng tập** (chọn). Chạm đúng thứ đang chặn việc lên live, không có đường nào để lon thật thành nền, không cần gói mới, đo được ngay trên 136 khung trống của bộ đo.
- **B. Cửa sổ ngẫu nhiên trên toàn khung cho mọi khung, bỏ tô xám** (dòng của bản thiết kế chung). Dạy lon thật ngoài vùng thành nền (mục 1). Không làm.
- **C. Như B, nhưng tô xám các box mà bản đọc live hoặc một model thấy ngoài vùng.** Bản đọc chỉ thấy 1–4 trên khoảng 20 lon của thùng ngày 27/11; phần còn lại vẫn thành nền. Không làm.
- **D. Cho bộ gán nhãn nhìn cả khung** (lon đã xác nhận thành nhãn, thứ giống lon chưa xác nhận thành vùng xám, phần còn lại là nền). Đây là đường đúng để dùng cả khung ban ngày và ngày kệ dời, nhưng nó đổi phạm vi của vòng nhãn và hàng chờ duyệt; cần bản thiết kế riêng và một phép thử đo phần khung bị tô xám. Đề xuất làm kế tiếp (mục 7).
- **E. Đổi ánh sáng lúc train bằng `augmentations` của Ultralytics.** Cần cài `albumentations`; bộ mặc định của nó có `ToGray` và `CLAHE`; thứ tự kênh màu chưa kiểm. Không làm; làm lúc dựng tập bằng numpy.

## 5. Thiết kế

### 5.1 Khung đêm đã đóng sạp, cả khung (`build --negative-windows whole`)

Tuỳ chọn mới của `slide_dataset build`:

- `--negative-windows region|whole` (mặc định `region`: như hôm nay).
- `--night HH:MM,HH:MM` (bắt buộc khi chọn `whole`): khung giờ đêm, giờ ICT, có thể vắt qua nửa đêm; khung thuộc khung giờ khi giờ chụp `t` thoả `đầu ≤ t` hoặc `t < cuối` (trường hợp vắt qua nửa đêm), hoặc `đầu ≤ t < cuối`.

Một khung âm (lấy từ `--negatives-dir`, đã qua các phép lọc hiện có: khung chấm điểm, bộ đo, phần giữ riêng) là **khung đóng sạp** khi cả ba điều sau đúng; thiếu một điều, hoặc không đọc được dữ liệu để xét, thì nó được viết như hôm nay:

1. Giờ chụp của nó (theo `manifest.jsonl`) nằm trong `--night`.
2. Dòng của nó trong `manifest.jsonl` có `display_visible` đúng bằng `false`: chính worker đã ghi "kệ không trong khung". Thiếu khoá, `true` hay `null` đều không đạt. (Đây cũng là điều kiện mà bước chọn khung âm của vòng, `night_negatives`, đang dùng.)
3. Bản đọc của nó trong `manifest.jsonl` không có box Slide nào **có dáng lon**: box có `sku_id` không rỗng, không bắt đầu bằng `TMP-MLK`, và chiều cao ≥ 0,5 lần chiều rộng, ở bất cứ đâu trong khung. Bản đọc chỉ giữ box mà worker giữ (độ tin từ 0,25 theo mặc định của `slide_adapter`), nên "mọi độ tin" nghĩa là từ ngưỡng đó. Chỉ cần **một** box dáng lon là khung bị loại, nên một thùng 20 lon mà bản đọc thấy 1 lon vẫn bị loại. Dòng manifest không có khoá `boxes` coi như không có box; box không đọc được coi như có dáng lon.

Khung đóng sạp được viết thành **ba cửa sổ 1280, không tô xám**. Với khung rộng `W`, cao `H`: hai cửa sổ trên ở `(0, 0)` và `(W − 1280, 0)`, phủ hết nửa trên của khung (nơi có thùng lạnh và hũ, chỗ v4real vẽ 59 trên 62 box sai); và một cửa sổ dưới ở `(0, H − 1280)` nếu `zlib.crc32` của mã khung là số chẵn, ở `(W − 1280, H − 1280)` nếu lẻ, để dải dưới cùng của khung cũng được thấy lần lượt bên trái, bên phải. Mỗi toạ độ không nhỏ hơn 0; cửa sổ trùng nhau chỉ viết một lần. Mỗi cửa sổ có tệp nhãn rỗng. Tên tệp theo luật hiện có `real_<mã khung>_<x0>_<y0>`.

Khung âm không phải khung đóng sạp được viết như hôm nay: một cửa sổ quanh vùng, tô xám bên ngoài.

Khung có nhãn không đổi gì: một cửa sổ quanh vùng, tô xám bên ngoài.

Đếm và ghi lại:

- `counts.real_train_negative` vẫn đếm **khung** (không đếm cửa sổ), nên số ảnh synthetic lấy vào không đổi.
- Thêm `counts.negative_whole_frames` (số khung đóng sạp) và `counts.negative_whole_windows` (số cửa sổ viết từ chúng); chỉ có mặt khi chọn `whole`.
- `README.json` thêm `negative_windows` (`"whole"`), `night` và `closed_stall_frames` (danh sách mã khung đã viết cả khung, để người kiểm lại được từng khung) khi chọn `whole`. `frames` vẫn liệt kê mỗi khung một lần.

Lý do của từng luật: khung giờ đêm loại khung ban ngày không có kệ trong vùng (chiều 26/11 kệ đứng ở mép trái, ngày 28/11 kệ dời), nơi lon thật còn trong khung; `display_visible = false` loại các đêm kệ còn bày (22/11, 23/11); luật dáng lon loại khung đêm mà bản đọc thấy thứ giống lon, và giữ lại các khung có đốm sáng dẹt, là thứ model cần học là nền.

### 5.2 Bản sao đổi ánh sáng (`build --light SHARE`)

**Luật "màu là vị" thắng công thức.** Vị của lon đọc bằng màu, nên lúc train không được đổi hue hay độ bão hoà (`slide_train` đặt `hsv_h = 0`, `hsv_s = 0`, có test giữ). Bản đầu của mục này dùng công thức của bộ đo (gamma từng kênh, nhân kênh đỏ và xanh, kéo tương phản từng kênh); người đọc soát tính ra chúng làm lệch hue: gamma 2,6 từng kênh đưa màu cam từ 25° về 10,5° (cam thành đỏ), ngả màu ±0,12 lệch 7–18° trên vàng và hồng, tương phản 0,55 làm mất khoảng một phần ba độ bão hoà. Vì vậy mọi phép ở đây chỉ **nhân ba kênh của một điểm ảnh với cùng một hệ số** (hue và độ bão hoà HSV giữ nguyên), và phép ngả ấm/lạnh bị bỏ.

Module mới `training/store_view/train_light.py`, thuần numpy:

- `KINDS = ("dark", "flat")`.
- `choose(capture_id, share) -> dict | None`: quyết định theo mã khung, không theo thứ tự chạy, để dựng lại cho ra đúng tập cũ. Lấy một bộ sinh số ngẫu nhiên có hạt giống là `zlib.crc32` của `"light:" + mã khung`. Số đầu tiên `u` trong [0, 1): nếu `u ≥ share` thì trả `None`. Ngược lại chọn loại theo số thứ hai: `dark` với xác suất 0,7, `flat` 0,3, rồi rút tham số:
  - `dark`: `gamma` đều trong [1,4; 2,6], `noise` (độ lệch chuẩn, thang 0–255) đều trong [3; 10], `seed` nguyên cho nhiễu.
  - `flat`: `contrast` đều trong [0,55; 0,80].
  Kết quả là `{"kind": ..., <tham số>}`.
- `apply(image, spec) -> image`: ảnh BGR uint8 cùng cỡ. Gọi `V` là kênh lớn nhất của mỗi điểm ảnh (độ sáng HSV, thang 0–255).
  - `dark`: `V' = 255 × (V / 255) ^ gamma`, nhân ba kênh với `V' / V`; rồi cộng **cùng một** giá trị nhiễu Gauss cho cả ba kênh của điểm ảnh, giá trị này bị chặn để không kênh nào ra khỏi 0–255 (cộng đều ba kênh thì hue không đổi).
  - `flat`: `V' = m + contrast × (V − m)` với `m` là trung bình `V` của cả ảnh, nhân ba kênh với `V' / V`.
  - Điểm ảnh đen (`V = 0`) nhận giá trị xám `V'`. Kết quả làm tròn về số nguyên 0–255.
  - Loại không có trong `KINDS` làm hàm báo lỗi.

Khác với `hsv_v` của Ultralytics (nhân độ sáng 0,6–1,4, tuyến tính): `dark` ép vùng trung bình xuống mạnh hơn nhiều (độ sáng 0,5 còn 0,38–0,16) và có nhiễu; `flat` nén dải sáng.

`build --light SHARE` (số trong [0, 1], mặc định 0: không viết gì): với mỗi **khung có nhãn của phần train**, sau khi viết cửa sổ gốc, nếu `choose` trả một đặc tả thì viết thêm một bản sao của đúng cửa sổ đó đã qua `apply`, tên `real_<mã khung>_<x0>_<y0>~<loại>.jpg`, tệp nhãn y như của cửa sổ gốc. Không áp cho phần `val`, khung âm, ảnh synthetic.

Đếm và ghi lại: `counts.real_train_light` và `counts.light_<loại>`; box của bản sao **không** cộng vào `boxes_per_class` (đó vẫn là số box thật khác nhau, phép kiểm "dưới một nửa lần trước" dựa vào nó); `README.json` thêm `light` (`share` và các khoảng tham số). `counts.real_train_labelled` vẫn đếm khung, nên số ảnh synthetic không đổi.

Phần xám trong ảnh (vùng ngoài kệ, lon chờ duyệt) cũng đi qua phép biến đổi; nó vẫn là mảng phẳng không có gì để học, nên không xử lý riêng.

### 5.3 Hạt giống của lần train (`slide_train --seed`)

`slide_train --seed N` (số nguyên, mặc định 0): truyền cho `train_run`; `train.json` ghi thêm `seed`. Không truyền thì lần train y như hôm nay (hạt giống 0).

### 5.4 Khoá cấu hình của vòng

Trong mục `training` của tệp cấu hình camera:

- `closed_stall_hours: ["22:00", "06:00"]`: bước `dataset` của vòng truyền `--negative-windows whole --night 22:00,06:00`. Đây là khoá riêng, **không** dùng lại khoá `night` đã có: `night` là khung giờ vòng được dùng GPU, ai đó nới nó để xếp lịch thì "sạp đã đóng" sẽ nới theo mà không ai hay.
- `light_share: <số>`: bước `dataset` truyền `--light <số>`.

Không có khoá thì bước `dataset` không truyền gì thêm. `closed_stall_hours` không phải hai giờ `HH:MM` khác nhau, hoặc `light_share` ngoài [0, 1], làm lệnh `build` dừng với lỗi tham số trước khi xoá gì; vòng ghi nhận đó là lỗi của bước như mọi lỗi khác.

### 5.5 Bộ đo

Không đổi gì. `README.json` của tập vẫn liệt kê `frames`, nên `bench_predict --train-frames README.json` và `build --bench` của phần 2 dùng nguyên.

### 5.6 Việc vận hành (controller làm)

Trong `_robust_bench\recipe_p3\`:

- **V1.** Dựng tập v3: đúng các đầu vào của tập v2 (`labels_p2\v2\labels`, `labels_p2\v2\negatives`, cùng tệp đoạn, cùng thư mục khung, cùng ba bộ synthetic, `--bench bench.json`), thêm `--negative-windows whole --night 21:30,06:00 --light 0.5`. So `counts` với tập v2: số khung có nhãn, số khung âm và số ảnh synthetic phải bằng nhau. Về giờ: 130 khung âm của tập v2 phần lớn chụp lúc 20–21 giờ (sạp vừa dọn); với 22:00 chỉ 47 khung đạt luật, với 21:30 là 64 (đếm trước từ manifest). 21:30 cách giờ dọn muộn nhất (21:10) 20 phút, và từ 21:20 bản đọc trông như lúc 22 giờ; riêng với R1 controller nhìn mọi cửa sổ trước khi train nên dùng 21:30. Trên vòng (không ai nhìn) thì giữ từ 22:00 (mục 7).
- **V2.** Tờ ảnh để người nhìn: **mọi** cửa sổ cả khung của khung đóng sạp (theo `closed_stall_frames`), và 24 bản sao đổi ánh sáng cạnh cửa sổ gốc. Controller xem hết các cửa sổ cả khung trước; thấy lon trong một cửa sổ thì dừng, không train.
- **V3 (một đêm GPU).** Train R1 trên tập v3 với đúng cài đặt của V5 (trọng số gốc `slide_synth\base_bbq150\slide.pt`, 4 giờ, batch 8, trần 16 GB, hạt giống 0), ra `recipe_p3\r1\slide.pt`.
- **V4.** Chấm R1 trên bộ đo cùng V5, v4real và v3: bảng theo lát cắt, so ghép cặp R1 với V5, số theo khung, và bản sao làm hỏng.

## 6. Thước đo để biết có tác dụng

Nêu trước khi chạy:

- **Box có tên trên 136 khung trống của bộ đo** (v3 41 trên 100 khung, v4real 46): R1 phải thấp hơn V5 rõ rệt. Đây là số gắn với luật dừng của vòng; nếu nó không giảm thì phần 3 chưa gỡ được thứ đang chặn.
- **Tỷ lệ tìm thấy trên tập `dev` (1.600 lon)** và riêng tầng dưới: kết luận ghép cặp R1 so với V5 không được là "kém hơn".
- **Đúng vị trên số lon tìm thấy** không thấp hơn V5.
- Đọc thêm, ở dạng mô tả khi lát cắt dưới 6 ngày: khung giờ tối 18–23, `actual_shadow`, `scene:covered`.
- Bản sao làm hỏng: R1 mất ít hơn V5 ở `gamma_dark` và `low_contrast`. Hai số này được lợi vì gần với phép biến đổi lúc train (bộ đo làm theo từng kênh, lúc train làm trên độ sáng). `cool`, `warm`, `jpeg` và `shadow` không có phép nào lúc train giống chúng nên đọc được thật; R1 không được tệ hơn V5 ở đó.

## 7. Việc cần hoang quyết (không chặn phần code)

1. Một đêm GPU cho R1 (sớm nhất 22:00 ngày 10/12). Theo câu *"train thẳng luôn"*, người viết đặt lịch sẵn; hoang bảo dừng thì gỡ.
2. Model nào lên live, và có kèm luật mép hay không, sau khi có số của V5 và R1.
3. Bật `closed_stall_hours` và `light_share` trên vòng đang chạy. Lưu ý cho `closed_stall_hours`: trên vòng không ai nhìn từng khung. Luật ba điều kiện của mục 5.1 mới được đo trên 15 đêm (24/11–08/12) và chỉ ở hai quãng 22:00–23:05, 05:50–06:00; mốc 06:00 chỉ cách giờ bày hàng sớm nhất 15 phút. Đề xuất của người viết: chỉ bật sau khi có số của R1, và khi bật thì chỉ lấy quãng tối, ví dụ `["22:00", "05:00"]` (bỏ quãng 05:50–06:00); `README.json` của mỗi tập có `closed_stall_frames` để kiểm lại bất cứ lúc nào.
4. Làm hướng D (bộ gán nhãn nhìn cả khung) kế tiếp: nó mở khoá cả khung ban ngày và ngày kệ dời.
5. Một câu hỏi sản phẩm lộ ra từ ảnh: worker đếm mọi lon Slide trong khung, kể cả lon trong thùng hàng đặt cạnh sạp (27/11, 08/12). v4real thấy 11 nắp lon trong thùng ngày 08/12, nên model càng tốt thì số đếm càng gồm cả hàng tồn. Có đếm hàng ngoài kệ hay không là quyết định của hoang.

## 8. Lựa chọn của người viết

- Không làm cửa sổ cả khung cho khung ban ngày, không dán lon, không gán nhãn ngày kệ dời trong phần 3 (mục 1, mục 2).
- Khung đóng sạp định bằng ba điều kiện trên dữ liệu có sẵn (giờ chụp, `display_visible = false`, không box dáng lon), không chạy thêm model nào. Điều kiện `display_visible` thêm vào sau khi số đo cho thấy đêm 22/11 và 23/11 kệ còn bày.
- Ngưỡng dáng lon là chiều cao ≥ 0,5 lần chiều rộng, mọi box bản đọc giữ, trên cả khung.
- Khoá của vòng là `closed_stall_hours` (khung giờ riêng), không dùng lại khoá `night`; `README.json` ghi `closed_stall_frames`. Cả hai theo góp ý của người đọc soát.
- Khi luật "không đổi hue" và công thức ánh sáng của bản đầu mâu thuẫn, luật thắng: bỏ phép ngả ấm/lạnh; `dark` và `flat` chỉ đổi độ sáng (mục 5.2).
- Ba cửa sổ cho mỗi khung đóng sạp: hai cửa sổ trên luôn có, cửa sổ dưới đổi bên theo mã khung. Bản đầu chỉ có hai cửa sổ đổi chéo; đổi sau khi đếm ra tập v2 chỉ có 47–64 khung đóng sạp, và với hai cửa sổ chéo thì góc trên trái (thùng lạnh, hũ) chỉ nằm trọn trong một nửa số khung.
- Bản sao đổi ánh sáng viết lúc dựng tập, một bản cho mỗi khung được chọn, chọn theo mã khung; tỷ lệ 0,5 cho R1 (khoảng một phần ba khung có nhãn có bản tối). Các khoảng: gamma 1,4–2,6 kèm nhiễu 3–10; tương phản 0,55–0,80.
- Không làm mờ (`blur`) lúc train: v4real mất nhiều nhất ở họ này trên bản sao làm hỏng, nhưng mờ xoá chữ và hoạ tiết phân biệt vị; để sau khi có số của R1.
- R1 gộp cả hai thay đổi trong một lần train (mỗi đêm chỉ train được một lần). Nếu R1 kém V5 thì đêm kế tiếp train riêng phần khung đêm.
- `--seed` chỉ có ở dòng lệnh, không có khoá cấu hình của vòng.
- `counts.real_train_negative` và `real_train_labelled` tiếp tục đếm khung, để lượng synthetic không đổi theo số cửa sổ hay số bản sao.

## 9. Để lại cho người xây

Tên hàm nội bộ, cách đọc bản đọc từ manifest, cách tổ chức test, miễn là các chữ ký, tên tệp, tên khoá và giá trị ghi ở mục 5 được giữ.
