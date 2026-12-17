# Vòng chậm tự chấm, không agent — thiết kế

- Ngày 02/12/2026. Người yêu cầu: hoang. Trạng thái: bản 2, hoang duyệt ngày 02/12 (*"ok duyệt"*), sau một lượt đọc độc lập của người sẽ xây.
- Bản 1 (commit 984b702) còn để agent chấm một lần mỗi chu kỳ; hoang không duyệt phần đó. Bản này thay toàn bộ bản 1.
- Nhánh `feat/self-labelling`, tách từ `feat/slide-barbecue` d19e65c. Worktree `C:\Users\huyho\milk_wt\self-label`.
- Liên quan:
  - spec phần 4: `2026-11-29-operations-loop-part4-slow-loop-design.md` (gọi tắt "spec P4");
  - spec auto-label: `2026-11-25-auto-label-design.md`;
  - spec Barbecue: `2026-11-30-slide-barbecue-fifth-flavour-design.md`.

## 1. Vì sao làm

hoang, 02/12:
> "pipeline có cơ chế tự chấm và label chứ không dùng agent vì tốn kém, phải làm sao để pipeline tự chấm và vận hành hiệu quả."

Và khi đọc bản 1:
> "nếu mà agent tự chấm thì chắc chắn ta không có api để gọi cũng như quá tốn kém, do đó tôi mới đề xuất kế hoạch tự động label hiệu quả hơn hoặc 1 số các phương pháp ít label hơn như semi-surpervise hoặc unsurpervise ... những giai đoạn đầu thì đúng là dùng agent để cải thiện model tốt nhất là đúng nhưng về lâu dài thì chi phí chắc chắn là vấn đề với chúng tôi nếu mà đưa api agent vào pipeline."

hoang chọn hướng (02/12): *"hướng 1 và 2 ổn để cho pipeline, còn 3 cũng thử luôn xem sao"* (ba hướng ở mục 4).

**Hiện trạng, kiểm ngày 02/12:**
- Không người nào gán nhãn từ 29/11 11:25. Sáng 02/12 một agent chấm hết hàng chờ (129 khung AUD, TRN, CMP và 20 khung REV); việc đó cùng các việc khác dùng hết hạn mức 5 giờ của phiên.
- Mỗi giờ tiệm mở cửa, backend sinh một khung chấm điểm (AUD) và một khung dạy (TRN): khoảng 32 khung một ngày. Khung chờ không bao giờ hết hạn.
- Phần gán nhãn của vòng chậm vốn đã là semi-supervised: hai nguồn độc lập (model Slide và kho ảnh màu, cộng YOLOE cho vị trí) cùng gọi một vị thì thành nhãn, không chắc thì che xám.
- Vòng chậm (spec P4) còn cần câu trả lời từ bên ngoài ở ba chỗ:
  1. tối đa 20 khung review (REV) mỗi lượt;
  2. khung AUD và TRN của ngày giữ riêng, làm đề kiểm tra cho cổng;
  3. khi một bản mới chạy song song: 30 khung chấm điểm đã chấm trong ít nhất 3 ngày, trước khi được Put live.

**Số đo ngày 02/12**, chỉ đọc, trên 1.216 box Slide đã có câu trả lời (1.193 lon biết vị), 22/11–02/12. Kho ảnh cho mỗi ngày dựng từ khung dạy của các ngày khác. Mã: `ops_loop_tools_20261127\queue_20261202\selflabel_spike.py`, `nolabel_spike.py`, `huyhoang\dino_spike.py`.

Các số này đo trên từng box của một frame đơn, theo định nghĩa ở mục 5.3. Luật thật của vòng làm trên cả đoạn: mỗi frame kho ảnh gọi vị ở độ chắc từ 0,6, và một lon được nhận khi cả hai nguồn giữ cùng một vị trên ít nhất 80% số frame.

