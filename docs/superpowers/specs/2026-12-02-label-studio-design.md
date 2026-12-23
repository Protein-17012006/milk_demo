# Label studio — thiết kế

Ngày viết: 02/12/2026. Nhánh `feat/label-studio`, cắt từ `feat/self-labelling` (57224b4).

Tài liệu này mô tả một nơi label mới trên website: hệ thống nhớ câu trả lời của người trong ngày, chỉ hỏi những chỗ mới hoặc đã đổi, và cho thấy mỗi câu trả lời làm được gì. Người đọc là người sẽ lập kế hoạch xây; họ không hỏi lại được người viết.

Chữ "hoang quyết" đánh dấu điều hoang đã nói hoặc đã duyệt. Chữ "tôi chọn" đánh dấu lựa chọn của người viết, hoang sửa được.

## 1. Vì sao làm

- hoang (02/12): muốn một "label studio", nơi nhân viên label tiện và dễ.
- Điều duy nhất làm hoang khó chịu khi chấm (lời hoang): một khung "lặp đi lặp lại cùng 1 vấn đề mà không có gì quá khác biệt, cũng như không tạo ra bất cứ hiệu quả nào mà chỉ lãng phí thời gian và công sức".
- Sau khi xem bản thử (lời hoang): giao diện "vẫn giữ nét cũ nên dễ sài và đã tối ưu thao tác tốt hơn"; điều quan trọng là "độ hiệu quả của pipeline label tự động và cách hiển thị frame label mà có thể tạo ra giá trị hiệu quả khi label".
- Thực tế trong code hôm nay:
  - mỗi giờ mở cửa, `ingest.sample_frames` đưa vào hàng chờ một khung chấm điểm (AUD) và một khung huấn luyện (TRN) cho mỗi camera, dù kệ có đổi hay không;
  - trình label (`frontend/components/model/AuditLabeler.tsx`) mở mỗi khung từ con số không: không nhớ câu trả lời của cùng lon đó ở khung trước;
  - trước 30/11 chưa model nào được train từ nhãn trên web;
  - từ 29/11 đến sáng 02/12 không ai label trên web.

### Số đo (02/12, trên nhãn đã lưu 22/11–02/12)

Luật thử: một hộp "giữ được" câu trả lời khi trong cùng ngày, cùng camera, đã có một lon được trả lời ở **cùng chỗ** (hai hộp chồng nhau từ một nửa trở lên, IoU ≥ 0,5) và **cùng màu** (tích vô hướng của hai đặc trưng màu `slide_gallery.colour` ≥ 0,755). Đây là luật dùng lại quyết định của vòng tự gán nhãn (`training/store_view/auto_label_reuse.py`).

| Điều đo | Kết quả |
|---|---|
| Hộp giữ được câu trả lời, theo ngày | 82–88% |
| 8 khung sau khung đầu ngày 30/11 (104 hộp) | 14 hộp cần người; 4 khung không có gì mới |
| Câu giữ trùng câu đã lưu, agent chấm cả hai lần (1.386 hộp) | 91,1%; đổi vị 0,4%; "có tên" ↔ "không nhìn ra" 8,5% |
| Câu giữ trùng câu đã lưu, người chấm cả hai lần (75 hộp) | 93,3%; đổi vị 5,3% (4 hộp); mẫu nhỏ |
| Một bên người, một bên agent (692 hộp) | lệch khoảng 23% |
| Lon có câu trả lời ở khung trước mà khung sau không có hộp ở chỗ đó (157 khung) | 210 lần: 1,3 lần mỗi khung, ở 41% số khung; người chấm chỉ đánh dấu 5% số đó là lon sót |

- Phần lệch chủ yếu là ranh giới "nhìn ra hay không"; lệch giữa người và agent là hai bên chấm khác nhau, không phải lỗi của việc giữ.
- Số đo dùng ảnh đã lưu (đã che mờ riêng tư). Khi chạy thật, màu được tính trên ảnh trước khi che (mục 5.1), nên phải đo lại trước khi bật (mục 5.9).
- Phép đo không nói bên nào đúng. Bước hỏi lại (mục 5.4) đo điều đó khi chạy thật.

## 2. Mục tiêu, không làm, thất bại dù chạy

**Mục tiêu**

1. Người chấm không bị hỏi lại điều họ đã trả lời trong ngày cho cùng một lon.
2. Khung không có gì mới không tới tay người.
3. Việc được đưa ra theo thứ tự có ích, mỗi việc ghi nó làm được gì và tốn bao nhiêu câu trả lời.
4. Người chấm thấy câu trả lời của mình đã làm gì.
5. Thao tác trên một khung gọn hơn hôm nay nhưng giữ nét quen.
6. Mọi nơi đang đọc nhãn (trang Model, so sánh bản song song, vòng chậm) tiếp tục chạy.

**Không làm**

- Bố cục cho điện thoại (hoang quyết: "chắc chắn sẽ không làm trên điện thoại").
- Hướng dẫn nhiều lớp, bài kiểm tra đầu vào (hoang quyết: nhóm chỉ trực tiếp; trên màn hình chỉ cần vài dòng mô tả).
- Vẽ khung cho lon sót: lon sót vẫn là một điểm kèm tên.
- Đổi luật lấy mẫu mỗi giờ hai khung.
- "Bảng đáp án cả kệ" (hướng 3, mục 4).
- Đổi luật của vòng chậm, ngoài một việc nhỏ ở mục 5.8.
- Ghi nhận hành vi sử dụng (hoang, 26/11: không đo để lấy dữ liệu). Các con số ở mục 5.6 đều tính từ nhãn đã lưu.
- Agent ở bất kỳ bước nào (hoang, 02/12).

