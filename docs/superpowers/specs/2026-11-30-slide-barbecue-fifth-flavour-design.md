# Vị Slide thứ 5: Barbecue (thịt nướng) — thiết kế

- Ngày: 30/11/2026. Người yêu cầu: hoang.
- Nhánh `feat/slide-barbecue`, tách từ `feat/ops-loop-part4` 4e13ff4 (bản đang chạy trên HUYHOANG).
- Liên quan:
  - spec phần 4: `2026-11-29-operations-loop-part4-slow-loop-design.md` (gọi tắt "spec P4");
  - spec nhãn mù: `2026-11-28-blind-flavour-labels-design.md`;
  - spec auto-label: `2026-11-25-auto-label-design.md`.

## 1. Vì sao làm

Lon Slide Barbecue (thịt nướng) có trên kệ từ trước khi dự án bắt đầu. Đáp án vẽ tay ngày 20/11 của P09 đã ghi 4 lon là `unknown`: "a dark navy ring, a flavour without a model". Đêm 30/11, agent chấm nhãn nhận ra đó là "Slide THỊT…": thân đỏ sẫm, nắp xám xanh đậm, chữ vàng.

Model Slide đang live (v3) chỉ biết 4 vị. hoang, 30/11:
> "các lon thịt xuất hiện khá nhiều gần tương đồng màu với spice và original ở nắp thành ra label sai cho 2 loại kia, thế nên thêm lon thịt vào sẽ tạo ra sự khác biệt tốt hơn."

**Mục đích chính:** tách được Barbecue khỏi Hot và Original, để nhãn và model của hai vị đó sạch hơn. Có thêm một dòng sản phẩm trên Dashboard chỉ là phần phụ.

Lượt train đang chạy (`train-20261130-0227`) chỉ có 4 vị. Nếu để nó chạy tiếp, những lon Barbecue mà máy đã tự nhận là Hot hay Original có thể được dạy đúng như vậy.

## 2. Mục tiêu, không làm, thất bại dù chạy

**Mục tiêu**
1. Danh mục có sản phẩm thứ 5 của nhóm Slide. Người chấm chọn được nó khi chấm mù, trên box "?" mới, và khi đánh dấu lon sót "không thấy vị".
2. Có bộ ảnh synthetic 5 vị làm từ ảnh shop đúng SKU, trong đó nhiều cảnh có Barbecue đứng cạnh Hot và Original.
3. Có model nền 5 vị, train từ v3 chỉ bằng ảnh synthetic. hoang: "train trên ảnh synthetic để model có cái nhìn tổng quan trước".
4. Vòng tự train nhận được vị mới. Lần train đầu tiên của vòng đi từ model nền ở mục 3, học thêm ảnh tiệm, và ra model 5 vị.
5. Những nhãn cũ chạm tới lon Barbecue được chấm lại với 5 lựa chọn.

**Không làm**
- Không đưa Barbecue vào shelf plan. Lý do:
  - lưu shelf plan sẽ kích bước tính lại 15 ngày, mà bước đó xoá rollups (sự cố 29/11, chưa sửa);
  - đưa vào plan trước khi model đọc được vị này thì Dashboard sẽ báo hết hàng sai.
- Không train một model ngoài vòng để đưa lên live (hướng 3, đã loại). Model nền synthetic chỉ là điểm xuất phát và không bao giờ lên live.
- Không deploy backend. Ảnh sản phẩm cho website đi theo lần deploy website kế tiếp, và lần đó cần OK riêng.
- Không đổi cổng C, ngoài những gì một vị mới bắt buộc phải có.

**Thất bại dù chạy**
- Model 5 vị gọi đúng Barbecue nhưng Hot hoặc Original kém hơn v3.
- Lon Barbecue vào tập train dưới dạng nền ("Not our SKU") hoặc dưới nhãn Hot/Original.
- Ảnh synthetic có lon "Slide vị không có model" màu xanh đậm hay đen mà không gán nhãn. Những lon đó dạy model điều ngược lại với Barbecue.
- Model nền lên live, hoặc tập train chứa frame giữ riêng hay frame chấm điểm.

## 3. Ràng buộc

**Thời gian.** Lượt train đầu của vòng không thể chạy chặng 2 trước đêm 04/12, vì ngày giữ riêng 03/12 phải qua và được chấm xong (spec P4 5.3). Model 5 vị phải là lần train đầu đó.