| Câu hỏi | Kết quả |
|---|---|
| Model và kho ảnh màu (độ chắc từ 0,8) cùng gọi một vị, trên frame đơn | gọi được 843/1.193 lon (71%), đúng 843/843 |
| Kho ảnh màu một mình, độ chắc từ 0,8 | gọi được 84%, đúng 98,1%; Hot chỉ 1/9 |
| Model một mình | gọi được 96%, đúng 84,8% |
| 120 lon sót agent tìm ra trên 20 khung REV nằm ở đâu trong sổ của vòng | 93 trên lon đang để chờ (đã che xám); 19 trên lon bị loại vì "ghost" (đang dạy thành nền); 5 không có trong sổ; 1 trên lon đã chấp nhận |
| Vị chưa từng thấy: bỏ hết nhãn Barbecue khỏi kho ảnh, vòng gán sai bao nhiêu lon Barbecue thành vị cũ | 6/61 (đều thành Hot) |
| Như trên, thêm điều kiện "lon không nằm xa mọi vị đã biết" (độ giống trung bình với 10 lon gần nhất từ phân vị 5% của các vị cũ trở lên) | 0/61; vẫn gọi được 821/843 lon vị cũ, đúng 100% |
| Luật "nằm xa mọi vị đã biết" bắt được bao nhiêu lon Barbecue | 50/61; báo nhầm 57/1.132 lon vị cũ (5%, theo cách đặt ngưỡng) |
| Chỉ số không cần nhãn theo ngày: tỉ lệ model trùng kho ảnh, so với độ đúng thật của model | lệch không quá 6 điểm ở 8/9 ngày (23/11: 33% so với 31%). Ngày lệch là 26/11 (91% so với 71%); hôm đó kho ảnh chỉ gọi được 62% số lon, các ngày khác 78–98% |
| Lon biết vị trên khung chấm điểm đã xong (không bao giờ vào train) | 259: Sour Cream 104, Original 90, Cheese 35, Barbecue 17, Hot 13 |

## 2. Mục tiêu, không làm, thất bại dù chạy

**Mục tiêu**
1. Ở trạng thái chạy đều, một chu kỳ train đi từ đầu tới Put live mà không có bước nào gọi agent và không bước nào bắt buộc phải có người gán nhãn. Việc bấm Put live vẫn là của team_admin.
2. Có thước đo cho model mới mà không cần nhãn mới: một bộ đề cố định đã chấm ở giai đoạn đầu, và các chỉ số không cần nhãn trên ngày mới.
3. Khi tiệm đổi khác (cách bày mới, sản phẩm mới), vòng tự dừng và nói rõ lý do, thay vì lặng lẽ gán sai.
4. Người gán vài nhãn thì vòng dùng được ngay và tốt lên; không ai gán thì vòng vẫn chạy.
5. Lon thật không còn bị dạy thành nền vì bị loại kiểu "ghost".
6. Hàng chờ gán nhãn không phình mãi.

**Không làm**
- Pipeline không gọi agent ở bất kỳ bước nào. Agent chỉ còn là việc lẻ ở giai đoạn đầu, do hoang quyết từng lần (mục 5.9).
- Không cho nhãn máy tự nhận vào kho ảnh màu. Kho ảnh vẫn chỉ nhận câu trả lời có người hoặc agent đứng sau.
- Không deploy backend hay website.
- Không đổi luật của cổng 1 và cổng C.
- Không viết lại vòng train theo kiểu teacher–student (mục 4, hướng 3).
- TH giữ như cũ.

**Thất bại dù chạy**
- Một model mới được phép Put live khi không có thước đo nào chạy trên nó.
- Vòng gán một sản phẩm mới thành một vị cũ và train theo đó.
- Tiệm đổi cách bày, các chỉ số không cần nhãn mất nghĩa, mà vòng vẫn cho bản mới đi tiếp.
- Che xám nhiều tới mức model không còn học nền, và box thừa tăng.
- Một khung người đang chấm dở bị đóng.
- Một bước nào đó chỉ chạy được khi có agent.

## 3. Ràng buộc (đọc từ code, nhánh d19e65c)