**Thất bại dù chạy**

- Một câu trả lời do hệ thống giữ lại được trình bày như thể người vừa trả lời.
- Một khung được đóng mà trong đó có hộp chưa từng được ai trả lời.
- Người chấm thấy tên vị do model đoán trên các sản phẩm trông giống nhau (luật ẩn tên 28/11 phải giữ).
- Số liệu trang Model đổi nghĩa mà không ai được báo.
- Không phân biệt được trong dữ liệu câu nào người trả lời, câu nào được giữ lại.

## 3. Ràng buộc

- **Lambda:** tài khoản bị giới hạn 10 hàm, nên không thêm hàm mới; thêm đường dẫn vào Lambda API đang có. Lambda là Python 3.12 thuần, không có thư viện ảnh.
- **Deploy backend:** bằng change set như các lần trước; không dùng `--tags`.
- **Máy đọc (worker):** chạy trên HUYHOANG, mã ở `server/milk/`, đang phục vụ Dashboard. Mọi thay đổi ở đó phải nhỏ, tắt được, và không làm đổi kết quả đếm.
- **Ảnh lưu đã che mờ:** khung trong bucket phân tích đã qua che riêng tư. Worker có ảnh gốc tại lúc đọc (`counter.py`, "On the original frame, before any blur").
- **Liên kết ảnh hết hạn sau 15 phút** (đã có cơ chế lấy lại một lần).
- **Giao diện tiếng Anh** (hoang, 26/11).
- **Vòng chậm:** lượt 5 vị `train-20261202-1507` đang chạy trên HUYHOANG với bản d19e65c; nhánh `feat/self-labelling` (57224b4) viết xong nhưng chưa cài. Việc này không được làm đổi hành vi của lượt đang chạy.
- **Quyền xem:** trang Model và việc label chỉ dành cho `team_admin` và `field_team`.
- **Tính năng label đang có phải còn dùng được:** ẩn tên vị (`backend/blind_labels.py`), dấu "vị không nhìn ra" cho lon sót, khung kiểm tra có đáp án (`label_checks`), đáp án chuẩn do admin đánh dấu, bỏ qua khung có lý do, chấm lại khung theo luật cũ.

## 4. Các hướng đã cân nhắc

| Hướng | Nội dung | Được | Mất |
|---|---|---|---|
| 1. Ít khung hơn | Chỉ đổi luật vào hàng chờ | Làm nhanh | Cắt ít (chỉ 17/182 khung lặp trọn); khung có một lon mới vẫn hỏi cả 20 hộp; chọn theo kết quả của model làm lệch số chấm điểm |
| **2. Nhớ câu trả lời** | Hộp cùng chỗ, cùng màu với lon đã trả lời trong ngày thì giữ câu trả lời; chỉ hỏi chỗ mới hoặc đổi | Cắt khoảng ba phần tư số câu; dạng lưu nhãn giữ nguyên | Một câu sai có thể đi theo cả ngày (chặn ở mục 5.4) |
| 3. Chấm kệ, không chấm khung | Một bảng đáp án cho cả kệ, người chỉ thấy sự kiện thay đổi | Công label theo số lần kệ đổi | Phải đổi cách lưu nhãn, cách tính điểm và vòng chậm; dựa hẳn vào việc phát hiện kệ đổi |

- **hoang quyết: hướng 2** ("ok hướng 2"), kèm phần "khung không có gì mới thì tự đóng".
- Đã loại: lưới ảnh cắt để chấm theo lô (vẫn hỏi đủ mọi câu); dùng sẵn Label Studio hoặc CVAT (cần máy chủ riêng đã tắt để giảm chi phí; không biết luật ẩn tên vị và hàng chờ của mình).

**Tính màu ở đâu** (hoang quyết "ok duyệt" cho cách thứ nhất):

| Cách | Được | Mất |
|---|---|---|
| **Worker tính màu từng hộp lúc đọc khung và gửi kèm** | Việc giữ chạy ở máy chủ, không cần ai mở trình duyệt; số "còn bao nhiêu câu" là số thật; màu tính trên ảnh chưa che | Phải sửa worker đang chạy (thêm một trường) |
| Trình duyệt tính màu khi mở khung | Không đụng worker | Cần mở quyền đọc chéo cho bucket; khung chỉ tự đóng khi có người mở studio; số ước lượng chỉ theo vị trí |

## 5. Thiết kế

### 5.1 Màu của từng hộp ("look")

