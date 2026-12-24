# Trang Label là chỗ duy nhất có việc của đội — thiết kế

*25/12/2026. Dựng trên bản gọn của các trang trong (nhánh `tiem-vecu`). Thay mục 4.5 và phần "Kiểm lần đọc (đội)" ở mục 4.3 của
[bản 23/12](2026-12-23-website-tidy-design.md).*

## 1. Vì sao

hoang, 25/12, sau khi xem website: khối What changed "chưa rõ chức năng cụ thể dùng để làm gì và đem đến thông tin gì rõ ràng"; "giao
diện trang label có vẻ còn là bản cũ chưa nâng cấp"; "8 reading to check dùng để làm gì ngoài việc khi click vô". Rồi chọn: **"ok gom hết
về trang Label, bỏ readings to check"**.

Ba nơi có việc của đội (Dashboard, Category, Label), mỗi nơi một con số to, không nơi nào nói câu trả lời dùng vào đâu. Người dùng thử
cũng nói vậy: "readings và alerts khác nhau thế nào thì phải bấm vào mới biết".

**Đạt là:** mỗi khối việc tự nói ba điều mà không cần bấm: đây là gì, câu trả lời dùng vào đâu, còn bao nhiêu. Dashboard và Category chỉ để
xem. Trang Label đứng vững cả khi không còn gì để gán và camera đã tắt.

**Không làm:** đổi backend; đổi phím, thứ tự hỏi hay luật nhãn mù của màn gán nhãn; xoá dữ liệu nào.

## 2. Các hướng đã cân nhắc

| Hướng | Được | Mất |
|---|---|---|
| **Gom về Label, bỏ readings (hoang chọn)** | một chỗ cho đội, người xem không bị lẫn; bớt hai nút và một cửa sổ | bốn thứ ở mục 6 |
| Để nguyên chỗ, chỉ nói rõ hơn | ít sửa | readings vẫn là việc không dẫn tới đâu |
| Sửa backend để câu trả lời readings có tác dụng | đúng nhất về lâu dài | chưa kiểm được khi camera tắt |

## 3. Trang Label

Hai thẻ, không có dòng chữ nào dưới tên trang. **Còn khung chờ thì thẻ khung đứng trên và giữ nút cam; hết khung thì thẻ alerts đứng trên.**

**Hết khung, chưa đủ mười câu** (cảnh có thật từ 23/12):
```
+------------------------------------------------------------------------------+
| [ ảnh Before ]  [ ảnh After ]            Are the alerts right?               |
|   viền quanh      viền quanh             An alert says a product ran low or  |
|   món             món                    out. Answer ten, and this page says |
|                                          how often alerts are right.         |
| Before            After                  o o o o o o o o o o                 |
| Slide Original 145g ran low, 15:15, 18 Dec   0 of 10 answers (( Review alerts ))|
+------------------------------------------------------------------------------+
| Frames to label                                                              |
| None waiting. New ones come while the camera runs.                           |
| Name the products in each photo. Your answers are compared with the          |
| camera's to see how accurate it is. See the accuracy                         |
+------------------------------------------------------------------------------+
```

**Còn khung chờ:**
```
+------------------------------------------------------------------------------+
| [ ảnh khung kế tiếp, trơn ]              411 frames to label                 |
|                                          Name the products in each photo.    |
|                                          Your answers are compared with the  |
|                                          camera's to see how accurate it is. |
|                                          See the accuracy                    |
|                                          About half are saved to teach the   |
|                                          next model; training is off now.    |
|                                          About 3 min each. Stop any time:    |
|                                          saved frames stay saved.            |
| Fri 18 Dec                               (( Start  Enter ))                  |
|------------------------------------------------------------------------------|
| > Choose a day                                                               |
+------------------------------------------------------------------------------+
| Are the alerts right?                                      ( Review alerts ) |
| An alert says a product ran low or out. Answer ten, and this page says how   |
| often alerts are right.   o o o o o o o o o o   0 of 10 answers              |
+------------------------------------------------------------------------------+
```