- **Khung theo giờ:** `sample_frames` trong `backend/ingest/handler.py`, chạy theo lịch mỗi giờ. Không có công tắc để giảm hay tắt; muốn đổi phải deploy backend.
- **Điều kiện bật một lượt** (`ops/decide.py`): đủ 14 ngày, hoặc đủ 300 nhãn vị sạch mới trên khung TRN, REV, CMP đã xong.
- **Ngày giữ riêng** được rút lúc chặng 2 của lượt trước bắt đầu, rơi vào 1–3 ngày sau đó. Frame của ngày đó không vào tập train hay kho ảnh. Khi lượt kế tới chặng 2, ngày đó đã qua khoảng 11–13 ngày.
- **Chặng 2 chờ gì** (`_launch_wait`): khung REV của lượt xong hoặc tới giờ chốt (21:00 ngày sau đêm đẩy); khung AUD của ngày giữ riêng xong hoặc quá 48 giờ kể từ cuối ngày đó. Với một ngày giữ riêng đã cũ thì không chờ gì.
- **S2 của cổng C cộng dồn** khung AUD và TRN đã xong của mọi ngày giữ riêng đã rút; `s2-check` đòi ít nhất 100 lon biết vị trên tổng đó.
- **`review_cap`** là số khung review tối đa một lượt; 0 cũng chạy được.
- **Khung REV** được đẩy lên với chữ "Right" máy điền sẵn cho lon máy đã chấp nhận, và mang giờ chụp của frame trong đoạn. Câu trả lời trên khung REV chỉ được dùng lại khi khung đã xong.
- **Quyết định của máy** (`auto_label.decide`) và việc viết nhãn (`auto_label_labels.frame_labels`):
  - `accept`: có box;
  - `review`, `masked`: che xám;
  - `drop` (`ghost`, `gallery_none`, `human_not_product`): không viết gì, nên điểm ảnh đó dạy "nền".
  - "ghost" là lon mà cả hai nguồn thấy ở dưới 30% số frame của đoạn.
- **Cổng 1** đo trên đáp án vẽ tay của hai cửa sổ cố định (23/11, 25/11); `coverage` tính cả lon được đưa đi review.
- **Kết luận của một bản chạy song song** (`backend/compare.py`, `backend/model_versions.py`):
  - trạng thái `waiting` chừng nào chưa đủ số ngày, số khung chấm điểm đã chấm và số box khác nhau đã chấm ghi trong tiêu chí của bản đó (mặc định 3 ngày, 30 khung, 0 box);
  - số ngày cũng đếm từ khung đã chấm;
  - Put live được phép khi trạng thái là `better` hoặc `no_difference`;
  - tiêu chí nằm trong `release.json` do vòng viết ra. Với tiêu chí toàn số 0 và không khung nào được chấm, trạng thái là `no_difference`.
- **milk-ops** là bên thực hiện yêu cầu Put live của website, và ghi được bảng audits, bảng model-versions.
- **Cài đặt và danh sách bước được đọc lại mỗi khi một chặng khởi động.** Một lượt đang dở sẽ nhận thay đổi ở các chặng nó chưa chạy.
- **Trang Model** chỉ tính số chất lượng từ khung AUD đã xong. **Dashboard** hiện "N frames to label" = mọi khung đang chờ.

## 4. Các hướng đã cân nhắc

| Hướng | Được | Mất |
|---|---|---|
| Bản 1: agent chấm ngày giữ riêng mỗi chu kỳ | Thước đo bên ngoài luôn mới | Vẫn phụ thuộc agent. hoang bác 02/12 |
| **1. Bộ đề cố định và chỉ số không cần nhãn** (hoang chọn) | Không agent, không cần người | Bộ đề cũ dần; lỗi cả hai nguồn cùng mắc thì không thấy |
| **2. Hướng 1 cộng vài nhãn của người** (hoang chọn) | Bộ đề và kho ảnh được làm mới khi có người | Cần người; không ai làm thì còn hướng 1 |
| 3a. Đặc trưng tự học (DINOv2) thay hoặc thêm vào kho ảnh màu | — | Đã thử 02/12, xem dưới |
| 3b. Train semi-supervised kiểu teacher–student | Có thể dùng ảnh chưa nhãn tốt hơn | Phải viết lại vòng train ngoài ultralytics; không giải quyết việc đo |