- Worker tính đặc trưng màu cho **mọi** hộp nó phát hiện (Slide, TH và hộp không tên), trên ảnh gốc trước khi che mờ, ngay sau bước phát hiện.
- Đặc trưng là đúng hàm `slide_gallery.colour` trên ảnh cắt theo `slide_gallery.crop_of`: 144 số, độ dài 1. Hộp cắt ra nhỏ hơn 4 px một chiều thì không có màu.
- Gửi đi trong mỗi phần tử của `detections` dưới tên `look`: 144 byte (mỗi số nhân 255, làm tròn), mã hoá base64 (192 ký tự).
- Backend chép `look` từ lần đọc sang hộp của khung cần chấm (`model_health.capture_boxes`, và chỗ gộp hộp của hai bản khi có bản chạy song song). `look` **không** gửi xuống trình duyệt.
- Khung review do vòng chậm đẩy lên (`auto_label_review`) cũng ghi `look` cho từng hộp, bằng cùng hàm.
- Hộp không có `look` (lần đọc cũ, hộp quá nhỏ) không bao giờ được giữ câu trả lời: nó được hỏi như hôm nay.
- Worker có một công tắc để tắt việc tính màu. Việc tính màu không được làm đổi hộp, tên hay số đếm.
- **Tôi chọn:** một phép thử khoá hàm của worker và hàm của vòng chậm vào cùng một kết quả trên cùng ảnh cắt.

### 5.2 Luật giữ câu trả lời

**Định nghĩa**

- **Lon đã trả lời:** một hộp trên một khung đã xong (`done`) có câu trả lời nói nó là gì: một sản phẩm, "không phải hàng mình" (`not_product`) hoặc "không nhìn ra" (`out_of_scope`).
- **Cùng chỗ:** IoU ≥ 0,5. **Cùng màu:** tích vô hướng hai `look` (đưa về độ dài 1 sau khi giải mã) ≥ 0,755.
- **Phạm vi:** cùng camera, cùng ngày theo giờ Việt Nam. Không mang sang ngày khác (tiệm bày lại giữa các ngày; số đo 26/11 của vòng chậm).
- **Khung nhận câu trả lời:** chỉ khung theo giờ, tức khung chấm điểm (AUD) và khung huấn luyện (TRN). Hai loại này nhận câu trả lời của nhau. **Tôi chọn** điều này: câu trả lời là hiểu biết của người về lon đó; ảnh của khung chấm điểm vẫn không bao giờ vào tập train.
- **Khung review (REV) và khung so sánh (CMP) không nhận và không tự đóng:** các hộp "?" của chúng luôn được hỏi như hôm nay. Vòng chậm đã tự dùng lại quyết định trước khi hỏi, và khi các quyết định khớp mà lệch nhau thì nó cố ý hỏi người (`auto_label_reuse._reused`); một khung review tự đóng còn làm chặng 2 hết chờ (`ops/decide.py`). Số khung này ít (tối đa 5 mỗi lượt), nên không đáng đánh đổi. Câu trả lời của người trên chúng vẫn **cho** các khung theo giờ cùng ngày.
- **Không giữ** trên: khung kiểm tra có đáp án (`label_checks.is_sheet`), khung chấm lại theo luật cũ, khung của ngày khác.
- **Theo đúng thứ tự thời gian:** việc giữ cho một khung chỉ được tính khi mọi khung theo giờ chụp trước nó trong ngày (cùng camera) đã xong hoặc đã bị bỏ qua. Nhờ vậy không khung nào được giữ từ một quá khứ còn dang dở.

**Với mỗi hộp của một khung**, xét các lon đã trả lời trước đó trong ngày, theo thứ tự thời gian chụp:

| Tình huống | Kết quả |
|---|---|
| Có lon cùng chỗ và cùng màu | **Giữ:** lấy câu trả lời của lon mới nhất như vậy |
| Có lon cùng chỗ nhưng không lon nào cùng màu | **Hỏi**, lý do "Looks different" |
| Không có lon nào cùng chỗ | **Hỏi**, lý do "New here" |

- Điều được giữ là **lon đó là gì**, không phải "model đúng hay sai". Kết luận đúng/sai được suy ra trên từng khung từ tên model đưa ra ở khung đó (mục 5.5). Nhờ vậy khi model đổi tên cho cùng một lon giữa hai khung, khung sau tự được chấm là sai mà không cần người.
- Câu giữ ghi rõ nguồn: mã khung nơi một người thực sự trả lời (không phải khung trung gian đã giữ lại).
- **Tôi chọn:** với lý do "Looks different", màn hình không nêu tên sản phẩm từng đứng ở chỗ đó, để không gợi ý cho người chấm.

**Số câu cần hỏi tính trước được.** Một hộp có được giữ hay không chỉ phụ thuộc vị trí và màu, không phụ thuộc nội dung câu trả lời. Vì vậy với các khung đang chờ của một ngày, xếp theo giờ chụp, số hộp phải hỏi là xác định trước khi ai trả lời (chưa kể câu hỏi lại ở 5.4). Trang mở đầu (5.6) dùng con số này.

### 5.3 Khung không có gì mới, và thứ tự trong ngày

- Trong một ngày, khung được đưa ra theo **giờ chụp**, mọi loại khung xen nhau, để câu trả lời chảy về sau. (Hôm nay: khung chấm điểm trước, rồi so sánh, huấn luyện, review.)
- Một khung theo giờ **tự đóng** khi đủ mọi điều sau:
  1. mọi khung theo giờ chụp trước nó trong ngày đã xong hoặc đã bị bỏ qua (5.2);
  2. khung có ít nhất một hộp, và phép kiểm kệ của worker không nói kệ ngoài tầm nhìn (`display_visible` không phải `false`). Khung không có hộp nào, hoặc kệ không trong tầm nhìn, luôn tới tay người như hôm nay (để bỏ qua có lý do);
  3. mọi hộp đều giữ được;
  4. không có chỗ nào cần hỏi theo mục 5.10;
  5. không đến lượt hỏi lại (5.4).