### Thẻ khung
- Câu "để làm gì" theo loại của việc đầu tiên: ngày thường là câu trên; ba loại kia giữ câu của `kindSentence`.
- "About half..." chỉ khi có việc loại `shelf`; vòng train bật thì "About half teach the next model.", kèm "57 of 200 flavour answers
  towards the next training run."
- "About n min each" = `minutes / frames` của việc đầu, làm tròn, thấp nhất 1. Bỏ mọi tổng số câu và tổng số giờ.
- Việc đầu không phải ngày thường thì có dòng "First: Questions from the training run" và nhãn "closes Sat 21:00" nếu có hạn. Ngày thường
  mà không có ảnh khung thì cũng ghi "First: Fri 18 Dec" (điện thoại thì bỏ dòng này).
- "Choose a day" gập sẵn, chỉ có khi còn từ hai việc: mỗi việc một dòng, số khung, nút "Only this day" hoặc "Only these", nhãn "can matches
  no known flavour" ở dòng của nó. Mở ra thì cuộn cho thấy.
- "You labelled 31 frames in the last 7 days." chỉ khi khác 0.
- Start và Enter chạy như cũ: từ việc đầu, xong thì sang việc kế.
- **"See the accuracy"** sau câu "để làm gì" của ngày thường là đường dẫn sang trang Model: ở đó nhãn thành con số.
- **Ảnh khung kế tiếp:** cắt quanh kệ (vị trí các hộp chỉ dùng để cắt), chỉ vẽ ảnh, không hộp, không tên, không mã khung ở bất cứ đâu (kể cả `alt`, `title`, `data-*`), vì gói trả về có
  tên món và khung có thể là khung kiểm. Chỉ từ 768 px, gọi một lần, sau khi danh sách đã hiện. Hỏng hoặc quá 10 phút thì bỏ ô ảnh.
- Dưới 768 px: "Labelling needs a computer screen." thay cho Start.

### Thẻ alerts
- **Kỳ:** 14 ngày tính lùi từ lần đọc cuối của camera, không phải từ hôm nay: `days = 14 + số ngày từ lần đọc cuối`, nhiều nhất 90. Camera
  tắt thì danh sách đứng yên, không tự vơi mỗi ngày rồi rỗng.
- **Đích:** 10 câu Right hoặc Wrong; Unsure không tính. Không hiện số tồn. Chưa đủ mười mà còn trang cũ hơn (quá 200 alert) thì đọc tiếp
  từng trang, Label và Home như nhau.
- **Thứ tự hỏi:** mỗi vòng một alert của mỗi món, trong từng món thì mới trước; xếp trên cả alert đã trả lời rồi mới lọc. Hỏi "mới trước"
  thì mười câu đầu chỉ rơi vào hai món của cùng một ngày.
- **Đủ mười:** "8 of 10" cỡ lớn, "alerts were right, from the camera's last 14 days.", nút xám "Review more". Không ghi phần trăm.
- **Không đủ để hỏi:** "Too few alerts in the camera's last 14 days to say. It takes 10.", không nút.
- Hai ảnh chỉ có khi thẻ này đứng đầu và còn việc; cắt cùng một vùng quanh món. Bấm ảnh cũng mở cửa sổ. Hỏng thì bỏ ô ảnh.
- Điện thoại trả lời được như máy tính.

### Lúc đang tải
Trang chỉ hiện **một thẻ xám** cho tới khi biết thẻ nào đứng trên và nó trông ra sao, rồi mới hiện cả hai: không thẻ nào đổi chỗ, không ô ảnh nào
hiện ra rồi biến mất, không số 0 nào khi chưa đọc xong. Danh sách khung hỏng thì thẻ khung báo lỗi và đứng trên; một thẻ hỏng không kéo theo
thẻ kia.