**Kết quả thử hướng 3a** (DINOv2 ViT-S/14, cùng 1.193 lon, cùng cách bầu 10 lon gần nhất):
- Một mình nó kém kho ảnh màu: ở độ chắc 0,8 gọi được 57% số lon, đúng 92,8% (màu: 84%, đúng 98,1%).
- Không đọc được Hot (1/4), và kém hơn màu trên các lon vòng để lại cho người (7/10 so với 21/26).
- Làm nguồn thứ ba thì chặn được việc gán nhầm Barbecue (6/61 xuống 0/61), nhưng số lon được gán nhãn giảm từ 843 xuống 538. Điều kiện "không nằm xa mọi vị đã biết" tính bằng màu cũng cho 0/61 mà giữ được 821 lon.
- Kết luận: không đưa DINOv2 vào. Dùng điều kiện tính bằng màu (mục 5.3).

**Hướng 3b** không xây trong phần này. Một phép thử rẻ sẽ làm sau lượt 5 vị (mục 8): dùng model vừa train làm nguồn gán nhãn cho một vòng train nữa, rồi so trên bộ đề cố định. Mỗi chu kỳ của vòng chậm vốn làm đúng việc đó, cách nhau 14 ngày.

## 5. Thiết kế

### 5.1 Toàn cảnh

```
giai đoạn đầu (tới 04/12): agent chấm ngày giữ riêng 03/12 → bộ đề cố định được chốt (5.2)

mỗi chu kỳ, không agent, không cần người:

chặng 1 (đêm đầu)
  gom frame → chia đoạn → kho ảnh màu → tự gán nhãn, lon "lạ" không được nhận (5.3) → cổng 1
  → đẩy tối đa 5 khung review cho người nào muốn chấm (5.5)
        │ chờ tới 21:00 hôm sau; không ai chấm thì đi tiếp
        ▼
chặng 2 (đêm kế)
  viết nhãn (lon "ghost" che xám, 5.4) → tập train → train
  → cổng C trên bộ đề cố định (5.2)
  → kiểm không cần nhãn trên ngày giữ riêng mới nhất (5.6)
        │
        ├─ qua cả hai: bản mới chạy song song ≥ 3 ngày → so không cần nhãn (5.7)
        │              ├─ đạt: trang Model cho phép Put live → team_admin bấm
        │              └─ không đạt: bản đó dừng, có số
        └─ trượt, hoặc tiệm trông khác đi: dòng "Stopped" có số và lý do

mỗi ngày: milk-ops đóng khung chờ quá hạn (5.8)
```

### 5.2 Bộ đề cố định

- Bộ đề gồm:
  - S1: 10 keyframe vẽ tay của hai cửa sổ giữ riêng, 126 lon biết vị;
  - S2: khung AUD và TRN đã chấm của các ngày giữ riêng. Sau lần chấm ngày 03/12 (sáng 04/12, kế hoạch Barbecue), S2 có khoảng 130 lon biết vị.
- **Không cần sửa code:** S2 vốn cộng dồn mọi ngày giữ riêng đã chấm. Khi các ngày giữ riêng về sau không ai chấm, cổng C tự động đo trên đúng bộ đề này.
- Bộ đề chỉ lớn lên khi có người chấm khung của một ngày giữ riêng (5.5), hoặc khi hoang quyết một đợt chấm lẻ (5.9).
- Giới hạn, nói thẳng:
  - bộ đề chụp tiệm ở 23/11, 25/11 và 03/12. Tiệm đổi cách bày thì nó cũ đi; việc phát hiện điều đó là của mục 5.6;
  - Hot có ít lon (5 ở S1), nên luật "từng vị" của cổng C chưa xét Hot.
- 259 lon trên khung AUD của các ngày khác không vào bộ đề: frame liền kề của chúng nằm trong tập train, nên đo trên đó sẽ đẹp hơn thật.

### 5.3 Lon "lạ" không được tự nhận