- Khung tự đóng có trạng thái `done`, người chấm ghi là hệ thống (`labeled_by` = một giá trị riêng, ví dụ `carry`), mọi câu trả lời mang nguồn, và **không** mang dấu "đã kiểm lon sót". Người không thấy khung đó trong hàng việc.
- Việc tự đóng xảy ra ở máy chủ: khi một khung cùng ngày vừa được lưu hoặc bỏ qua, máy chủ đi tiếp theo thứ tự thời gian, đóng từng khung đủ điều kiện và dừng ở khung đầu tiên cần người; khi một khung mới được lấy mẫu mà mọi khung trước nó đã xong thì nó cũng được xét. Người lập kế hoạch chọn điểm móc cụ thể; điều phải đạt là **người không bao giờ được đưa một khung không có gì để hỏi**.
- Một khung đang chờ người (kể cả khung bị giữ lại để hỏi lại ở 5.4) **chặn** các khung sau nó trong ngày: chúng chờ cho tới khi nó xong.
- Khung đầu tiên của ngày không có gì để giữ, nên luôn được chấm đủ.
- Khung tự đóng hiện trên dải ngày của studio với dấu riêng, và mở lại được để xem hoặc sửa.

### 5.4 Hỏi lại kiểm tra

Mục đích: bắt một câu sai đang đi theo cả ngày, đo độ nhất quán của người chấm, và cho người nhìn lại lon sót trên những đoạn dài không ai mở khung.

- **Trên khung có người mở:** nếu khung có từ 5 câu giữ là sản phẩm trở lên, một trong số đó được hỏi lại, **không cho thấy câu cũ**. Chọn ngẫu nhiên, cố định theo khung (mở lại khung vẫn ra hộp đó).
- **Trên chuỗi khung tự đóng:** cứ khung thứ 5 liên tiếp trong ngày đủ điều kiện tự đóng thì không tự đóng; nó được đưa cho người với một câu hỏi lại và bước nhìn lon sót.
- Hai con số (5 câu giữ; khung thứ 5) là **tôi chọn**, đặt trong cấu hình; hoang chỉnh được (hoang đã được báo tần suất là thứ chỉnh được, chưa nêu con số).
- Sau khi trả lời:
  - trùng câu cũ: ghi nhận, không làm gì thêm;
  - khác câu cũ: **câu mới đứng** và các khung sau trong ngày theo câu mới; người chấm có một phím để giữ lại câu cũ. Các khung trước không bị viết lại.
- Mỗi lần hỏi lại được lưu trên khung: hộp nào, câu cũ, nguồn câu cũ, câu mới, trùng hay không. Từ đó có số "N trên M lần hỏi lại trùng" theo từng người.
- Vì khung được xử lý đúng thứ tự thời gian (5.2), khi một lần hỏi lại cho câu khác thì chưa khung nào sau đó đã đóng với câu cũ.
- **Sửa một câu gốc về sau** (người mở lại một khung đã xong và đổi câu trả lời): mọi câu giữ trong ngày mang nguồn là câu đó đổi theo. Câu giữ là hàm của câu gốc, nên sửa câu gốc là sửa tất cả; số liệu trang Model đổi theo, như khi chấm lại một khung hôm nay.
- Giới hạn, nói thẳng: một câu sai có thể đi tối đa qua số khung nằm giữa hai lần hỏi lại trúng hộp đó; hỏi lại chỉ lấy mẫu, không soát hết.

### 5.5 Dạng lưu, và ai đọc gì

**Dạng lưu của một khung giữ nguyên:** `verdicts_json` vẫn có câu trả lời cho **mọi** hộp, bằng bốn giá trị hiện có; `missed_json` như cũ. Thêm:

- trên mỗi câu trả lời được giữ: nguồn (mã khung nơi người đã trả lời);
- trên mỗi dấu lon sót được giữ: nguồn tương tự;
- trên khung: danh sách các lần hỏi lại (5.4).

**Đổi "đây là gì" sang câu trả lời lưu trữ** (màn hình hỏi "What is this unit?", mục 5.7):

| Người chọn | Hộp của model | Lưu |
|---|---|---|
| Một sản phẩm, trùng tên model | có tên, không thuộc nhóm giống nhau | `correct` |
| Một sản phẩm, khác tên model | bất kỳ | `wrong_sku` + sản phẩm đó |
| Một vị | hộp ẩn tên (nhóm giống nhau) | theo `blind_labels.normalise_answers` như hôm nay (`correct` hoặc `wrong_sku`, có dấu `blind`) |
| Not our product | có tên | `not_product` |
| Can't tell | bất kỳ | `out_of_scope` |
| Một sản phẩm / Not our product / không phải hàng hoá | hộp không tên | theo nghĩa hiện có của hộp không tên trong `audit-labeling.ts`; người lập kế hoạch giữ đúng nghĩa đó |

- Trình duyệt chỉ gửi câu trả lời của người (các chỗ được hỏi, các hộp người mở ra trả lời lại, các dấu lon sót người thêm hoặc xoá). **Máy chủ** tự điền các câu giữ khi lưu và kiểm rằng mọi hộp không được giữ đều có câu trả lời của người. Trình duyệt không tự tạo câu giữ.
- Một câu giữ được đổi sang dạng lưu đúng như khi người vừa chọn sản phẩm đó trên hộp này, qua cùng đường chuẩn hoá (kể cả dấu `blind` cho nhóm giống nhau, vì trong studio tên vị luôn bị ẩn).
- Khung tự đóng có `labeled_at` là lúc đóng, để các nơi đọc lọc theo thời gian vẫn chạy.

