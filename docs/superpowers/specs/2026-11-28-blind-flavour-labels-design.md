# Chọn vị khi không thấy tên model gợi ý (gán nhãn mù): thiết kế

Ngày 28/11/2026. Trạng thái: hoang chọn phương án B ngày 28/11 (*"B cứ làm"*): khung chấm điểm và khung huấn luyện
đều không hiện tên vị. Các quyết định về cách làm dưới đây là của tôi (hoang nhường phần đó); hoang chưa đọc bản này.

Liên quan:
- `2026-11-23-model-quality-page-design.md` mục 5: bốn câu trả lời (`correct`, `wrong_sku`, `not_product`,
  `out_of_scope`).
- `2026-11-27-operations-loop-design.md`: chạy song song (hộp "?" của khung so sánh), phần 3 (khung kiểm tra, độ
  đồng thuận), phần 4 (huấn luyện lại bằng nhãn thật).

## 1. Vì sao làm

- Từ 23 đến 28/11, trên hộp Slide, câu trả lời trùng với tên model gợi ý 89% (người gán nhãn thứ nhất) và 86% (người
  thứ hai). Tôi soi bằng mắt 9 hộp "Cheese" đã được xác nhận: 7 hộp là lon Original ("NGUYÊN BẢN").
- Lỗi đổi theo giờ: hộp "Cheese" bị sửa nhiều lúc 16–20 h, hộp "Hot" lúc 12–16 h.
- Người gán nhãn thấy tên model đề nghị và hay bấm "Right". Vì vậy ba thứ đang nghiêng về phía model:
  - độ chính xác đặt tên trên trang Model;
  - kết luận của lần chạy song song, tức điều kiện để bấm Put live;
  - dữ liệu mà phần 4 sẽ học. Học trên nhãn đó thì model mới học luôn lỗi cũ.
- hoang chọn B: mọi khung đều gán mù, kể cả khung huấn luyện, dù tốn thêm thời gian của người gán nhãn.

## 2. Mục tiêu, không làm, thất bại

**Mục tiêu**
- Trên mọi khung mở trong labeller, hộp nào mang tên một sản phẩm có "anh em" cùng nhãn hàng thì hiện không tên.
  "Anh em" là sản phẩm khác cùng `brand` và `category` trong SKU master, tính sau khi gộp. Người gán nhãn chọn vị mình
  thấy.
- Mọi chỗ đọc câu trả lời vẫn đọc như hôm nay, không phải sửa: số liệu trang Model (`audit_scoring`), kết luận chạy
  song song (`compare`), độ đồng thuận và khung kiểm tra của phần 3 (`label_agreement`, `label_checks`), bản xuất cho
  auto-label, và dữ liệu huấn luyện của phần 4.
- Mỗi câu trả lời cho trên một hộp không tên đều được đánh dấu, để sau này so được với các câu trả lời cũ (có gợi ý).
- Chọn vị phải nhanh: có phím chọn vị trực tiếp, chọn xong tự sang hộp kế.

**Không làm**
- Không gán lại khung cũ. Không đổi luật đếm (rule B giữ nguyên, `LABEL_RULE` giữ "B").
- Không đổi worker, ingest hay cách chọn khung.
- Thêm người gán nhãn là việc của team, không thuộc bản này.

**Thất bại nếu**
- Tên model lọt tới trình duyệt cho một hộp không tên, ở bất cứ chỗ nào: khoá của hộp, bảng Per SKU, hay câu trả lời
  cũ được điền sẵn.
- Một con số trên trang Model hoặc của lần chạy song song đổi nghĩa.

## 3. Các cách đã cân nhắc

- **A. Đánh dấu lúc tạo khung (ingest).** Khoá "không tên" được ghi cố định vào `ai_boxes_json`. Nhược điểm: các
  khung đang chờ lúc triển khai vẫn hiện tên, và phải sửa thêm ingest.
- **B. Quyết định lúc trả khung cho trình duyệt (API). Đây là cách chọn.** API giấu tên khi trả khung, rồi đổi câu
  trả lời khi lưu. Chỉ sửa một chỗ, và có hiệu lực ngay với mọi khung đang chờ, kể cả khung kiểm tra `CHK-` của phần 3.
  Dữ liệu lưu trong bảng audits giữ nguyên hình dạng.
- **C. Trình duyệt tự giấu tên.** Tên vẫn tới trình duyệt (xem được trong devtools). Lúc lưu, trình duyệt cũng không
  thể so câu chọn với tên mà nó không được biết. Loại.