- Thêm một điều kiện vào luật chấp nhận của máy: lon mà màu nằm xa mọi vị trong kho ảnh thì không được `accept`; nó thành `review` với lý do mới (ví dụ `far`), nên bị che xám nếu không ai quyết.
- **Định nghĩa dùng chung cho mục này, 5.6 và 5.7** (đúng như các script đo ngày 02/12):
  - **đặc trưng màu** của một ảnh cắt là `slide_gallery.colour`; **độ giống** là tích vô hướng của hai đặc trưng;
  - **10 lon gần nhất** là 10 ảnh cắt trong kho có độ giống cao nhất, kể cả ảnh mang nhãn "none";
  - **độ gần** của một ảnh cắt là trung bình độ giống với 10 ảnh đó;
  - **ngưỡng "xa"** của một kho ảnh là phân vị 5% của độ gần, tính cho từng ảnh cắt mang nhãn vị trong kho so với các ảnh của ngày khác;
  - một ảnh cắt là **lạ** khi độ gần của nó dưới ngưỡng;
  - kho ảnh **gọi được** một ảnh cắt khi `slide_gallery.read` nêu một vị và phần phiếu của vị đó từ 0,8 trở lên.
- **Trong luật chấp nhận, vốn làm theo đoạn:** một lon là lạ khi đặc trưng màu trung bình của nó trên đoạn là lạ.
- Số đo 02/12: điều kiện này đưa số lon Barbecue bị gán nhầm từ 6/61 về 0/61, và bỏ 22 trong 843 lon vị cũ.
- Phép đo 02/12 dùng một cách bầu gần như `read` (không có hai điều kiện số phiếu tối thiểu và số ảnh tối thiểu của `read`). Vì vậy các ngưỡng ở 5.6 được đo lại bằng đúng định nghĩa trên trước khi bật.
- Cổng 1 chạy với luật mới như mọi lần. `coverage` tính cả lon `review`, nên không tụt vì điều kiện này.

### 5.4 Lon "ghost" được che xám

- Khi viết nhãn, một lon bị `drop` vì lý do `ghost` được che xám: ở box của nó trên frame nào máy thấy nó, còn không thì ở box trung vị của nó.
- **Phần che của lon ghost không bao giờ đè lên box của một lon có nhãn trên cùng frame.** Chỗ chồng lên nhau thì giữ nguyên ảnh, để lon có nhãn không bị xoá mất một phần.
  Từ 17/12/2026 luật này áp cho mọi vùng xám (auto-label 5.6).
- `gallery_none` và `human_not_product` giữ nguyên là nền.
- Quyết định, hàng chờ và các số của cổng 1 không đổi. Chỉ file nhãn đổi.
- **Đo trước khi bật**, trên đề xuất đã lưu của các ngày 22/11–01/12:
  - số lon ghost mỗi đoạn;
  - phần vùng Slide bị che xám mỗi frame, trước và sau;
  - số box trung vị của lon ghost chồng lên box của lon có nhãn.
  - Nếu sau thay đổi, frame trung vị bị che quá một phần ba vùng Slide thì dừng và báo hoang.
- Thước đo sau khi bật: box thừa trên S1 của cổng C (ngưỡng 0,3 mỗi frame đã có).
- Chỗ hở còn lại: lon mà vòng không có trong sổ (5 trong 120) vẫn là nền.

### 5.5 Vài nhãn của người (hướng 2)

- `review_cap` đổi từ 20 xuống 5. Năm khung là khoảng 20–30 lon cần hỏi, 5–10 phút gán.
- **Thứ tự hàng chờ đổi:** đoạn có lon "lạ" (5.3) đứng trước, đoạn nhiều lon lạ hơn đứng trên; sau đó mới tới thứ tự hiện nay, theo số lon chưa quyết. Hiện nay hàng chờ chỉ xếp theo số lon chưa quyết, nên với 5 khung, lon của một sản phẩm mới có thể không bao giờ tới tay người.
- Không ai chấm trước giờ chốt thì lon chưa quyết bị che xám và lượt đi tiếp, như hiện nay.
- Câu trả lời của người trên khung review, khung dạy, khung so sánh được dùng đúng như hiện nay: quyết định lon, vào kho ảnh, đếm cho điều kiện 300 nhãn.
- **Làm mới bộ đề:** người chấm khung AUD và TRN của ngày giữ riêng mới nhất thì ngày đó tự vào S2. Khung của ngày giữ riêng mới nhất được giữ trong hàng chờ cho tới khi ngày giữ riêng kế được rút (5.8).
- Hai cách đánh dấu để người gán biết khung nào đáng làm trước (tên khung REV, và khung của ngày giữ riêng) cần sửa website, nên để sau (mục 8).