**Ai dùng câu giữ** (hoang quyết phương án A: câu giữ trên khung huấn luyện dạy vòng chậm như câu của người)

| Nơi đọc | Dùng câu giữ? | Ghi chú |
|---|---|---|
| Trang Model (`audit_scoring`), so sánh bản song song (`compare`) | Có | Khung là một mẫu đo; lon đó là gì đã biết |
| Bộ đề cố định S2 của vòng chậm (khung của ngày giữ riêng) | Có | Như trên |
| Kho ảnh màu, số đếm nhãn để train sớm, quyết định và phần che xám của vòng chậm (`clean_labels`, `trn_precedents`, `auto_label_labels`), kể cả dấu lon sót được giữ | **Có** | Vòng chậm chạy đúng như khi một người chấm đủ mọi khung huấn luyện, nên **không phải sửa vòng chậm**. Luật cũ của nó vẫn giữ: khung chấm điểm (AUD) không cho hàng nào |
| Số liệu theo người chấm (`my-labels`, `labellers`, `label_agreement`) | Không tính là của ai | Khung tự đóng không có người chấm; trên khung người lưu, chỉ đếm câu người trả lời |
| Đóng khung quá hạn (`ops/close_frames.py`) | Không liên quan | Khung tự đóng đã `done` |

- Hệ quả đã báo hoang: một câu sai được giữ thành vài hàng sai trong kho ảnh của ngày đó; bước hỏi lại (5.4) là thứ chặn. Số nhãn dạy sẽ tăng nhanh hơn hôm nay khi luật giữ bật (5.9).
- Người lập kế hoạch xác nhận bằng phép thử rằng các nơi đọc của vòng chậm nhận khung tự đóng và câu trả lời có thêm trường nguồn mà không lỗi.

- Trang Model ghi thêm, ở chỗ nêu số khung đã chấm, bao nhiêu phần câu trả lời là giữ lại. **Tôi chọn** mức tối thiểu này để số liệu không đổi nghĩa trong im lặng.
- **Các số về lon sót và về kệ có trong tầm nhìn chỉ tính trên khung có người mở.** Hôm nay `audit_scoring` tính tỉ lệ sót trên mọi khung chấm điểm đã xong, và `display_agreement` coi mọi khung đã xong là "người đã thấy kệ". Khung tự đóng không ai nhìn, nên hai phép đo này bỏ qua khung tự đóng; phép đo "tên có đúng không" thì dùng cả khung tự đóng.
- Danh sách người chấm bị tạm giữ (`held`) hiện luôn rỗng trong milk-ops. Nếu sau này được dùng, một câu giữ thuộc về người đã cho câu gốc.

### 5.6 Trang mở đầu: việc hôm nay

> Bố cục, ô số và chữ của trang này đã thay ngày 23/12/2026: `2026-12-23-website-tidy-design.md` mục 4.5. Thứ tự việc và luật giữ nguyên.

Một trang riêng `/label` trong thanh bên, cho `team_admin` và `field_team`. Nút "Label frames" ở trang Model dẫn tới đây. (hoang đã xem bản phác và duyệt thứ tự.)

**Danh sách việc, việc có ích nhất đứng trước** (hoang quyết thứ tự 1 → 2 → 3):

| Thứ tự | Việc | Gồm | Dòng "What it does" |
|---|---|---|---|
| 1 | Questions from the training run | Khung review đang chờ của lượt train hiện tại; hạn chót là giờ chốt của lượt | Quyết định model kế tiếp học gì; lon không ai trả lời bị che xám khỏi ảnh train |
| 2 | Test day | Khung AUD và TRN đang chờ của ngày giữ riêng mới nhất | Ngày đó vào bộ đề cố định mà mọi model mới phải qua |
| 3 | Today's shelf | Khung theo giờ đang chờ, mỗi ngày một dòng, ngày gần nhất trước | Giữ số liệu trang Model còn mới; mỗi câu chọn vị thêm một ảnh vào kho ảnh màu |

- Khi có bản chạy song song, khung so sánh (CMP) là một việc riêng đứng giữa việc 1 và việc 2 (**tôi chọn**; dòng mô tả: giúp có kết luận Put live sớm hơn).
- Mỗi việc ghi: số khung, số hộp, số hộp giữ được, số khung đã tự đóng, và **số câu cần người** (chỗ mới và chỗ đổi tính theo 5.2; chỗ "lon mất hộp" ước lượng theo 5.10), kèm thời gian ước lượng. Hệ số ước lượng do người lập kế hoạch chọn.
- Việc 1 hiện thêm nhãn cảnh báo khi vòng chậm báo có lon "lạ" trong các khung đó, nếu dữ liệu khung có ghi; không có thì không hiện.
- Việc nào không có khung thì không hiện. Không có việc nào thì trang ghi rõ không còn gì chờ.
- Một nút bắt đầu chạy các việc theo thứ tự; người chấm cũng chọn được một việc.

**Mục "What your answers did" (7 ngày gần nhất)**, tính từ nhãn đã lưu:

- số câu người trả lời, và số hộp trên số khung mà chúng phủ (kể cả câu giữ bắt nguồn từ chúng);
- tiến độ tới ngưỡng nhãn để train sớm (`clean_new` trên `min_clean_labels`, từ dòng trạng thái `training` mà milk-ops đã ghi);
- số lần hỏi lại trùng trên tổng số;
- số lon thêm vào bộ đề từ ngày giữ riêng đã chấm, và số ảnh từng vị trong kho ảnh màu kèm vị nào dưới mức 20: chỉ hiện khi vòng chậm công bố các số này (5.8).

**Mục "How it works":** ba dòng mô tả cách dùng (hoang quyết: chỉ cần vài dòng mô tả).

Nguồn dữ liệu: một đường dẫn mới trên Lambda API trả về các việc và các con số trên.

### 5.7 Bàn làm việc: một khung

> Đã đổi ngày 23/12/2026 (cùng bản thiết kế): hộp đã trả lời một màu xanh thay cho 16 màu; dải ngày ghi `n left`. Phím, thứ tự và cách lưu giữ nguyên.

Bản thử bấm được (mục 9) là mẫu cho phần này; hoang đã thử và nhận xét giao diện dễ dùng, thao tác tốt hơn.

**Bố cục:** thanh trên (tên, ngày, dải các khung của ngày, chỉnh sáng, bảng phím); dòng thông tin khung (giờ, loại khung và ý nghĩa, "N kept from earlier today", "M for you", các khung vừa tự đóng); ảnh khung bên trái; bảng bên phải rộng cố định.

**Trên ảnh**

- Hộp giữ: nét mảnh, mờ, màu theo sản phẩm; rê chuột thấy "sản phẩm · kept from giờ".
- Hộp cần người: nét cam, đánh số; hộp đang hỏi nét đậm hơn và có viền trắng.
- Dấu lon sót: chấm cam; dấu giữ từ trước nhạt hơn.
- Mức phóng mặc định giống nhau cho mọi khung của ngày (camera cố định): vùng chứa gần hết các hộp. Cuộn để phóng tại con trỏ, kéo để di chuyển, một phím về mức mặc định.
- Chỉnh sáng chỉ đổi cách hiển thị. Một phím ẩn hiện các hộp.

**Ba bước của một khung**

1. **New spots:** từng chỗ cần hỏi, lần lượt. Bảng phải có: thứ tự "Spot i of n", lý do (New here / Looks different / Check / Answer again / No box here now), ảnh cận cảnh của hộp, câu hỏi "What is this unit?", các nút sản phẩm có ảnh và phím, "Not our product", "Can't tell". Hộp có tên của model và không thuộc nhóm giống nhau có thêm nút "model nói X, đúng" (phím 1). Chỗ "No box here now" có ba nút riêng của nó (5.10). Trả lời xong tự chuyển sang chỗ kế.
2. **Anything missed?:** người nhìn lại kệ, bấm vào lon không có hộp để đánh dấu rồi chọn sản phẩm bằng cùng các nút (thêm lựa chọn "vị không nhìn ra" của nhóm, như hôm nay). Dấu giữ từ trước hiện sẵn, bấm để xoá. Bước này thay cho ô tick "I checked for cans the model missed".
3. **Save:** Enter lưu và mở khung kế.

- Bấm vào một hộp giữ để trả lời lại nó (lý do "Answer again").
- Hoàn tác (Z, Ctrl+Z) cho mọi thao tác trên khung đang mở.
- Bản đang chấm dở được giữ trong trình duyệt để không mất khi lỡ đóng trang. **Tôi chọn.**
- Bỏ qua khung có lý do, đánh dấu đáp án chuẩn (admin), và thông tin kỹ thuật cho admin (mã lần chụp, bản model) được giữ từ trình label hôm nay.
- Phím: Q W E R T… chọn sản phẩm thứ n của nhóm giống nhau như hôm nay; phím cho sản phẩm ngoài nhóm do người lập kế hoạch đặt; 1 xác nhận tên model; 3 Not our product; 4 Can't tell; ← → chuyển chỗ; Enter bước kế hoặc lưu; F về mức mặc định; H ẩn hộp; Esc huỷ dấu đang đặt. Bảng phím mở được từ thanh trên.
- Thứ tự nút vị cố định (không xáo trộn). **Tôi chọn:** tên do model đoán đã được ẩn, và phím cố định quan trọng cho tốc độ.

**Dấu lon sót được giữ** (máy chủ không có điểm ảnh ở chỗ không có hộp):

- dấu của khung đã xong gần nhất trước đó trong ngày được giữ sang khung này khi không hộp nào của khung này chứa điểm đó;
- nếu có hộp chứa điểm đó, dấu không được giữ, và hộp đó được hỏi nếu nó không tự giữ được theo 5.2;
- giới hạn: một lon sót đã rời kệ vẫn còn dấu cho tới khi có người nhìn lại (bước 2 của khung có người mở, hoặc khung thứ 5 ở 5.4).

**Một nơi label duy nhất:** studio nhận mọi danh sách khung mà trình label hôm nay nhận (hàng chờ, chấm lại theo luật cũ, khung kiểm tra có đáp án). Khi studio đã phủ hết các trường hợp đó, lớp phủ `AuditLabeler` được gỡ. Trình tự chuyển do người lập kế hoạch xếp.

### 5.8 Một việc nhỏ phía vòng chậm (HUYHOANG)