**Máy.**
- GPU HUYHOANG (RTX 5090, 32 GB) dùng chung với worker live. Train chỉ chạy trong đêm 22:00–06:00, giới hạn khoảng 16 GB VRAM (spec P4 5.7).
- Máy Long cũng có RTX 5090. Các tập v2–v5 được ghép (compose) ở đó.
- Smart App Control trên HUYHOANG chặn DLL mới cài, nên không cài gói mới. Chỉ dùng các môi trường đang có.

**Công cụ ảnh synthetic.**
- Bản cuối ngày 21/11 gồm 11 file: `unwrap_label`, `can_blender`, `can_scenes`, `compose_dataset`, `eval_real`, `lid_colours`… Bản này khôi phục từ scratchpad của session 7ebdad91 và đã được chép ra `C:\Users\huyho\milk_store_labels\slide_synth_recovered_20261130\`. Repo chưa có bản nào.
- Blender 5.3 ở HUYHOANG: `C:\Program Files\Blender Foundation\Blender 5.3\blender.exe`.
- Ảnh nhãn, ảnh nắp, lon 3D (`.glb`) và ảnh nền của 4 vị cũ nằm ở `C:\Users\huyho\sku3d\slide\` trên HUYHOANG.
- `compose_dataset.py` cần `cctv_dataset/build_dataset.py` (hàm `camera()`) và `cctv_dataset/props` của máy Long.

**Ghi lên live.**
- Mỗi lần ghi lên SKU Master hay bảng audits cần hoang OK, như mọi khi.
- Không lưu shelf plan.

**Nhãn mù.**
- Câu trả lời mới trên box Slide mang `blind: true`.
- Box có tên bị ẩn lấy danh sách lựa chọn từ nhóm hàng giống nhau của SKU Master (`blind_labels.look_alike_groups`, theo brand + category).
- Box "?" đã đẩy lên frame review giữ danh sách lựa chọn của lúc đẩy, lấy từ camera config (`auto_label_review.group_choices`).

**Dữ liệu sẵn có.**
- 30/11: manifest trên HUYHOANG có 13.889 frame (22–29/11). Các frame dạy và frame review đã chấm phủ những ngày đó.
- Lon Barbecue có trong ảnh tiệm từ đầu.

## 4. Các cách đã cân nhắc

### 4.1 Khi nào vị mới vào vòng

1. **Đưa vào ngay lượt đang chạy. Đã chọn** (hoang 30/11: "ok hướng 1").
   - Model đầu tiên của vòng đã có 5 vị.
   - Đổi lại, phải sửa code của vòng đã deploy trong khoảng 4 ngày.
2. **Để lượt này train 4 vị, thêm Barbecue ở lượt sau. Loại.**
   - Model 5 vị đến chậm khoảng 2 tuần.
   - Model 4 vị sắp ra có thể học lon Barbecue thành Hot hoặc Original.
3. **Train riêng một lần, ngoài vòng. Loại.**
   - Bỏ qua các luật của vòng: ngày giữ riêng, frame review.
   - Vòng vẫn không học được cách thêm vị mới cho lần sau.

### 4.2 Học vị mới từ đâu

hoang (30/11): "phải có cách để train trên ảnh synthetic để model có cái nhìn tổng quan trước, chứ nếu chỉ ảnh tiệm không thì chắc chắn model không học được gì."

Vì vậy thứ tự là:
1. model nền 5 vị, học chỉ từ ảnh synthetic (mục 5.5);
2. vòng tự train đi từ model nền đó, học thêm ảnh tiệm (mục 5.6).

### 4.3 Lấy hình dáng lon từ đâu

- **Ảnh shop online, như 4 vị cũ. Đã chọn** (hoang 30/11: "Dùng ảnh shop online như 4 vị cũ, vẫn nên tra kĩ hơn").
- Chụp lon thật ở tiệm: không làm.
- Màu nắp thì ảnh shop không cho thấy, nên lấy từ ảnh tiệm (mục 5.4, bước 2).

## 5. Thiết kế

### 5.1 Toàn cảnh

```
A. Danh mục + chấm nhãn ──► 5 lựa chọn khi chấm; chuyển nhóm lon sót cũ; tối nay: Out of scope
        │