### 5.6 Kiểm không cần nhãn ở chặng 2 (bước mới, sau khi train)

Mục đích: đo bản mới trên một ngày nó chưa từng thấy, không cần nhãn, và nhận ra khi tiệm đã khác tới mức phép đo mất nghĩa.

- **Ngày được dùng:** ngày giữ riêng mới nhất (rút sau lượt train trước). Frame của nó không ở trong tập train hay kho ảnh.
- **Cách đo:** trên các frame ban ngày của ngày đó, lấy mẫu trải đều (cỡ mẫu do người làm chọn), chạy bản live và bản mới qua cùng đường đếm như cổng C. Với mỗi box Slide có tên của một bản:
  - kho ảnh của lượt đọc màu box đó: gọi được một vị (độ chắc từ 0,8) hay không;
  - box có "xa mọi vị đã biết" theo 5.3 hay không.
- **Bốn con số cho mỗi bản:**
  - **đọc được:** phần box mà kho ảnh gọi được vị;
  - **cùng vị:** trong các box đó, phần mà vị của bản trùng vị của kho ảnh;
  - **lạ:** phần box nằm xa mọi vị đã biết;
  - số box Slide mỗi frame.
- **Luật** (ngưỡng khởi đầu lấy từ số đo 02/12, xem mục 6):

| Điều kiện | Khi không đạt |
|---|---|
| Có ít nhất 100 box kho ảnh gọi được vị, ở bản live | dừng: "không đo được ngày <ngày>" |
| "Đọc được" của bản live từ 70% trở lên | dừng, báo động **tiệm trông khác kho ảnh** |
| "Lạ" của bản live không quá 10% | dừng, báo động **có thể có sản phẩm mới** |
| "Cùng vị" của bản mới không thấp hơn bản live quá 2 điểm | dừng: bản mới kém hơn |

- Khi dừng, lượt kết thúc với dòng "Stopped" kiểu "possible new product: 14% of Slide boxes on 2026-12-17 match no known flavour (limit 10%)". Mọi số được ghi vào sổ của lượt.
- Hai báo động không tự hết. Cách gỡ là việc của người: chấm vài khung (5.5) để kho ảnh học cách bày mới, thêm sản phẩm vào danh mục như đã làm với Barbecue, hoặc một đợt chấm lẻ (5.9).
- **Đo trước khi bật:** tính bốn con số này cho từng ngày 22/11–03/12 với bản live, và đặt chúng cạnh những gì đã biết về các ngày đó (26/11 đổi cách bày; Barbecue có mặt suốt). Nếu ngưỡng khởi đầu không tách được ngày xấu khỏi ngày thường thì báo hoang kèm ngưỡng đề xuất, trước khi bật luật.
- Giới hạn: "cùng vị" không thấy được lỗi mà model và kho ảnh cùng mắc. Bộ đề cố định (5.2) và luật "lạ" là hai lớp chặn còn lại.

### 5.7 Bản chạy song song: kết luận không cần khung đã chấm

- Một bản do vòng tạo ra chạy song song ít nhất 3 ngày như hiện nay.
- Sau 3 ngày, milk-ops tính bốn con số của 5.6 cho bản live và bản mới trên các frame đã gom của những ngày đó, với cùng bốn luật.
  - Đạt: trang Model cho phép Put live. team_admin bấm; milk-ops thực hiện như hiện nay.
  - Không đạt: bản đó bị dừng, dòng "Stopped" ghi số.
- **Cách mở nút Put live mà không deploy backend:**
  - bản được đăng ký với tiêu chí mặc định như hiện nay, nên trong 3 ngày đầu trang Model ghi nó đang chờ đủ ngày và đủ khung đã chấm;
  - khi phép so không cần nhãn đạt, milk-ops ghi lại tiêu chí trên dòng của bản đó thành toàn số 0. Backend khi ấy cho trạng thái `no_difference`, và nút Put live mở;
  - dòng đó giữ tiêu chí ban đầu và bốn con số của phép so, để về sau biết bản lên live nhờ đâu.