- **Công bố thêm vài số** trong dòng trạng thái `training` của milk-ops: ngày giữ riêng mới nhất; nếu dễ lấy thì số ảnh từng vị của kho ảnh màu gần nhất và số lon thêm vào bộ đề. Trang mở đầu ẩn phần nào chưa có số.
- Việc này đi cùng lần cài vòng chậm kế tiếp (sau khi lượt 5 vị kết thúc và có OK của hoang, như kế hoạch tự gán nhãn). Nó không phải điều kiện để bật luật giữ.
- Ngoài việc đó, vòng chậm không đổi (5.5).

### 5.9 Trình tự bật, và đo trước khi bật

Các phần tắt mở độc lập:

| Bước | Nội dung | Ảnh hưởng khi bật |
|---|---|---|
| A | Worker gửi `look`; backend lưu và chép sang khung | Không ai thấy gì khác |
| B | Trang `/label` và bàn làm việc mới, luật giữ **tắt** | Mọi hộp được hỏi như hôm nay, bằng giao diện mới |
| C | Bật luật giữ, tự đóng, hỏi lại và câu hỏi "lon mất hộp" (một công tắc ở Lambda API; câu hỏi "lon mất hộp" có công tắc riêng) | Hàng việc co lại; vòng chậm nhận thêm khung huấn luyện đã xong |

- C chỉ bật sau A, sau phép đo dưới đây, và có OK của hoang.
- **Đo trước C**, trên ít nhất 2 ngày có `look` thật từ worker và có khung đã chấm: phần hộp giữ được; phần câu giữ trùng câu người đã lưu; phần đổi vị. Mức tôi đề nghị để bật: giữ được từ 75% trở lên, đổi vị không quá 2% trên các cặp cùng một người chấm. hoang quyết bật hay không khi thấy số.
- **Ảnh hưởng tới vòng chậm khi C bật:** khung huấn luyện xong nhiều hơn hẳn hôm nay (kể cả khung tự đóng), nên số nhãn dạy tăng nhanh và mốc để train sớm (`min_clean_labels`, đang là 300) tới sớm hơn. Mốc đó là cấu hình của vòng chậm; hoang chỉnh nếu muốn lượt train thưa hơn. C không bật giữa chừng một lượt train đang ở chặng gom nhãn nếu chưa có OK của hoang cho đúng thời điểm đó.
- Tắt C đưa mọi thứ về cách hỏi đủ; nhãn đã lưu không cần sửa.
- Mỗi lần deploy lên hệ thống đang chạy (worker, backend, website) cần OK riêng của hoang như mọi lần.

### 5.10 Lon mất hộp (hoang quyết phương án A: hỏi một lần cho mỗi chỗ)

Một lon đã có câu trả lời ở khung trước mà khung này không còn hộp ở chỗ đó: hoặc lon đã được bán, hoặc model bỏ sót. Máy chủ không có điểm ảnh ở chỗ không có hộp, nên hỏi người.

- **Khi nào hỏi:** xét khung theo giờ đã xong gần nhất trước khung này trong ngày. Với mỗi hộp của khung đó có câu trả lời là **một sản phẩm**: nếu khung này không có hộp nào cùng chỗ (IoU ≥ 0,5) và không có hộp nào chứa tâm của hộp đó, thì chỗ đó là một chỗ cần hỏi, lý do "No box here now".
- Hộp có câu trả lời "không phải hàng mình" hoặc "không nhìn ra" không sinh câu hỏi này. Dấu lon sót (vốn không có hộp) đi theo luật ở 5.7.
- **Người trả lời một trong ba:**
  - **Still there:** lon còn đó, model bỏ sót. Lưu thành một dấu lon sót tại tâm hộp cũ, mang sản phẩm của câu trả lời cũ và nguồn của nó. Từ đó dấu này đi theo luật giữ dấu ở 5.7.
  - **Gone:** lon không còn. Không lưu gì cho lon đó trên khung này.
  - **Something else is here:** một lon khác đứng ở đó mà model không vẽ hộp. Người chọn sản phẩm; lưu thành dấu lon sót với sản phẩm đó.
- Vì chỉ so với khung liền trước, mỗi lần một lon mất hộp chỉ bị hỏi một lần: ở khung kế, lon đó không còn là hộp của khung trước.
- Khi hộp xuất hiện lại ở chỗ đó với cùng màu, nó tự giữ câu trả lời theo 5.2 và dấu lon sót ở đó được bỏ (5.7).
- Mỗi câu hỏi loại này và câu trả lời được lưu trên khung (chỗ nào, câu cũ và nguồn, kết quả), như các lần hỏi lại.
- Khung có chỗ như vậy không tự đóng (5.3).
- Trên ảnh: hộp cũ vẽ nét đứt tại chỗ đó; bảng phải có ảnh cận cảnh và ba nút, mỗi nút một phím.
- **Con số ở trang mở đầu:** chỗ loại này chỉ biết chắc sau khi khung trước có câu trả lời (phải biết hộp nào là sản phẩm). Trước đó, trang mở đầu ước lượng bằng cách coi mọi hộp của khung trước là sản phẩm, và ghi "about".
- Có công tắc riêng để tắt loại câu hỏi này. Khi tắt, lon mất hộp được coi là không còn, như hôm nay.
- Số đo: khoảng 1,3 chỗ mỗi khung, ở 41% số khung (mục 1). Cộng với chỗ mới và chỗ đổi, một khung cần khoảng 3 câu thay cho khoảng 13 hôm nay.

## 6. Ai quyết gì

**hoang đã quyết**