A2. Agent chấm Barbecue trên ảnh tiệm (5.7) ──► nhãn Barbecue sạch, kho ảnh màu có Barbecue
        │
B. Ảnh synthetic 5 vị (5.4) ──► dataset_bbq
        │
C. Model nền 5 vị, chỉ synthetic (5.5) ──► hoang xem số và OK
        │
D. Vòng nhận vị mới (5.6), deploy lên HUYHOANG (5.11)
        │
E. Dừng lượt 0227, tạo lượt mới (5.9) ──► chặng 1 ──► frame review ──► chặng 2: train từ model nền ──► cổng ──► chạy song song ──► Put live
```

### 5.2 Sản phẩm và tên

**Ảnh shop** (30/11, 3 ảnh của dmartvn: mặt trước, mặt bên có mã vạch, mặt sau):
- Mặt trước in "Slide Potato Crisps — BARBECUE FLAVOR — Bánh lát khoai tây vị thịt nướng". Mặt bên in to "THỊT NƯỚNG".
- Mặt sau: sản xuất tại Malaysia (Oriental Food Industries Sdn. Bhd.); thương nhân chịu trách nhiệm là Mondelez Kinh Đô Việt Nam.
- Lon 150 g, mã vạch 8934680011204.
- webtaphoa có 4 ảnh của bản 160 g, cùng thiết kế.

**Tên**
- Nhãn model: `bbq150`.
- Thứ tự lớp: 4 vị của v3 giữ nguyên chỉ số (`original145` 0, `sourcream150` 1, `cheese145` 2, `hot160` 3). `bbq150` là lớp 4.
- SKU Master: `sku_id` "Slide Barbecue 150g", cùng kiểu với "Slide Hot & Spicy 160g". `sku_name_vi` và `sku_name_en` cũng là "Slide Barbecue 150g", như 4 dòng Slide đang có trên live.
- `server/milk/skus.json`: short "Slide Thịt nướng", name "Slide Thịt nướng 150g", kèm note "tên tạm, chờ kiểm với chữ in trên bao bì" như 4 vị cũ.

**Trọng lượng của lon ở tiệm chưa kiểm** (150 g hay 160 g).
- Tạm lấy 150 g.
- Audits lưu nhãn model `bbq150`, không lưu `sku_id`. Vì vậy sửa tên trước khi model 5 vị lên live thì không mất dữ liệu nào.
- Kiểm chữ trên lon trước Put live.

**Ảnh sản phẩm cho website**
- Cắt từ ảnh shop mặt trước, nên đúng SKU.
- Đi theo lần deploy website kế tiếp.
- Tới lúc đó, `image_url` để trống.

### 5.3 Danh mục và chấm nhãn (phần A)

1. **Thêm một dòng SKU Master** qua `POST /imports/sku-master`. Mỗi dòng là một `put_item` riêng, nên các dòng khác không bị đụng, kể cả nhóm TH.
   - Các trường: `sku_id`, `sku_name_vi` và `sku_name_en` như 5.2; `model_alias` "bbq150"; `brand` "Slide"; `manufacturer` "Kinh Do"; `category` "Snacks"; `subcategory` "Potato Crisps"; `pack_type` "Can"; `pack_size` "150 g"; `barcode` "8934680011204"; `is_active` true.
   - Những thứ tự có, không sửa code:
     - nhóm Slide thành 5 vị;
     - box Slide có tên trên frame chấm điểm, frame dạy và frame so sánh hiện thành box không tên với 5 lựa chọn;
     - điểm lon sót "Slide — flavour not visible" gồm 5 vị;
     - ingest và shelf gọi đúng tên khi model ra nhãn `bbq150` (`common.sku_master_aliases`).
   - **Phím chọn vị sẽ lùi một chỗ.** Phím đi theo thứ tự tên sản phẩm (`audit-labeling.ts` `FLAVOUR_KEYS` q…p), mà "Slide Barbecue" đứng đầu. Vậy q thành Barbecue và mỗi vị cũ lùi một phím. Phải báo team trước khi dòng này lên live.
2. **Cùng lúc, chuyển các điểm lon sót "không thấy vị" đã lưu** từ nhóm 4 vị sang nhóm 5 vị.
   - Lý do: backend chỉ nhận một nhóm đúng bằng một nhóm hiện có (`audit_scoring.py` dòng 110–120). Frame nào đang có điểm cũ sẽ không lưu lại được khi nhóm đã thành 5.
   - Đổi nhóm như vậy là đúng nghĩa: một lon không thấy vị lúc trước cũng có thể là Barbecue.
   - Liệt kê trước (dry run). Mỗi lần ghi có điều kiện.
3. **Box "?" trên các frame review còn chờ của lượt 0227** đang giữ 4 lựa chọn của lúc đẩy: Cheese, Hot, Original, Sour Cream, nên q = Cheese.
   - Trên cùng frame đó, box có tên bị ẩn lại lấy 5 lựa chọn từ SKU Master, nên q = Barbecue. Một frame sẽ có hai cách đánh phím.
   - Vì vậy, trong cùng đợt ghi với dòng SKU Master, ghi lại danh sách lựa chọn của các box "?" còn chờ đó thành 5 vị theo thứ tự tên. Liệt kê trước (dry run); mỗi lần ghi có điều kiện. Từ lúc đó người chọn thẳng được Barbecue.
   - Lượt 0227 sẽ dừng (5.9), nên hạn 21:00 của nó không còn quan trọng. Câu trả lời đến sau sẽ vào lượt mới.
   - Trước đợt ghi này, lon Barbecue bấm "Out of scope" (5.10). Agent chấm lại những box ấy (5.7).
4. **Camera config:** thêm `bbq150` vào `groups.slide.classes`. Thay đổi này đi cùng bản deploy code (5.11).
   - Trước khi có dòng này, câu trả lời Barbecue thành "out of scope" và bị che xám (`auto_label_review.group_review`). Đó là cách an toàn.
   - Sau khi có, câu trả lời Barbecue dạy đúng vị Barbecue, và frame review mới có 5 lựa chọn.
5. **Worker:** thêm dòng `bbq150` vào `skus.json` (chỉ là tên hiển thị). Không cần khởi động lại worker trước khi có model 5 vị.

### 5.4 Ảnh synthetic 5 vị (phần B)

**Đưa công cụ vào repo** ở `training/slide_synth/`:
- commit đầu là 11 file khôi phục giữ nguyên, có ghi nguồn;
- mọi sửa đổi nằm ở các commit sau.

**Các bước** (HUYHOANG, trừ bước 5):
1. **Trải nhãn.** Chạy `unwrap_label.py OUT bbq150 <mặt trước> <mặt bên> <mặt sau>`, mặt trước đặt đầu. Kết quả là `bbq150_label.png`, `bbq150_label.json` và `bbq150_lid.png`, đặt cạnh nhãn của 4 vị cũ.
   - Mặt trước: ảnh 160 g của webtaphoa, nền trắng. Ảnh mặt trước 150 g của dmartvn có tay cầm che.
   - Mặt bên và mặt sau: ảnh 150 g của dmartvn.
   - Hai bản chỉ khác dòng trọng lượng.
   - Ảnh và nguồn ở `C:\Users\huyho\milk_store_labels\slide_bbq_photos_20261130\` (SOURCES.md).
2. **Nắp.** `lid_texture` tô nắp bằng màu chính của nhãn (đỏ sẫm), nhưng nắp thật màu xanh đậm. Bằng chứng: đáp án 20/11 ghi "dark navy ring"; agent 30/11 ghi "dark slate lid".
   - Màu nắp Barbecue phải đo trên ảnh tiệm, từ các lon Barbecue mà hoang hoặc agent đã xác nhận, theo cách `lid_colours.py` đo 4 vị cũ.
   - Logo Slide trắng nằm giữa nắp, như các vị khác.
3. **Lon 3D.** Chạy `can_blender.py build` (Blender 5.3), đường kính như 4 vị cũ.
4. **Cảnh.** Chạy `can_scenes.py … original145 sourcream150 cheese145 hot160 bbq150 --hard`, khoảng 3.000 cảnh như v3.
   - **Tắt lon "Slide vị không có model"** (`LOOKALIKE_COLOURS`, có cả màu xanh đậm và đen). Bản khôi phục luôn bật nó cùng `--hard` (từ v4), và lon đó không bao giờ được gán nhãn, nên sẽ dạy ngược với Barbecue.
   - Màu nắp và cách bày lấy theo v3, bản đang live. Không lấy theo v4/v5: v4 kém hơn ở nắp, còn v5 hỏng ở cảnh qua kính và cảnh bị che (memory slide-v3-hard-data).
   - Có nhiều cảnh Barbecue đứng cạnh Hot và Original: cùng khay, cùng hàng, hoặc chỉ thấy nắp. Barbecue có mặt trong phần lớn các cảnh có lon.
5. **Ghép** (máy Long). Chạy `compose_dataset.py` như v3: `--props --occlude 0.35`, nền của v3, mức mờ camera 2–4.
   - Ra `dataset_bbq` (train và val, names 5 vị).
   - Chép sang HUYHOANG `Datagent\slide_synth\dataset_bbq` bằng luồng tar qua laptop, như v2/v3.
6. **Kiểm.**
   - Xem trước 20 ảnh có vẽ box (`--preview 20`).
   - Đếm box của từng lớp.
   - Lấy mẫu kiểm rằng box của lon Barbecue mang lớp 4.

### 5.5 Model nền 5 vị (phần C)

**Train**
- Từ v3 (`slide_pilot/runs_v3/best.pt`) lên 5 lớp, chỉ bằng ảnh synthetic.
- Train: phần train của `dataset_v2`, `dataset_v3` và `dataset_bbq`. Val: phần val của v3 và của `dataset_bbq`.
- Giống cách v3 được làm từ v2.
- Ảnh 1280. Không xoay hue/saturation, như `slide_train`, vì các vị khác nhau ở màu.
- Kết quả là `Datagent\slide_synth\base_bbq150\best.pt`, tên lớp theo đúng thứ tự ở 5.2.

**Model nền không bao giờ lên live.** Nó chỉ là điểm xuất phát cho lần train của vòng.

**Đo trước khi dùng**
- (a) Val synthetic, từng lớp.
- (b) `eval_real.py` trên 30 frame tiệm của P09. Lon `unknown` trong đáp án 20/11 được tính là Barbecue.
- (c) Số S1 của `slide_gate` cho model nền và cho v3. Chỉ đo, không áp cổng.

hoang xem số và OK thì vòng mới dùng model nền. Nếu một trong 4 vị cũ sụp so với v3 thì dừng và báo.

### 5.6 Vòng tự train nhận vị mới (phần D)

Các thay đổi code làm theo TDD, cùng cách làm phần 4.

1. **Weights nền khi có vị mới.**
   - Khi weights Slide của bản nền (bản live) thiếu một lớp có trong camera config, chặng 2 train từ weights khai ở cấu hình (`training.new_class_base`, đường dẫn tính từ gốc Datagent), không từ weights live.
   - Bước `names` đọc tên lớp từ chính weights đó, nên có 5 tên. Sổ của lần chạy ghi lại weights nền đã dùng.
   - Nếu thiếu lớp mà không khai weights nền, hoặc weights nền cũng thiếu lớp, chặng 2 dừng vì lỗi dữ liệu. Không bao giờ train 4 vị thay.
   - Lý do: `slide_train` thoát mã 2 khi tên lớp của tập dữ liệu khác tên lớp của weights nền. Phải có một weights 5 lớp thì vòng mới chạy được.
2. **Tập synthetic theo cấu hình.** Danh sách hiện đang ghi cứng ở `cycle_state.py` dòng 91–92. Chuyển sang đọc từ cấu hình và thêm `dataset_bbq`.
3. **Tập 4 vị vẫn dùng được khi train 5 vị.** `slide_dataset.py` (dòng 98–105) hiện bỏ mọi tập có names khác. Cần nhận cả tập có names là đoạn đầu của thứ tự lớp, vì chỉ số trùng nhau.
4. **Camera config có `bbq150`** (5.3, bước 4). Nhờ vậy kho ảnh màu, quyết định của auto-label, frame review, nhãn sạch và cổng đều thấy 5 vị.
5. **Kho ảnh màu phải có Barbecue.**
   - Chặng 1 của một lượt 5 vị chỉ bắt đầu khi kho ảnh có ít nhất N crop Barbecue sạch.
   - Lý do: nguồn A vẫn là v3, vốn không gọi được Barbecue. Máy chỉ tự chấp nhận một lon khi A và kho ảnh đồng ý. Thiếu Barbecue trong kho ảnh thì một lon Barbecue có thể bị chấp nhận thành Hot.
6. **Kiểm dữ liệu** (spec P4 5.6).
   - Luật "một lớp có 0 box thật thì dừng" áp cho cả `bbq150`.
   - Luật "ít hơn một nửa so với lần trước" bỏ qua lớp mới.
7. **Không đổi**
   - Nguồn A của tự gán nhãn vẫn là weights live.
   - Lon Barbecue rơi vào frame review (tối đa 20 frame) hoặc bị che xám.
   - Đề xuất cũ của các ngày giữ nguyên, nên mã lon không đổi và câu trả lời đến muộn vẫn khớp.

### 5.7 Agent chấm Barbecue trên ảnh tiệm (phần A2)

Làm như đêm 30/11 (ruling R75, R76, R78 trong sổ phần 4): agent opus nhìn ảnh và chấm mù, lần này với 5 vị.

**Ảnh mẫu Barbecue:** 3 crop thân và 3 crop nắp từ ảnh tiệm, do hoang xác nhận, cộng thêm ảnh shop.

**Đo trước khi ghi**
- Tập đo: khoảng 30 lon Barbecue hoang xác nhận, cộng 189 lon của spike 30/11.
- Ngưỡng như spike: mỗi vị đúng ít nhất 95% trên những lon agent trả lời. Agent nói chắc mà sai thì bị tính nặng hơn "không chắc".

**Chấm lại**
- Phạm vi: mọi box Slide trên các frame dạy, frame so sánh và frame review đã xong hoặc đang chờ. Gồm cả 47 frame chấm lại mù và 20 frame review của lượt 0227.
- Ghi như R76/R78: `labeled_by` / `agent_answers_json`, mỗi lần ghi có điều kiện, chạy thử trước, và hoang OK.

**Khi câu trả lời đã lưu khác với agent, và agent nói chắc lon đó là Barbecue**
- Người đã chọn "Not our SKU" hoặc "Out of scope": ghi Barbecue, mù. Trước giờ không có lựa chọn Barbecue. Giữ "Not our SKU" thì lon thành nền, đúng điều mục 2 cấm.
- Người đã chọn một vị (Hot, Original, Cheese hay Sour Cream): ghi "Out of scope" (che xám, không dạy). Lon đó vào danh sách gửi hoang.
- Agent không chắc: giữ câu trả lời của người.

**Cách lưu**
- Câu mới ghi vào `verdicts_json`.
- Câu cũ của người chép sang trường riêng `verdicts_before_bbq_json`, như `verdicts_before_blind_json` khi chấm lại mù. `agent_answers_json` cũng được ghi.
- `clean_labels`, review export và S2 của `slide_gate` chỉ đọc `verdicts_json`, nên không phải sửa.

**Ngày giữ riêng 03/12** (hoang 30/11: "Agent chấm xong luôn")

*Việc agent làm*
- Sáng 04/12, khi ngày 03/12 đã qua, agent chấm mù với 5 vị mọi box Slide trên các frame chấm điểm (AUD) và frame dạy (TRN) của ngày 03/12.
- Xong thì đánh dấu frame là xong (`labeled_by` claude-agent@milk-ops). Không cần người.
- Một frame chỉ được đánh dấu xong khi mọi box của nó đã có câu trả lời.
- Box không phải Slide trên các frame đó (TH, Vinamilk…): agent trả lời theo cùng cách, dùng ảnh mẫu của sản phẩm ấy. Không chắc thì bấm "Out of scope".
- Lượt ghi lên live này vẫn chạy thử trước, rồi mới ghi khi hoang OK.

*Hệ quả hoang đã biết khi chọn*
- Những câu trả lời này là đơn vị của S2, tức thước đo của cổng; chúng không dùng để train.
- Số độ chính xác của ngày 03/12 trên trang Model cũng do AI chấm; nhận ra được qua `labeled_by`.
- Agent chỉ phân loại các box đã có, không đánh dấu lon model bỏ sót. Vì vậy tỉ lệ "tìm thấy" trên S2 bị đo cao hơn thật, ở cả bản live lẫn bản mới.

*Dự phòng:* nếu agent không đạt ngưỡng đo ở trên với Barbecue, người chấm ngày 03/12 như thường.

**Các cửa sổ giữ riêng cũ:** agent có thể trả lời như đêm 30/11 (R75). Đó cũng là đơn vị của S2.

### 5.8 Đo và cổng

**Cổng C giữ nguyên** (spec P4 5.8):
- lần đầu, đúng vị gộp phải ≥ live + 10 điểm, vì Slide đang live vẫn là v3;
- không vị nào được giảm quá 5 điểm, với điều kiện vị đó có ít nhất 20 lon và live khớp ít nhất 10 lon.

**Barbecue được tính như mọi vị khác.**
- Lon Barbecue biết vị trong S2 vào phần gộp. Live gọi sai những lon này, nên bản mới được tính điểm khi gọi đúng.
- Barbecue không có ngưỡng riêng, vì live không gọi được vị này.
- Sổ ghi riêng ba số:
  - tỉ lệ đúng vị Barbecue;
  - số lon Barbecue bị gọi thành Hot hoặc Original;
  - số lon Hot hoặc Original bị gọi thành Barbecue.

**S1** (`truth.json`) giữ nguyên. Lon Barbecue ở đó là `unknown`: được tính là lon nhưng không biết vị.

**S2** vẫn cần ít nhất 100 lon biết vị.
- Ngày 03/12 do agent chấm mù với 5 vị vào sáng 04/12 (5.7).
- Dòng SKU Master và `bbq150` trong camera config phải có trước lúc đó, để câu trả lời Barbecue được tính là một vị trong S2.

**Kết luận "tốt hơn"** vẫn thuộc về cửa của phần 1: chạy song song và người chấm.

### 5.9 Lượt train mới và lịch (phần E)

**Dừng lượt 0227** theo cách một lượt lỗi dừng: có dòng "Stopped: thay bằng lượt 5 vị".
- Lượt này chưa tới chặng 2, nên không tính là "lần train trước" và mốc 14 ngày không đổi.
- 20 frame review của nó vẫn nằm trên trang Model. Câu trả lời đến sau sẽ vào lượt sau (spec P4 5.5).

**Lượt mới** được tạo tay (trigger manual) khi đủ cả bốn điều kiện:
- (A) dòng SKU Master đã lên và nhóm lon sót cũ đã chuyển xong;
- (A2) nhãn của agent đã ghi;
- (B, C) đã có `dataset_bbq` và model nền đã được OK;
- (D) code và cấu hình đã deploy.

**Ngày giữ riêng:** giữ 03/12.

**Lịch mục tiêu**

| Ngày | Việc |
|---|---|
| 30/11 | duyệt thiết kế và kế hoạch; dòng SKU Master và chuyển nhóm lon sót, sau khi hoang OK |
| 01/12 | trải nhãn, lon 3D, render, ghép; đêm 01/12 train model nền |
| 02/12 | hoang OK số của model nền; code phần D và review; nhãn của agent; deploy; đêm 02/12 chặng 1 |
| 03/12 | người chấm frame review của lượt mới (tới 21:00); ngày giữ riêng diễn ra |
| sáng 04/12 | agent chấm các frame AUD và TRN của ngày 03/12, sau khi hoang OK lượt ghi (5.7) |
| đêm 04/12 | chặng 2: train từ model nền, đo, áp cổng |

Trễ thì chặng 2 chạy vào đêm sau. Không bao giờ thay bằng một lượt train 4 vị.

### 5.10 Tối nay và trong lúc xây

- Tối nay, 20 frame review có hạn 21:00. Lon Barbecue thì bấm "Out of scope" (phím 4), không bao giờ bấm "Not our SKU".
  - Lý do: "Not our SKU" thành `drop` và không bị che, tức là dạy model coi lon đó là nền (`auto_label_labels.apply_review`).
- Cho tới khi dòng SKU Master lên live, lon Barbecue ở mọi frame đều bấm "Out of scope". Agent sẽ chấm lại sau.

### 5.11 Cài lên HUYHOANG

- Làm như Task 17 của phần 4:
  - fast-forward bản clone trên nhánh deploy mới;
  - chạy test trên máy đó;
  - khởi động lại milk-ops nếu `ops/` có đổi;
  - không đụng worker.
- Camera config nằm trong repo nên đi cùng bản clone.
- `dataset_bbq` và model nền đặt dưới `Datagent\slide_synth\`.
- `settings.json` (vòng đang bật) giữ nguyên.
- Rollback: checkout lại nhánh deploy trước đó và khởi động lại milk-ops.

## 6. Những điều hoang đã quyết, và những điều Claude tự quyết

**hoang quyết (30/11):**
- Hướng 1: đưa vị thịt vào ngay lượt đang chạy.
- Lý do ưu tiên: lon thịt xuất hiện nhiều, nắp gần màu Hot/Original nên nhãn sai; thêm vị để tách tốt hơn.
- Train trên ảnh synthetic trước để model có cái nhìn tổng quát.
- Dùng ảnh shop online như 4 vị cũ và tra kỹ.
- Ngày giữ riêng 03/12 do agent chấm xong luôn, không cần người. hoang đã biết trước rằng khi đó thước đo của cổng và số trên trang Model của ngày đó là AI chấm, và tỉ lệ "tìm thấy" bị đo cao hơn thật (5.7).

**Claude tự quyết** (hoang sửa khi đọc):
1. Nhãn `bbq150`, tên "Slide Barbecue 150g", tạm lấy 150 g (5.2).
2. Phím chọn vị lùi một chỗ (q = Barbecue). Chấp nhận và báo team (5.3).
3. Chuyển các điểm lon sót nhóm 4 vị sang nhóm 5 vị, cùng lúc thêm dòng SKU Master (5.3).
4. Tắt lon "vị không có model". Bày cảnh và màu nắp theo v3, không theo v4/v5 (5.4).
5. Màu nắp Barbecue đo trên ảnh tiệm (5.4).
6. Model nền đi từ v3 với synthetic v2 + v3 + bbq. hoang OK số trước khi vòng dùng (5.5).
7. Weights nền khai trong cấu hình khi bản live thiếu lớp. Tập synthetic theo cấu hình. Tập 4 vị dùng như đoạn đầu của thứ tự lớp (5.6).
8. Kho ảnh màu phải có đủ Barbecue trước một lượt 5 vị (5.6).
9. Agent chấm Barbecue. Agent nói chắc Barbecue mà người đã chọn "Not our SKU" hoặc "Out of scope" thì ghi Barbecue. Agent nói chắc Barbecue mà người đã chọn một vị thì che xám. Câu cũ của người giữ ở trường riêng (5.7).
9b. Ghi lại danh sách lựa chọn của các box "?" còn chờ (lượt 0227) thành 5 vị, trong cùng đợt ghi với dòng SKU Master, để một frame không có hai cách đánh phím (5.3).
10. Cổng C giữ nguyên. Barbecue không có ngưỡng riêng; sổ ghi các số nhầm lẫn (5.8).
11. Dừng lượt 0227, tạo lượt mới bằng tay, giữ ngày giữ riêng 03/12 (5.9).
12. Không đụng shelf plan, không deploy backend. Ảnh sản phẩm đi theo lần deploy website sau.

## 7. Để người làm tự quyết

- Cách tắt lon "vị không có model" và cách quay về kiểu v3 trong `can_scenes.py`: thêm cờ mới, hoặc dựng lại bản lúc làm v3 từ transcript của session 7ebdad91.
- Số cảnh, tỉ lệ Barbecue, và cách đặt Barbecue cạnh Hot và Original.
- Ngưỡng N crop Barbecue trong kho ảnh màu.
- Model nền: máy nào (HUYHOANG ban đêm hay máy Long), bao nhiêu giờ, bao nhiêu epoch, ghi lại trong sổ.
- Cách máy trạng thái của vòng dừng lượt 0227.
- Test cho script Blender: phần thuần Python có test; phần `bpy` thì chạy thử.

## 8. Để sau

- Đưa Barbecue vào shelf plan, sau khi sửa bug tính lại.
- Đổi `unknown` thành `bbq150` trong đáp án S1, nếu cần đo Barbecue trên S1.
- Ảnh nắp thật hoặc ảnh đủ 360°, nếu model nền yếu ở Barbecue.
- Cho phím chọn vị đi theo thứ tự lớp thay vì tên sản phẩm. Việc này cần deploy.
- Có cho agent chấm ngày giữ riêng ở mọi chu kỳ sau hay không, và có để agent đánh dấu cả lon bị bỏ sót hay không.
- Những vị Slide khác trên thị trường (gà nướng Hàn Quốc, tảo biển, pizza…) khi xuất hiện ở tiệm: làm theo cùng quy trình.