- **Nếu có người chấm khung trong thời gian đó,** kết luận theo câu trả lời của người vẫn được tính như hiện nay: đủ khung thì có kết luận sớm, và kết luận `worse` chặn Put live dù các chỉ số không cần nhãn đạt.
- **Bản đạt mà chưa ai bấm Put live** thì vòng chờ: không lượt train mới nào bắt đầu khi còn một bản đang chờ quyết định (luật hiện có). Vòng không tự đưa bản nào lên live và không tự bỏ bản nào đã đạt.
- Bản do người tạo bằng tay (không qua vòng) giữ tiêu chí mặc định như hiện nay.

### 5.8 Đóng khung chờ quá hạn

- Mỗi ngày một lần, milk-ops đặt `skipped` cho khung đang chờ, theo các luật sau.
- **Khung AUD và TRN**, khi đủ cả bốn điều:
  1. frame của khung được chụp hơn 3 ngày trước (ngày theo giờ Việt Nam);
  2. ngày đó không phải ngày giữ riêng mới nhất;
  3. khung không thuộc khoảng thời gian của một bản đang chạy song song mà phép so ở 5.7 chưa có kết quả;
  4. chưa ai đụng tới khung: câu trả lời vẫn rỗng như lúc khung sinh ra, và không có dấu nào của người hay agent.
- Khung của một ngày giữ riêng cũ (không còn là ngày mới nhất) theo đúng bốn điều trên, nên được đóng khi ngày giữ riêng kế được rút.
- **Khung REV**, khi đủ cả hai điều:
  1. đã quá 3 ngày kể từ giờ chốt của lượt đã đẩy nó;
  2. chưa ai đụng tới khung: câu trả lời vẫn chỉ là các chữ "Right" máy điền sẵn.
- **Khung CMP** theo điều 1, 3 và 4 của khung AUD và TRN: chỉ đóng sau khi phép so của bản đó đã có kết quả.
- Khung bị đóng ghi thêm ai đóng (`milk-ops`), lúc nào và lý do.
- Lệnh ghi có điều kiện: trạng thái vẫn là chờ và câu trả lời không đổi từ lúc đọc.
- Lần chạy đầu sẽ đóng số khung tồn. Trước lần đó phải có một bản chạy thử liệt kê các khung, và hoang OK.
- Tắt được bằng một dòng cấu hình.
- Kết quả: hàng chờ dừng ở khoảng 130 khung (ba ngày gần nhất và ngày giữ riêng mới nhất). Trong mấy ngày một bản chạy song song chưa có kết quả, hàng chờ cao hơn, thêm khoảng 40 khung mỗi ngày, rồi về lại mức đó.

### 5.9 Agent ở giai đoạn đầu

- Lần chấm ngày 03/12 vào sáng 04/12 (kế hoạch Barbecue, Task 16) là lần chấm cuối theo kế hoạch. Nó chốt bộ đề cố định.
- Sau đó không bước nào của pipeline gọi agent. Các script của lượt 02/12 ở lại chỗ cũ, ngoài repo.
- Một đợt chấm lẻ về sau (làm mới bộ đề sau khi tiệm đổi, hay thêm sản phẩm) là quyết định của hoang từng lần, không nằm trong vòng.

### 5.10 Điều kiện bật, và người xem thấy gì khác

- **Điều kiện bật một lượt** không đổi: theo lịch 14 ngày; sớm hơn khi có người gán đủ 300 nhãn vị sạch.
- **Trang Model:** các số chất lượng chỉ có dữ liệu mới khi có người chấm khung AUD. Dòng "Stopped" có thêm các lý do của 5.6 và 5.7.
- **Dashboard:** dòng "N frames to label" dừng ở khoảng 130.

### 5.11 Cài lên HUYHOANG