- Làm label studio; chỉ trên máy tính; hướng dẫn chỉ vài dòng mô tả; được thiết kế lại thoải mái vì website chưa có người dùng.
- Hướng 2 (nhớ câu trả lời), kèm tự đóng khung không có gì mới.
- Giao diện như bản thử là dùng được.
- Thứ tự việc: câu hỏi từ lượt train, rồi ngày kiểm tra, rồi kệ hôm nay.
- Worker tính màu của từng hộp.
- Câu giữ trên khung huấn luyện dạy vòng chậm như câu của người ("làm theo phương án A").
- Lon mất hộp được hỏi một lần cho mỗi chỗ ("làm theo phương án A").

**Tôi chọn (hoang sửa được)**

1. Người chấm nói "đây là gì"; đúng/sai của model do hệ thống suy ra.
2. Ba bước mỗi khung; bước nhìn lon sót thay cho ô tick.
3. Câu trả lời đi giữa khung chấm điểm và khung huấn luyện trong ngày; không sang ngày khác.
4. Khung review và khung so sánh luôn được hỏi như hôm nay: không nhận câu giữ, không tự đóng.
5. Khung trong ngày được xử lý đúng thứ tự thời gian; khung đang chờ người chặn các khung sau.
6. Hỏi lại: một câu trên khung có từ 5 câu giữ; khung thứ 5 liên tiếp không tự đóng; câu mới đứng khi lệch.
7. Sửa một câu gốc về sau thì mọi câu giữ từ câu đó đổi theo.
8. Lý do "Looks different" không nêu tên sản phẩm cũ.
9. Khung không có hộp nào, hoặc kệ ngoài tầm nhìn, không tự đóng.
10. Khung tự đóng ghi người chấm là hệ thống; trang Model ghi phần câu trả lời là giữ lại; số về lon sót và về kệ trong tầm nhìn chỉ tính trên khung có người mở.
11. Dấu lon sót giữ theo vị trí.
12. Câu hỏi "lon mất hộp" có ba câu trả lời (còn đó, đã mất, lon khác) và so với khung liền trước.
13. Khung so sánh đứng giữa việc 1 và việc 2.
14. Thứ tự nút vị cố định; bản chấm dở giữ trong trình duyệt.
15. Mức đề nghị để bật: giữ được ≥ 75%, đổi vị ≤ 2%.
16. Studio thay hẳn trình label cũ.

## 7. Để người làm tự quyết

- Tên module, tên trường, dạng của đường dẫn mới, cách chia file.
- Hàm màu đặt ở đâu để worker và vòng chậm cùng dùng.
- Điểm móc cụ thể của việc tự đóng (5.3) và cách tính trước số câu cho trang mở đầu sao cho đủ nhanh.
- Cách `look` đi qua chỗ gộp hộp của hai bản và qua xuất CV Output (không được làm file xuất lớn lên đáng kể hay đổi cột).
- Hệ số ước lượng thời gian; phím cho sản phẩm ngoài nhóm giống nhau; dạng lưu bản chấm dở.
- Trình tự chuyển từ `AuditLabeler` sang studio; cách tổ chức phép thử.
- Cách đọc ngày giữ riêng mới nhất ở backend khi vòng chậm chưa công bố (có thể bỏ việc 2 cho tới khi có).

## 8. Để sau

- Vẽ khung cho lon sót; worker tính màu tại chỗ người đã đánh dấu lon sót.
- Ghi chú "không chắc" ghim lên ảnh.
- Giữ câu trả lời qua ngày khi kệ không đổi.
- Hướng 3 (bảng đáp án cả kệ).
- Số đo nhất quán theo người chấm trên trang Model.

## 9. Tư liệu

- Bản thử bấm được và bản phác trang mở đầu: `C:\Users\huyho\OneDrive\Desktop\Milk_Demo\.superpowers\brainstorm\237-1796228696\content\` (`label-studio-v1.html` cùng `ls-data-v1.json` và ảnh; `label-studio-home-v1.html`). Bản thử dùng 9 khung thật ngày 30/11, màu tính bằng `slide_gallery.colour` trên ảnh đã lưu. Nó đơn giản hoá: hỏi lại mỗi ba khung; nêu tên sản phẩm cũ ở "Looks different"; chưa có câu hỏi "lon mất hộp"; mọi thứ chạy trong trình duyệt.
- Khảo sát (02/12) các công cụ và nghiên cứu, những điểm đã dùng:
  - phóng tại con trỏ, kéo, mức phóng cố định (CVAT, Roboflow); duyệt từng hộp (Encord, CVAT); chỉnh sáng chỉ hiển thị; hoàn tác và bản nháp; nút sản phẩm có ảnh (Label Studio); chép từ khung trước (Roboflow, Supervisely, Labelbox);
  - xác nhận một hộp mất khoảng 1,6 giây so với 26–42 giây để vẽ (Papadopoulos 2016); người chấm nghiêng về "đúng" (14,8% so với 8,5%); câu "còn sót gì không" yếu nhất khi gộp chung (khoảng 75%, Russakovsky 2015); cùng một người chấm lại sau hai tuần trùng 74% (Abercrombie 2023).
- Thiết kế liên quan: `2026-12-02-self-labelling-loop-design.md` (vòng chậm tự chấm), `2026-11-28-blind-flavour-labels-design.md` (ẩn tên vị), `2026-11-23-model-quality-page-design.md` (trang Model).