## 4. Thiết kế

### 4.1 Nhóm sản phẩm giống nhau

- Đầu vào: các dòng SKU master có `model_alias`. Nhãn nào thiếu trong master thì lấy từ bảng alias mặc định
  (`DEFAULT_ALIAS_MAP`), giống cách `_choices_of` lấy tên.
- Bỏ các dòng `is_active` false và các dòng có `merged_into`, rồi nhóm theo cặp (`brand`, `category`).
- Nhóm có từ 2 nhãn trở lên là **nhóm không tên**. Thứ tự trong nhóm là thứ tự tên sản phẩm (`sku_id`).
- Với danh mục hiện nay: Slide có 4 nhãn, Vinamilk 10. TH chỉ còn `TMP-MLK-TH-00` (hai dòng TH kia đã gộp vào nó),
  nên hộp TH vẫn hiện tên.

### 4.2 Khi trả khung cho trình duyệt

Áp dụng cho `GET /model/audits/{id}`, và cho phần trả về của PUT (lưu) và skip.
- Hộp có tên thuộc một nhóm không tên, và chưa phải hộp "?", được trả thành: `sku_id: null`, `needs_flavour: true`,
  `look_alikes: [các nhãn của nhóm]`. Labeller đã xử lý hộp "?" (không có nút Right, phải chọn vị), nên bản website
  cũ vẫn dùng được, chỉ thiếu phím nhanh.
- Hộp "?" sẵn có của khung so sánh được thêm `look_alikes`: hợp các nhóm của tên mà hai bản model đặt. Phần này tính
  trước khi bỏ ba khoá riêng (`src`, `live_sku`, `cand_sku`). Với tên đứng một mình, nhóm của nó là chính nó.
- Không có khoá nào mang tên bị giấu.

### 4.3 Câu trả lời đã lưu khi mở lại khung

- Với hộp không tên, chỉ trả lại các câu trả lời đã lưu kèm `blind: true`. Câu `correct` (blind) được trả về dưới
  dạng `wrong_sku` + `true_sku_id` = tên. Đó chính là vị người đó đã chọn, nên không lộ gì mới.
- Câu trả lời cũ không có `blind` (cho lúc còn thấy tên) không được điền sẵn. Mở lại khung cũ thì phải chọn lại vị.

### 4.4 Khi lưu (PUT)

Kiểm tra như hôm nay (`validate_labels`), rồi xử lý từng câu trả lời theo thứ tự:
1. `wrong_sku` có `true_sku_id` trùng tên model của hộp thì lưu thành `correct` (model đặt đúng tên). Labeller hôm
   nay không cho chọn tên của chính hộp trong ô "What is it really?", nên trên hộp có tên trường hợp này không xảy ra.
2. Câu trả lời trên hộp không tên mà trình duyệt gửi khác `correct` thì được thêm `"blind": true`. Đánh dấu dựa trên
   việc trình duyệt gửi gì, không dựa vào câu đã đổi ở bước 1.
3. Câu `correct` trên hộp không tên chỉ đến được khi trình duyệt đã thấy tên (ví dụ công tắc đang tắt). Câu đó được
  lưu như thường, không có `blind`.

### 4.5 Công tắc

- Biến môi trường `LABEL_BLIND_FLAVOURS` của Lambda API. Không đặt thì coi như bật.
- Đặt "0" thì tắt: mọi hộp hiện tên như trước. Bước 4.4(1) vẫn chạy.
- Đổi công tắc cần một change set của backend.

### 4.6 Labeller (website)

- Hộp "?" có `look_alikes` thì có một nút cho mỗi vị, kèm phím Q W E R T Y U I O P theo đúng thứ tự đó.
  - Bấm phím là chọn vị cho hộp đang sáng, rồi chuyển sang hộp kế chưa chấm.
  - Danh sách đầy đủ vẫn ở ô chọn, cho trường hợp thấy sản phẩm khác.
  - Phím 3 (Not our SKU) và 4 (Out of scope) giữ như cũ.
- Bảng Per SKU: khung nào có hộp "?" thì bảng chỉ hiện cột Truth, bỏ cột Model và màu đỏ. Lý do: cột Model chỉ đếm
  được những hộp có gợi ý, nên nó sẽ báo sai cho người gán nhãn.
- Thêm dòng hướng dẫn (tiếng Anh như phần còn lại của website): *"Products that come in several flavours show no
  name: pick the flavour you see (keys Q, W, E…)."*