### Cửa sổ alerts
Dùng lại cửa sổ ảnh trước và sau, phím C, nút Back. Khác:
- **Câu hỏi là điều nhìn ảnh trả lời được**, theo đúng luật của `backend/shelf.py`: sắp hết "In the After photo, are only 1 or 2
  left?", hết hàng "In the After photo, is none left?", tụt nhanh "From Before to After, did it fall by 3 or more?". Ba nút Yes, No, Unsure, phím Y, N, U; lưu thành right, wrong, unsure như cũ.
- "1 of 76" thành "3 of 10 answers"; sau mỗi câu "Saved. 7 left." đếm tới mười.
- Dưới mỗi ảnh "Camera found: 2" và dưới cả hai "The camera counted 3, then 2.": nói rõ đó là số của máy, không phải đáp án.
- Hàng nút đứng yên một chỗ suốt lượt trả lời, ở mọi cỡ màn: người ta bấm mười lần liền.
- Đủ mười: "8 of 10 alerts were right.", nút Review more và Close. Hết alert trước khi đủ: "No more alerts to review. 6 of 10 answers so far."
  Không có gì để mở: "No alerts to review." Không bao giờ nói "All alerts are confirmed." khi chưa ai trả lời.
- Mở từ địa chỉ khi không đủ để hỏi: cửa sổ nói đúng câu của thẻ. Không đọc được đường ảnh thì chỉ bấm được Unsure, bằng chuột, để không
  kẹt ở alert đó.
- Mở cửa sổ này giữa hai việc gán nhãn thì việc kế không tự mở: hai màn không được cùng nghe phím.
- Đang mở thì Enter của trang nằm im. Đóng (X, Esc, Back) thì về đúng nơi đã mở: dòng của Home, hoặc trang Label. Hết phiên đăng nhập lúc đang
  mở thì về trang đăng nhập như mọi lúc khác.

## 4. Home
"Waiting for the team" còn hai dòng: `411 frames to label · to see how well the camera reads the shelf`, `10 past alerts to review · to see how often
alerts are right`. "Past" và "review" để không lẫn với "Check the shelf", là việc ra kệ nhìn.
Số alerts là số câu còn thiếu tới mười; đủ mười hay không đủ để hỏi thì không có dòng. Dòng alerts mở thẳng câu đầu (`/label/?alerts=1`).

## 5. Dashboard và Category: chỉ để xem
- Dashboard bỏ nút đếm alerts và dòng "Alerts confirmed right" trong All changes; con số đó chỉ còn một nhà là Label.
- Cửa sổ ảnh của một thay đổi vẫn ở Dashboard và trong thẻ của món, cho mọi người xem, **không còn hỏi Right hay Wrong**. Lí do: ở đó người
  ta chỉ trả lời cái trông sai, nên tỉ lệ sẽ lệch.
- Category bỏ nút, cửa sổ và địa chỉ `?check=1` của readings. Câu "n units on the shelf matched no SKU" giữ.
- Thẻ của món giữ nút "This reading is wrong" cho đội: đó là báo một con số sai đang thấy, không phải việc đang chờ. Dưới nút Save: "Your
  answer is saved with the photo. The number on the shelf stays."
- Trang Model: ba câu nói "a person checks" đổi thành "is flagged".

## 6. Bỏ readings thì mất gì
Trả lời ở đó không đổi số nào, không vào độ chính xác, và chưa câu nào tới được một model: 33 lần sửa thành 4 khung gán nhãn. Lần đọc bị gắn
cờ sau ghi đè dòng đã trả lời, nên camera chạy thì danh sách tự đầy lại. Mất bốn thứ:
1. Chỗ đặt tên cho hộp mà model không nhận ra. Màn gán nhãn vẫn hỏi mọi hộp của khung được chọn, kể cả hộp không tên.
2. Trả lời một lần đọc cũ khi đã có lần đọc mới hơn.
3. Nút Back để sửa câu vừa trả lời.
4. Danh sách món mà model đang phân vân; trang Model còn tỉ lệ chung.