- **Chỉ cài khi không có lượt nào đang dở,** vì cài đặt và danh sách bước được đọc lại mỗi chặng. Với lượt 5 vị của kế hoạch Barbecue, nghĩa là chờ nó kết thúc hẳn: qua cổng hoặc dừng. Lượt đó chạy trọn theo kế hoạch của nó, với `review_cap` 20.
- Một bản đang chạy song song không cản việc cài. Bản đó giữ tiêu chí nó được tạo ra cùng; nếu khi ấy chưa ai chấm khung, hoang quyết riêng cho bản đó.
- Cập nhật bản clone bằng git bundle, khởi động lại `milk-ops`. Worker không bị đụng tới.
- Hai phép "đo trước khi bật" (5.4, 5.6) làm trước khi cài, trên dữ liệu đã có.
- Mỗi bước trên live cần hoang OK.

## 6. Ai quyết gì

**hoang quyết (02/12):**
- Pipeline lâu dài không có agent; agent chỉ dùng ở giai đoạn đầu.
- Hướng 1 và 2 cho pipeline; thử hướng 3.

**Claude tự quyết** (hoang đổi được):
- Bộ đề cố định là S1 cộng các ngày giữ riêng đã chấm, không gồm 259 lon trên khung AUD của ngày thường.
- Điều kiện "lon lạ" tính bằng màu, ngưỡng ở phân vị 5% của kho ảnh; không dùng DINOv2.
- Chỉ che xám kiểu loại `ghost`; ngưỡng dừng khi đo che xám là một phần ba vùng Slide ở frame trung vị.
- Phần che của lon ghost không đè lên box của lon có nhãn.
- `review_cap` 5; đoạn có lon lạ đứng đầu hàng chờ review.
- Kiểm không cần nhãn: bốn con số, bốn luật; ngưỡng khởi đầu 100 box, 70%, 10%, 2 điểm; đo lại trên 22/11–03/12 trước khi bật.
- Bản chạy song song:
  - so không cần nhãn sau 3 ngày bằng cùng các luật;
  - nút Put live mở bằng cách milk-ops ghi lại tiêu chí của bản đó sau khi đạt;
  - kết luận `worse` từ câu trả lời của người vẫn chặn;
  - bản đạt mà chưa ai bấm thì vòng chờ, không tự lên live và không tự bỏ.
- Đóng khung chờ: 3 ngày; ngày giữ riêng mới nhất được giữ; khung REV tính từ giờ chốt; khung của một bản chạy song song được giữ tới khi phép so có kết quả; milk-ops làm, không sửa backend.
- Kho ảnh màu không nhận nhãn máy.
- Cài sau khi lượt 5 vị kết thúc hẳn.
- Không đưa script chấm của agent vào repo.

## 7. Để người làm tự quyết

- Tên lý do mới của lon "lạ"; chỗ tính và lưu ngưỡng của nó trong kho ảnh.
- Bước 5.6 đứng ở đâu trong chặng 2 (gộp vào bước cổng hay tách riêng), cỡ mẫu frame, mã thoát nào cho ra dòng "Stopped".
- Cách milk-ops lấy frame và tính các con số cho 5.7; tên các trường giữ tiêu chí ban đầu và kết quả phép so trên dòng của bản.
- Tên các trường ghi khi đóng khung; giờ chạy việc đóng khung; cách nhận ra một khung "chưa ai đụng tới" từ các trường đang có.
- Câu chữ của các dòng "Stopped".
- Cách viết test: pytest; moto cho AWS.

## 8. Để sau

- Thử hướng 3b sau lượt 5 vị: một vòng train nữa với model mới làm nguồn gán nhãn, ngoài vòng, không đưa gì lên live; so trên bộ đề cố định.
- Hiện các chỉ số không cần nhãn theo ngày lên trang Model, và đánh dấu khung đáng chấm trước (cần deploy website và backend).
- Một bộ đọc vị đọc được Hot (kho ảnh màu chỉ gọi được 1/9 lon Hot).
- Cho nhãn máy tự nhận vào kho ảnh màu, khi có số đo cho thấy kho ảnh cũ đi.
- Giảm số khung sinh mỗi giờ ngay ở backend.