- Nút "Mark the rest right" vốn đã bỏ qua hộp "?", nên tự nó không đụng tới hộp không tên.

### 4.7 Ảnh hưởng tới số liệu

- Trang Model sẽ trộn câu trả lời cũ (có gợi ý) và mới (không tên) trong khoảng ngày đang xem. Sau 7 hoặc 14 ngày
  thì chỉ còn câu trả lời mới.
- Một bản thử chạy song song bắt đầu sau khi triển khai chỉ có câu trả lời mới.

### 4.8 Phóng to hộp đang chọn (thêm ngày 28/11, sau lần chấm thử)

**Vì sao.** Tôi chấm thử khung `AUD-CAM-S01-A-20261127-17` trên labeller mới, chạy cục bộ, không lưu lên live.
- Phần tốn công nhất là nhìn rõ lon, không phải bấm phím. Ở độ phóng của labeller, lon chỉ rộng khoảng 25–40 px:
  thấy được màu nhưng không đọc được chữ "NGUYÊN BẢN" hay "PHÔ MAI". Nắp ở hàng sau thì phải phóng to mới đoán được.
- Cả 8 hộp TH của khung đó nằm dưới lớp che người trong ảnh đã lưu, nhưng nhìn ở độ phóng đó thì không nhận ra.
- Có ba đề xuất. hoang giao tôi chọn cái có tác dụng tốt nhất (*"bạn chọn đề xuất có tác dụng tốt nhất"*).
- Tôi chọn phóng to hộp đang chọn vì: nó giúp mọi hộp trên mọi khung, cả tốc độ lẫn độ chính xác; nó chỉ sửa website;
  và nó cho thấy luôn hộp nào nằm dưới lớp che.
- Hai đề xuất còn lại chưa làm: tên vị ngắn trên nút, và đánh dấu hộp nằm dưới lớp che (việc này cần worker lưu vùng
  đã che).

**Thiết kế.**
- Ở đầu panel bên phải có một ô phóng to hộp đang sáng (hộp mà các phím đang chấm). Ô dính ở đầu panel khi cuộn danh
  sách, và đổi theo khi phím hay cú click chuyển sang hộp khác.
- Hộp nào cũng có ô này, không chỉ hộp không tên.
- Vùng hiện trong ô: hộp, cộng thêm mỗi phía 1/5 cạnh dài của hộp. Mỗi chiều ít nhất 80 px khung, để hộp TH bé vẫn
  thấy được xung quanh. Vùng được giữ trong khung ảnh: dời vào khi chạm mép; chiều nào lớn hơn khung thì cắt bằng
  khung.
- Ô dùng chính ảnh khung đang mở, không tải thêm gì. Viền hộp được vẽ theo màu của câu trả lời hiện tại.

## 5. Kiểm thử

- Backend, mức đơn vị: cách nhóm (gộp, ngừng bán, alias mặc định, nhóm một nhãn); cách trả hộp; cách đổi câu trả lời
  khi lưu; cách điền sẵn khi mở lại.
- Backend, qua moto:
  - `GET` không chứa tên bị giấu ở bất cứ đâu trong JSON (tìm theo chuỗi);
  - lưu vị trùng tên model thì được `correct` + `blind`, khác tên thì được `wrong_sku` + `blind`;
  - mở lại khung thì được điền sẵn đúng, câu trả lời cũ không được điền;
  - khung kiểm tra `CHK-` cũng không hiện tên;
  - khung so sánh vẫn cho đúng kết quả của `compare.tally`;
  - công tắc tắt thì như trước.
- Frontend: phím chọn vị và bảng Per SKU.
- Các test cũ đang chờ tên `hot160` hiện ra trên trình duyệt được sửa theo hành vi mới. Mỗi chỗ sửa ghi rõ vì sao.

## 6. Triển khai

- Nhánh `feat/blind-flavour-labels`, tách từ `feat/shelf-not-in-view` (d58e157).
- Triển khai sau khi phần 1 đóng, sau phần 3 và shelf-not-in-view, và khi hoang đồng ý. Gồm backend (code Lambda API)
  và website. Không đụng worker.
- Thứ tự backend và website trước sau đều được:
  - website mới với backend cũ: không hộp nào mất tên;
  - website cũ với backend mới: hộp không tên hiện như hộp "?", chỉ thiếu phím nhanh.

## 7. Để lại cho người build

- Tên module và tên hàm, chữ cụ thể trên giao diện (ngoài dòng hướng dẫn ở 4.6), cách vẽ nút chọn nhanh.