Bảng và API giữ nguyên. Khi có camera, nếu cần dùng ảnh "model chưa chắc" thì cho luật chọn khung mỗi giờ tự lấy (`backend/label_signals.py`),
không dựng lại một danh sách riêng.

## 7. Màn gán nhãn
Phím, thứ tự, hai bước, nhãn mù, bản nháp và xem lại giữ nguyên. Đổi:
1. Bỏ dòng mã ảnh và tên model.
2. Bớt ngợp: chỉ hộp đang hỏi có viền cam đậm và số. Hộp chưa hỏi viền cam mảnh, mờ, không số. Hộp đã xong viền xanh mảnh có dấu tích.
3. Hai nút "Not our product" và "Can't tell" luôn trong tầm mắt; ảnh cận cảnh co theo chiều cao màn.
4. Câu nói loại khung ngắn lại; không thêm dấu hiệu nào cho khung kiểm.
5. Dải chữ đè lên ảnh dời vào bảng Keys. Bảng này tự mở ở lần gán đầu tiên trên máy đó, thay cho mục "How it works".
6. Dùng năm cỡ chữ và các linh kiện chung như mọi trang; `lib/look.test.ts` hạ từ 60 và 7 xuống 0 và 1.
7. Back của trình duyệt đóng màn chứ không rời trang; Esc thoát được cả khi thanh Brightness đang được chọn; Tab không ra khỏi màn. Đóng thì
   bàn phím về nút đã mở nó; nút đó mất thì về Start, không còn Start thì về tiêu đề thẻ đầu; ở trang Model thì về Relabel hoặc "Frames from".
8. Tên sản phẩm luôn hiện đủ, vì nhiều tên chỉ khác nhau ở cuối. Chú giải chỉ nêu những dấu đang có trên ảnh.

## 8. Dữ liệu
Không route mới. Label: `/label/home`, rồi `/products` (bản dùng chung), rồi `/shelf-events?kind=alerts`, rồi một trong hai: ảnh của alert đầu
hoặc `/label/frames/{id}`. Lượt sau chờ lượt trước (tài khoản chỉ chạy 10 Lambda cùng lúc). Home bớt lượt `/review-queue`.

Luật của alerts nằm trong một tệp có test, `lib/alert-goal.ts`, dùng chung cho Label và Home.

## 9. Kiểm
- Test: kỳ của alerts ở 25/12, 31/12, 01/01 và 05/03; thứ tự xoay vòng; bốn trạng thái; hai dòng của Home.
- Trình duyệt, cả lúc rỗng, 411 khung, camera chạy, đủ mười, quá ít, hỏng từng lượt, điện thoại, nền tối: Enter khi cửa sổ alerts đang mở
  không mở màn gán nhãn; đóng về đúng chỗ bằng X, Esc, Back; người xem vẫn mở được Photos ở Dashboard và không thấy câu hỏi; không có mã khung
  nào trên trang; người xem không gọi route nào của đội.
- Trang Label ít chữ và ít số hơn bản cũ ở cả hai cảnh.

## 10. Người làm tự quyết
Tên tệp, khoảng cách, cách chia linh kiện, thứ tự việc, chữ phụ miễn là theo mục 3 của bản 23/12.

## 11. Vì sao chữ như vậy
Một người chưa biết gì về dự án xem sáu ảnh của bản dựng đầu (25/12) rồi nói từng khối để làm gì. Họ không hiểu "Is this alert right?" phải nhìn vào
đâu, đọc dòng "Right means only 1 or 2 were left." sau cùng, không biết số dưới ảnh là của máy hay là sự thật, tưởng "alerts to check" là việc ra kệ,
và không thấy "gives the accuracy on Model" dẫn tới đâu. Chữ ở mục 3 và 4 đã đổi theo đó. Một người mới khác đọc lại thì hiểu mọi khối của trang
Label; họ chỉ còn hỏi đếm ở ảnh nào, nên câu hỏi nói rõ ảnh After.
