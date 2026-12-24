# Website gọn lại: giữ đủ trang, dọn bên trong — thiết kế

Ngày 23/12/2026. Hướng do hoang chọn: *"Hướng 2, giữ đủ trang, chỉ dọn bên trong"*. Trạng thái: hoang cho làm cùng ngày
(*"website thoải mái tùy chỉnh"*), câu trả lời ở mục 10. Cả ba đợt đã viết xong 23/12: backend live từ 14:35 cùng ngày, website chưa phát hành; chỗ làm khác bản này ở mục 14 (đợt 2) và 15 (đợt 3).

Liên quan:
- Định nghĩa số và luật của từng trang: `2026-11-24-dashboard-shelf-metrics`, `2026-11-28-shelf-not-in-view`,
  `2026-11-22-products-grouping-frame-viewer`, `2026-11-23-model-quality-page`, `2026-12-02-label-studio`. Bản này chỉ đổi
  cách trình bày, trừ những chỗ ghi ở mục 9.
- Ghi chép lúc rà (từng mục kèm file:dòng, test phụ thuộc, ảnh trước khi sửa): `milk_store_labels\website_audit_20261223\`
  trên laptop của hoang, file `audit.md` và `huong2\huong2.md`. Không để trong repo vì có ảnh cửa hàng.

## 1. Vì sao làm, thế nào là đạt

hoang, 23/12: *"đánh giá là vẫn còn nhiều chỗ chưa được gọn và có vẻ dư thừa"*. Đạt khi:

1. Mỗi trang trả lời một câu hỏi. Thứ không phục vụ câu hỏi đó thì bỏ hoặc gập lại.
2. Một việc chỉ có một cách nói ở mọi trang: số cũ tới đâu, tình trạng hàng, việc chờ đội, ngày giờ.
3. Mọi con số và lời hứa trên website đều đúng, kể cả khi camera tắt nhiều ngày.
4. Trang ngắn đi rõ rệt. Ước tính cho tài khoản quản trị, màn hình rộng 1440 px:

| Trang | Chiều cao (px) | Số chữ | Nút và ô bấm |
|---|---|---|---|
| Home | 882 → 525 | 65 → 81 | 22 → 4 |
| Dashboard | 1.235 → 1.070 | 448 → 282 | 41 → 16 |
| Category | 988 → 630 | 251 → 115 | 25 → 9 |
| Model | 3.554 → 1.250 | 1.239 → 260 | 50 → 11 |
| Label | 2.486 → 620 | 659 → 175 | 15 → 4 |
| Settings | 1.413 → 590 | 295 → 114 | 20 → 2 |
| Trang giới thiệu | 7.669 → 775 | 1.395 → 175 | 49 → 1 |

Home nhiều chữ hơn vì nay gọi tên sản phẩm đang thiếu thay cho các con số không tên.

Không nhằm tới: giao diện mới, trang mới, đổi cách đếm hàng hay định nghĩa các số của Dashboard. Giao diện sáng/tối ngày
17/12 là nền.

## 2. Các hướng đã cân nhắc

| Hướng | Được | Mất |
|---|---|---|
| 1. Gộp trang: bỏ Home, nhập Category vào Dashboard | mỗi thông tin còn một chỗ | bỏ hai trang đang có, đụng nhiều |
| **2. Giữ đủ trang, dọn bên trong (hoang chọn)** | menu và đường dẫn không đổi; mỗi trang làm riêng được | Home và Category vẫn lặp một phần Dashboard |
| 3. Vẽ lại từ đầu | | nền 17/12 và màn gán nhãn đang tốt, vẽ lại là mất công |

Với hướng 2, phần lặp phải lặp cho đúng: Home, Dashboard và Category dùng chung một dòng thời gian, một thẻ kệ và một dòng
sản phẩm, nên không thể nói khác nhau. Mỗi trang có việc riêng: **Home** nêu chỗ bất thường, **Dashboard** cho xem đủ và xem
cả kỳ, **Category** tìm một sản phẩm và xem mọi điều về nó.

## 3. Luật chung cho mọi trang

1. **Một dòng thời gian** ngay dưới tên trang ở Home, Dashboard, Category; ở Settings mỗi camera một dòng:
   `Last reading 16:40, 18 Dec (5 days ago)`, trong ngày thì `Last reading 16:40 (3 min ago)`. Có thể thêm `closed until
   06:00` hoặc `the photo does not show the shelf`; không đoán lí do nào khác. Dòng này thay dải cam về camera.
   Giờ lấy từ `displays[].last_visible_at` của `/products`, tính theo từng tiệm. Không lấy `as_of`: nó đứng yên khi kệ trống.
   Giờ mở cửa và giờ ảnh cuối cũng đi trong `displays[]`, nên không trang nào phải gọi thêm `/stores` cho dòng này.
2. **Số cũ** là khi đã qua 30 phút giờ mở cửa mà không có lần đọc nào (bằng `GAP_MINUTES` của `backend/shelf.py`). Khi đó
   dòng thời gian màu cam, `On the shelf now` thành `Last seen on the shelf`, chữ tình trạng hàng chuyển xám. Số vẫn hiện.
3. **Tình trạng hàng** có bốn chữ, một linh kiện: `In stock`, `Low`, `Out of stock`, `Not in view` (số là dấu gạch, kèm
   lúc thấy lần cuối). Sản phẩm ngoài kế hoạch không có tình trạng, chỉ ghi `Not on the shelf plan`.
4. **Reliability** là chữ xám nhỏ, viết thường: `Reliability: low`. Không ô màu. Khi không sản phẩm nào được chấm thì nói một
   lần ở đầu danh sách.
5. **Việc chờ đội** mang một tên duy nhất: `readings to check`, `frames to label`, `alerts to confirm`. Số chỉ hiện ở Home và ở
   trang làm việc đó. Cảnh báo luôn tính 14 ngày gần nhất, không theo bộ lọc; trên 200 thì ghi `200+`. Lần đọc cần kiểm chỉ
   tính những cái còn ảnh, vì hết ảnh thì không ai kiểm được nữa (từ 23/12/2026 ảnh không còn bị xoá sau 30 ngày).
6. **Nhiều nhất một nút cam mỗi trang**, cho việc chính của trang. Tải file là một nút `Export` thường, một luật chung: mở ở
   ngày có lần đọc cuối; quá 7 ngày thì ghi `Nothing to export: the last reading is of 18 Dec`.
7. **Ngày giờ** một kiểu: `16:40, 18 Dec`; hôm nay thì bỏ ngày.
8. **Phần nào hỏng thì phần đó nói:** `The shelf could not be loaded.` và nút `Try again`; các phần khác vẫn hiện. Lần làm mới
   bị hỏng thì giữ số cũ. `Photo no longer kept` chỉ nói khi API trả lời là không còn ảnh, không nói khi lượt đọc hỏng.
   Chuyện chờ duyệt tài khoản chỉ khung ngoài được nói.
9. **Giải thích một lần:** định nghĩa nằm trong mục gập `How these numbers are made` cuối Dashboard.
10. **Người xem chỉ nhận dữ liệu mà trang cần.** Mã SKU, độ tin cậy, mã lần đọc và tên người trong đội chỉ đội thấy, cả trên
    trang lẫn trong câu trả lời của API. File Export là ngoại lệ duy nhất (mục 10).
11. **Chữ:** `reading` là một lần đếm kệ, `photo` là ảnh, `frame` chỉ dùng cho ảnh được chọn để gán nhãn. `Log in`, `Log out`.
    `Right`, `Wrong`, `Unsure` cho mọi câu hỏi đúng sai.
12. **Hai tiệm trở lên:** không cộng hai kệ vào một số. Mỗi trang một tiệm một lúc, ô chọn đứng cạnh tên trang; Home mỗi tiệm
    một thẻ. Hiện có một tiệm và máy bán hàng chưa có ngày, nên các đợt đều làm cho một tiệm và không hiện ô chọn; chỉ cần không
    viết cứng mã tiệm hay mã camera nào trong code.

## 4. Từng trang

Trong hình, `<- đội` là phần người xem không thấy.

### 4.1 Home: "Kệ có thiếu gì không?", với đội thêm "Việc gì đang chờ mình?"

```
Home
Last reading 16:40, 18 Dec (5 days ago)
+--------------------------------------------------------------------------------+
| Last seen on the shelf                                   Open the Dashboard >  |
| 12 units · 1 out of stock · 1 low · 3 in stock                                 |
| [photo] TH true MILK Sữa Tươi Tiệt Trùng 180ml         0 units   Out of stock  |
| [photo] Slide Original 145g                            2 units   Low           |
+--------------------------------------------------------------------------------+
Waiting for the team                                                      <- đội
    8  readings to check  >
  411  frames to label    >
    n  alerts to confirm  >
```

- Chỉ liệt kê sản phẩm hết, sắp hết hoặc không thấy, nhiều nhất 5 mỗi tiệm. Không có gì thì một dòng: `n units · all 5 products
  in stock`. Việc nào có số 0 thì không hiện; hết việc thì ghi `Nothing is waiting for the team.`
- Dòng sản phẩm là một linh kiện dùng ở cả ba trang: ảnh, tên, dưới tên là Reliability, số, tình trạng. Hình ở đây bỏ dòng
  Reliability cho ngắn.
- Số việc chưa đọc được hiện dấu gạch, không hiện 0.
- **Bỏ:** lời chào; ô tìm kiếm Ctrl+K và gợi ý (tìm sản phẩm ở Category); cột Stores, ngôi sao, các nút "…"; Recents; khối
  Analytics (cùng số đó ở Dashboard). Code của Home từ khoảng 2.700 dòng còn khoảng 150.

### 4.2 Dashboard: "Kệ có gì, thiếu gì, và cả kỳ thế nào?"

```
Dashboard                                                                [ Export ]
Last reading 16:40, 18 Dec (5 days ago)
+--------------------------------------------------------------------------------+
| Last seen on the shelf                                         [ Shelf photo ] |
| 12 units · 1 out of stock · 1 low · 3 in stock                                 |
| (mọi sản phẩm trong kế hoạch, thiếu trước; bấm một dòng mở thẻ ở Category)     |
+--------------------------------------------------------------------------------+
Over time  [Last 14 days v] [All categories v]             Measured on 9 of 14 days
+-------------------------------------------------+  +---------------------------+
| *Availability* | Out of stock | Restocked | Units|  | What changed              |
|  81%  +4.2 pts |  n times     | 9.9 /day  |  n   |  | n alerts to confirm <- đội|
| (một biểu đồ, đổi theo ô đang chọn;             |  | Slide Original 145g       |
|  ngày không đo thì đứt nét)                     |  |  Low: 2 left · 14:15, 18 Dec|
|                                                 |  |  (5 thay đổi)  All changes|
+-------------------------------------------------+  +---------------------------+
> How these numbers are made
```

- Bốn thẻ số cũ nhập vào dòng tóm tắt và bốn ô của biểu đồ: số, so sánh và đường là một thứ. Ô đang mở có một câu nói nó đo gì.
- Bộ lọc nằm trong `Over time` và không đụng tới thẻ kệ. Người xem tải 20 thay đổi một lần như hiện nay.
- Mỗi thay đổi hai ba dòng ngắn: tên, việc xảy ra, giờ và ngày, Reliability, `Photos`. `All changes` có bộ lọc All / Alerts /
  Restocked.
- **Xác nhận cảnh báo (đội):** `Right`, `Wrong`, `Unsure` nằm dưới hai tấm ảnh, vì không xem ảnh thì không trả lời được. Trả lời
  xong mở cái tiếp theo. Một dòng nói để làm gì: `Your answers show how often alerts are right (n of 10 needed).`
- **Bỏ:** dải `Waiting for the team`, dải cam về camera, "(one cycle)" và câu giải thích, tên tiệm trên từng thay đổi khi chỉ có
  một tiệm, nút cam tải log.
- **Sửa:** trang tự đọc lại mỗi phút khi tab đang mở (hiện mở từ sáng thì vẫn số buổi sáng); `All changes` thôi ghi "0 events"
  lúc đang tải hoặc khi lỗi; danh sách sản phẩm không còn cuộn trong ô.

### 4.3 Category: "Tìm một sản phẩm và xem mọi điều camera biết về nó"

```
Category                                                                 [ Export ]
Last reading 16:40, 18 Dec (5 days ago)
[ Search products                 ]     8 readings to check · N units matched no SKU <- đội

Products                                                     Last seen on the shelf
Slide · Potato Crisps                                                      12 units
[photo] Slide Cheese 145g                                  3 units   In stock
        Reliability: medium
[photo] Slide Original 145g                                2 units   Low
...
TH true MILK · Fresh Milk
[photo] TH true MILK Sữa Tươi Tiệt Trùng 180ml             0 units   Out of stock
> 11 more products, not on this store's shelf plan
```

- **Danh sách:** thêm tình trạng hàng và giờ đọc (hiện người xem không thấy). Mỗi dòng là linh kiện dòng sản phẩm ở mục 4.1.
  Cột Category, Pack, SKU code, Confidence, nút View và ô chọn sắp xếp, trạng thái bỏ; các thông tin đó nằm ở thẻ sản phẩm.
- Dòng ngành hàng là tiêu đề mảnh, luôn mở, có tổng số khi có từ hai sản phẩm trong kế hoạch. Thứ tự A–Z, vì "thiếu trước" là
  việc của Dashboard.
- **Tìm kiếm** đứng đầu, tìm cả danh mục theo tên, ngành hàng, hãng (đội: thêm mã), không cần gõ dấu. Ô lọc ngành hàng chỉ hiện
  khi có hơn 12 sản phẩm.
- Sản phẩm ngoài kế hoạch mà camera thấy chắc chắn thì đứng trong danh sách; còn lại ở dòng gập cuối trang.

```
+----------------------------------------------------------------------+
| [photo] Slide Sour Cream & Onion 150g                            [x] |
|         Snacks / Potato Crisps · Can, 150 g · Kinh Do                |
| 4 units   In stock                   last reading 16:40, 18 Dec      |
| (ảnh kệ cắt gần, 4 lon có khung và số thứ tự)          [ Open large ]|
| Reliability: medium. Found right n% of n units in n photos.          |
| [ This reading is wrong ]                                     <- đội |
| > For tracing: mã SKU, độ tin cậy, mã lần đọc, mã ảnh         <- đội |
+----------------------------------------------------------------------+
```

- **Thẻ sản phẩm:** số trên thẻ là số của danh sách. Ảnh cho thấy số khác thì có một câu nói vì sao (số hiển thị là số giữa của
  ba ảnh gần nhất, chụp cách nhau vài giây trong một lần đọc).
- Nhãn "Validated" bỏ. `Checked: right` hoặc `Checked: wrong, it is …` chỉ hiện khi chính lần đọc đang xem đã có người trả lời.
- *(Bỏ ngày 25/12/2026 cùng hai dòng dưới nó: [vì sao, và mất gì](2026-12-25-label-team-desk-design.md).)*
- **Kiểm lần đọc (đội):** `8 readings to check` mở thẳng cái đầu tiên. Mỗi lần một ảnh, một câu hỏi `Is this reading right?`, ba
  nút như nhau `Right`, `Wrong`, `Unsure`; trả lời xong sang cái sau. `Back` quay lại cái vừa trả lời để sửa. Sau `Wrong` chọn:
  sản phẩm khác (danh sách), số khác (ô số), hoặc không có trên kệ. Lần đọc không khớp sản phẩm nào thì hỏi `What is it?`:
  chọn sản phẩm, `Not one of ours`, hoặc `Unsure`. Thay cho danh sách cũ rồi mới tới thẻ.
- `Unsure` và `Not one of ours` chỉ cất lần đọc khỏi hàng chờ, không tính là model sai. Mỗi lần đọc giữ một câu trả lời: câu sau
  thay câu trước.
- Câu "Its frame is in line for the labelling queue" bỏ. Thay bằng `Saved. 7 left to check.`
- `/category/?product=<tên>` mở thẻ một sản phẩm, `?check=1` mở lần đọc cần kiểm. Dòng sản phẩm ở Home và
  Dashboard dùng đường dẫn đầu, số `readings to check` ở Home dùng đường dẫn sau. Tên lạ thì mở danh sách.

### 4.4 Model (đội): "Model đang chạy đúng tới đâu, và có đang chạy không?"

```
Model
(o) Camera and worker: last photo 16:50, 18 Dec (5 days ago)
Live version  long-store-v1-det+slide-r1-topedge-20261210     > History and roll back
Made 10 Dec, no candidate, training is off

Accuracy                                              Frames from [ Live version   v ]
2 labelled frames on 1 day: too few to judge, it takes 10 frames on 2 days.  Label frames
+-----------------------+ +-------------------------+ +-------------------------+
| Right name            | | Right count, within 2   | | Seen when it is there   |
| 25 of 27 boxes  (xám) | | 7 of 9 counts     (xám) | | 8 of 9 products   (xám) |
+-----------------------+ +-------------------------+ +-------------------------+
Products               Named right   Found right   What went wrong
  Slide Cheese 145g    3 of 3        3 of 4        1 read as Sour Cream & Onion 150g
  ...
> Datagent KPIs: all 12, with target and sample
> By day and time of day
Daily signs, no labels needed                        Last hour   Last 14 days
> Median confidence · Flagged readings · Count jumps · Time per image · Captures per hour
> Labeller agreement                                                    <- quản trị
```

- Mười hai thẻ KPI thành một bảng gập đủ 12 dòng theo thứ tự của Datagent, có mục tiêu và cỡ mẫu. Ba số chính ở trên.
- Số thứ ba chỉ tính sản phẩm **thật sự có trên kệ**: bao nhiêu cái model thấy, bao nhiêu cái bị báo là hết. Cách cũ tính cả sản
  phẩm vắng ở hai bên là đúng, nên kế hoạch càng dài số càng đẹp: thử với 52 món, sót một trong bốn món có mặt vẫn ra 98%. API đã
  gửi đủ số để trang tự tính.
- **Ít mẫu:** ghi số đếm màu xám (`25 of 27 boxes`), không phần trăm, không xanh đỏ, tới khi đủ 10 khung trong 2 ngày.
  Câu "Not enough samples" chỉ còn một lần thay vì 25.
- Trang mở ở bản đang chạy. Một ô chọn `Frames from` thay hai ô: Live version, Last 14 days, All time, các bản cũ.
- Ma trận nhầm lẫn thành cột `What went wrong`. Biểu đồ theo ngày thành bảng nhỏ trong mục gập. Sức khoẻ hằng ngày là năm dòng
  thấy cùng lúc, bấm dòng nào mở biểu đồ dòng đó.
- `Put live`, `Discard`, `Roll back` giữ nguyên luật và bước xác nhận. Có bản ứng viên thì khối đó tự mở; `Put live` là nút cam
  duy nhất. Khi ảnh cuối đã quá một ngày, bước xác nhận nói thêm: máy đếm không nhận lệnh trong 30 phút thì không đổi gì,
  và tới khi nó trả lời thì lệnh này chặn các lệnh khác.
- **Sửa:** mục tiêu 75% gắn vào `Exact + minor` chứ không vào `Minor error`; sai số của lượt kiểm 5 phút lấy trị tuyệt đối
  (hiện thừa và thiếu bù nhau thành 0); ngày làm ra bản release ghi là `Made`, không phải `Live since`; máy tắt nhiều ngày
  thì chấm màu cam, không còn ghi "store is closed".
- Các dòng về lượt kiểm 5 phút ghi `last 15 days`, vì chỉ được giữ 15 ngày; khi rỗng thì ghi dấu gạch và lí do.
- **Bỏ:** mục "nhãn của bạn đã đi đâu" (Label nói việc đó).

### 4.5 Label (đội): "Gán nhãn gì tiếp, và câu trả lời của mình đã đổi được gì?"

> 25/12/2026: mục này được thay bằng [thiết kế trang Label của 25/12](2026-12-25-label-team-desk-design.md).

```
Label
411 frames to label, newest from Fri 18 Dec (5 days ago)

Each opening hour gives two frames. The scored one counts in the accuracy on Model and in
Reliability. The training one changes nothing while training is off; its answers are stored.
+--------------------------------------------------------------------------------+
| Fri 18 Dec                  19 frames    261 answers, about 53 min [Start Enter]|
| Thu 17 Dec                  31 frames    456 answers, about 1.5 h   Only this day|
| Wed 16 Dec                  32 frames    329 answers, about 66 min  Only this day|
| > 12 older days, back to Fri 4 Dec                                              |
+--------------------------------------------------------------------------------+
What your answers did
You have labelled no frame in the last 7 days.
How it works  (hai dòng)
```

- Mười lăm thẻ thành một danh sách, mỗi việc một dòng, đúng thứ tự máy chủ gửi. Câu "What it does" in một lần cho mỗi loại việc,
  không phải 15 lần, và **nói theo trạng thái thật của vòng train**: tắt thì nói tắt.
- `Start` chạy như hiện nay, lần lượt qua mọi việc; gập ngày cũ chỉ là giấu dòng.
- **Màn gán nhãn:** phím, thứ tự và luật nhãn mù không đổi. Chỉ bớt chữ thừa và sửa ba chỗ: ghi `19 left` (khung theo giờ của
  ngày đó còn chờ) thay cho `2 of 22`, số không bao giờ tới đủ khi có khung bị bỏ qua; dải ngày không đè lên nút độ sáng; hộp
  đã trả lời dùng một màu xanh có dấu tích thay cho 16 màu trái với màu lon.
- Màn hình hẹp hơn 768 px: không có nút Start, một dòng `Labelling needs a computer screen.`

### 4.6 Settings: "Mỗi tiệm đang được đặt thế nào?"

```
Settings
Demo Store S01                                                    [ Edit ] <- quản trị
Ho Chi Minh City
Camera CAM-S01-A: last reading 16:40, 18 Dec (5 days ago)
Opening hours   06:00 to 22:00
Shelf plan      5 products
  Slide · Potato Crisps: Cheese 145g, Hot & Spicy 160g, Original 145g, Sour Cream & Onion 150g
  TH true MILK · Fresh Milk: TH true MILK Sữa Tươi Tiệt Trùng 180ml
Seen in the last 7 days, not on the plan: Slide Barbecue 150g              <- quản trị
> Import files                                                             <- quản trị
Every time on this site and in the CSV files is in Vietnam time (UTC+7).
```

- Mỗi tiệm một thẻ để đọc, ai cũng thấy như nhau. Người xem thấy chữ thay cho 18 ô bị khoá. Quản trị bấm `Edit` mới thấy ô tích,
  chia ba nhóm: đang trong kế hoạch, có thấy trên kệ, sản phẩm khác (gập).
- Ô xanh "Active" bỏ; dòng thời gian của camera nói thay.
- `Use suggestion` bỏ: nhóm "có thấy trên kệ" làm việc đó mà không xoá kế hoạch. Không lưu được danh sách rỗng đè lên một kế
  hoạch đang có khi 7 ngày qua camera không thấy gì. Lưu riêng giờ mở cửa thì luôn được, kể cả tiệm mới chưa có ảnh.
- **Nhập file chỉ đổi những cột có trong file**; ô trống không đổi gì, `True`/`False` được hiểu đúng. Kết quả hiện ngay tại chỗ bấm.
- Thẻ Account bỏ trên máy tính (menu tài khoản đã có); trên điện thoại nó nằm cuối Settings.

### 4.7 Khung quanh các trang

- Menu giữ nguyên trang và thứ tự, không thêm số. Quyền ghi bằng chữ: Administrator, Team, Viewer.
- **Điện thoại:** thanh dưới cùng có biểu tượng kèm tên trang, thay cho dải biểu tượng không tên bên trái. Trang rộng thêm 56 px.
- **Tài khoản chờ duyệt:** một khung thay cho mọi trang, có `Check again` và `Log out`. Tám câu nói về duyệt nằm trong các trang bỏ hết.
- Tab trình duyệt ghi `Dashboard · Project A`, dùng biểu tượng của website.

### 4.8 Ba trang công khai: giới thiệu, đăng nhập, đăng ký

```
(logo) Project A                                                      (sáng/tối)
        What is on the shelf, and what has run out
        Project A reads a shop's shelf through a camera, so you can check the
        stock from anywhere. It is a pilot.
        (  Log in  )
        What you see       In stock · Low · Out of stock · Not in view, mỗi chữ một dòng
        How it works       A camera looks at the shelf > Software counts > You read the result
        People in the picture
        Before a picture is stored, software blurs the faces and heads it finds. It can still
        miss someone, so pictures stay private: only the team and approved accounts can open
        them. No video is recorded. Blurred pictures are kept to check and improve the counting.
```

- **Trang giới thiệu** viết lại thành một trang ngắn, không có con số, lời trích, sao đánh giá, ảnh minh hoạ hay tên sản phẩm. Một
  test chặn chữ số, dấu %, dấu ngoặc kép và "every face" quay lại. Bỏ được khoảng 2.300 dòng code và 6 file ảnh.
- **Đăng nhập, đăng ký:** mỗi bước một khung cùng kiểu: tên, một câu, ô nhập, lỗi nếu có, một nút cam, một liên kết ở chân. Đăng ký
  còn một ô mật khẩu có nút xem. Giữ nguyên đăng ký, duyệt tài khoản và mã xác thực hai bước.
- **Sửa:** lỗi nói bằng câu dễ hiểu thay câu gốc của AWS; đăng ký dở trước bước mã email thì đăng nhập sẽ mở lại đúng bước đó; tài
  khoản vừa được duyệt không phải chờ tới một giờ; đã đăng nhập mà mở `/login` thì vào thẳng Dashboard.

## 5. Linh kiện chung

Hiện có 23 bản chép của nút cam, 22 hộp thông báo, 9 cửa sổ, 15 cỡ chữ, 23 kiểu viết giờ. Thay bằng:

| Ở đâu | Gồm |
|---|---|
| `components/ui/` | `Page`, `Card`, `Button` và `IconButton`, `Notice` và `LoadFailed`, `Dialog` (480, 680, 820, đầy màn hình), `Select`, `TextField`, `StockState` |
| `components/common/` | `ReadingLine`, `ShelfCard`, `ProductRow`, một `FrameView` thay hai trình xem ảnh, `ExportCsvButton` |
| `lib/` | `reading-line.ts` (luật 1 và 2), `time.ts`, `format.ts` |

- Năm cỡ chữ: 12, 13, 15, 24, 28. Ô nhập trên điện thoại 16 px để iPhone không tự phóng to.
- Chữ xám và nút cam đậm thêm một chút để đạt tương phản 4,5.
- Trong ảnh kệ, màu và tên ở chú thích mang nghĩa; số thứ tự trên hộp chỉ dùng ở thẻ sản phẩm.
- Một linh kiện được viết cùng trang đầu tiên cần nó, không viết trước. Bản chép cũ và linh kiện mới được đứng cạnh nhau giữa hai đợt.
  Một test đếm số bản chép còn lại; số đó chỉ được giảm.
- Không đụng: phím và cách vẽ trên ảnh của màn gán nhãn, trừ màu của hộp đã trả lời (mục 4.5).

## 6. Backend

Chưa có ai ngoài đội dùng website (hoang, 23/12), nên backend lên **một lần**, kể cả phần bớt trường của người xem. Từ lúc đó tới
khi website mới lên, tài khoản người xem trên bản live 04/12 sẽ lỗi khi mở thẻ sản phẩm, vì bản đó đọc `validation` và độ tin cậy mà
không phòng khi thiếu; tài khoản của đội không bị gì.

| Khi nào | Việc | Khoảng (dòng) |
|---|---|---|
| **Đợt 1**, chung cho mọi trang | `/stores` trả đúng 11 trường trang dùng: `store_id`, `store_name`, `district`, `address`, `camera_id`, `status`, `categories_in_view`, `last_capture_timestamp`, `has_recent_capture`, `open_time`, `close_time`; `/settings` cũng vậy | 16 |
| | Tên người sửa kế hoạch và hàng chờ kiểm chỉ trả cho đội; thẻ sản phẩm bỏ các dòng thô không trang nào đọc; câu trả lời cho người xem không có độ tin cậy, mã và `validation` | 20 |
| | `displays[]` thêm `updated_at`, `open_time`, `close_time` | 3 |
| | Giữ ngày của ảnh cuối sau 7 ngày (mất khỏi website từ 16:50 ngày 25/12; lên trễ thì hiện lại, không mất dữ liệu) | 6 |
| | Nhập file và nạp dữ liệu mẫu chỉ ghi cột được gửi; từ chối danh sách rỗng theo mục 4.6 | 45 |
| | Trình duyệt nhớ câu trả lời CORS 2 giờ, để lượt đọc lại không tốn hai lượt Lambda | 1 |
| **Đợt 1**, cho từng trang | Dashboard: `/kpi` thêm số lần hết hàng và số đơn vị trung bình của kỳ | 4 |
| | Category: `validation` nói về đúng lần đọc đang xem; thêm `unsure`, `not_ours`; mã của lời sửa lấy từ mã lần đọc nên câu sau đè câu trước | 37 |
| | Model: thời gian xử lí theo bản đang chọn | 3 |
| | Label: khung kiểm nằm chung dòng với ngày mới nhất, không có dòng nào thì cũng không tính vào số chờ; đếm riêng khung chấm điểm | 10 |
| **Sau đợt 3** | Xoá các route và trường không bản website nào còn gọi | phần xoá |
| **Trước tiệm hoặc camera thứ hai** | `/products` nhận `store_id` cho Dashboard và Category, và một câu trả lời chia theo tiệm cho Home; các số của Model và hàng chờ gán nhãn nhận `camera_id` | 40 |

Website mới phải chạy được khi backend chưa lên: phần thiếu là dấu gạch hoặc không hiện.

## 7. Tình huống phải chạy đúng

| Tình huống | Website phải |
|---|---|
| Camera tắt nhiều ngày (hiện nay) | dòng thời gian cam có ngày và tuổi; số cũ vẫn hiện, chữ xám; không nói là hỏng |
| Từ 25/12: các danh sách 7 ngày rỗng | vẫn còn ngày của ảnh cuối; Export nói không có gì để tải |
| Từ 01/01/2027: 14 ngày rỗng | `No reading in the last 14 days. The last was at 16:40, 18 Dec.`; ô số là dấu gạch |
| Một phần đọc hỏng | chỉ phần đó báo, có `Try again` |
| 47 sản phẩm | Home 5 dòng rồi `and 7 more`; Dashboard 12 dòng rồi `Show all`; Category có ô lọc ngành hàng |
| Sản phẩm chưa có ảnh | ô xám trung tính, dòng không xô lệch |
| Tài khoản AWS chạy tối đa 10 Lambda | số lượt đọc khi mở trang giảm: Dashboard 10 → 6, Model 8 → 5, Home 7 → 5 |

## 8. Các đợt

Ba lần phát hành thay vì chín: chưa có người ngoài dùng nên không cần đi từng bước nhỏ, và mỗi lần phát hành đều phải kiểm lại mọi
trang. Mỗi lần vẫn do hoang gõ lệnh. Trong một đợt, mỗi trang là một commit riêng có test.

| Đợt | Gồm, theo thứ tự làm | Ghi chú |
|---|---|---|
| 1 | Backend: mục 6, trừ hai dòng cuối | |
| 2 | Bỏ code không dùng; linh kiện và khung quanh các trang; Settings; trang giới thiệu; Dashboard; Category; Home | lần đầu giao diện 17/12 lên live, nên kiểm mọi trang |
| 3 | Model; Label; đăng nhập và đăng ký | đăng nhập làm sau cùng và thử bằng tài khoản kiểm trước, vì sai là khoá cả đội ở ngoài |
| Sau này | Backend theo tiệm và ô chọn tiệm | khi có ngày cho tiệm thứ hai, làm trước ngày đó |

**Với Nhật:** trang giới thiệu, Home và giao diện 17/12 là phần Nhật làm. Không phải chờ, nhưng báo trước khi gộp đợt 2 vào `main`, để
Nhật đẩy lên GitHub code còn ở máy mình: Home từng bị bỏ rồi quay lại, và có lần một tuần việc đang live bị đè mất vì hai bên làm riêng.

## 9. Quyết định cũ: giữ gì, đổi gì

Các thay đổi vượt ra ngoài việc trình bày:

- **Home** mất ô tìm kiếm Ctrl+K, Recents, cột Stores và khối Analytics; còn thẻ kệ và danh sách việc chờ (mục 4.1).
- **Trang giới thiệu** được thay toàn bộ bằng một trang ngắn (mục 4.8).
- **Category:** dòng gom theo thương hiệu và dòng (22/11) không còn là dòng bấm để mở, mà là tiêu đề luôn mở. Việc gom và số của
  từng dòng giữ nguyên.
- **Model:** số chính thứ ba chỉ tính sản phẩm thật sự có trên kệ; sai số của lượt kiểm 5 phút lấy trị tuyệt đối; ít mẫu
  thì không chấm (mục 4.4). Mười hai KPI theo định nghĩa của Datagent vẫn đủ và không đổi.
- **Settings:** bỏ nút `Use suggestion` (mục 4.6).
- **Màn gán nhãn:** hộp đã trả lời có một màu thay cho 16 màu (mục 4.5).

Các quyết định khác:

- **Giữ, đổi hình thức:** Reliability trên từng thay đổi (24/11) thành chữ xám. Người xem vẫn đọc được kế hoạch kệ (24/11), bằng chữ.
- **Giữ nguyên:** `N units on the shelf matched no SKU` ở Category, chỉ đội thấy (22/12). Không số bán, không số bịa, website tiếng
  Anh. Không thấy thì không phải hết hàng (28/11). Nhãn mù. Mỗi số trên Dashboard có một câu nói nó đo gì (24/11).

## 10. hoang đã trả lời (23/12)

- *"hiện tại website chưa có ai ngoài team tôi nên không lo vấn đề này. website thoải mái tùy chỉnh"*: làm theo các đề xuất đã nêu.
  Model chưa đủ 10 khung trong 2 ngày thì chỉ ghi số đếm, không phần trăm, không xanh đỏ. Người xem vẫn tải được file Export, vì đó là
  định dạng của chính Datagent.
- *"giữ lại mọi data hiện có để nghiên cứu, vì đã được sự đồng ý"*: câu "Blurred pictures are kept to check and improve the counting"
  được đăng, và mục "Data and privacy" của `README.md` sửa cho khớp. Không đóng hay xoá khung gán nhãn nào.
- *"khung gán nhãn cứ để bạn gán toàn bộ"*: 411 khung đang chờ do agent gán một lần, dưới tên riêng của agent. Đây là việc một lần, không
  phải một bước của vòng train.

## 11. Người làm tự quyết

Tên file và cách chia linh kiện, khoảng cách, cách viết test, thứ tự việc trong một đợt, chữ phụ miễn là theo mục 3.

Phải thử trước khi viết, vì mới đọc trong tài liệu AWS: Cognito trả lời gì khi địa chỉ chưa xác nhận mã đăng nhập, và những kí tự nào
được tính là kí hiệu trong mật khẩu. Thử một lần bằng tài khoản kiểm; không đúng như tài liệu thì giữ câu từ chối dễ hiểu.

## 12. Kiểm thế nào

- Test cho mọi hàm trong `lib/` và cho từng luật ở mục 3 có thể kiểm bằng code (dòng thời gian, số cũ, tên việc chờ, Export).
- Trước mỗi lần phát hành: bản build chạy trên laptop với API thật, hai tài khoản (người xem, đội), máy tính, điện thoại, sáng và
  tối; so ảnh trước và sau. Đo lại chiều cao, số chữ, số nút theo bảng ở mục 1.
- Các công cụ kiểm trang live đọc chữ và thuộc tính trên trang: sửa cùng đợt với trang (danh sách ở mục "Depends on it" của bản rà).

## 13. Không làm trong đợt này

- Bỏ hay gộp trang, thêm trang, đổi định nghĩa các số của Dashboard, đổi model, bật lại vòng train.
- Camera thứ hai trong cùng một tiệm: tồn kho đang giữ một dòng cho mỗi tiệm và sản phẩm, nên hai camera sẽ ghi đè nhau. Việc đó cần
  thiết kế riêng.
- Cho quản trị viết tay lí do camera tắt: tuổi của lần đọc cuối đã đúng và không ai phải nhớ sửa.
- Không hỏi các hộp nằm dưới vùng làm mờ mặt: cần worker lưu vùng mờ, làm riêng.
- Báo có tài khoản mới chờ duyệt: làm riêng, trong việc kiểm hằng ngày.
- Reliability chỉ tính theo bản đang chạy: từ 25/12 cửa sổ 14 ngày chỉ còn khung của bản này. Xét lại trước lần đổi model tới.

## 14. Đợt 2 làm khác bản này ở đâu

- **Backend thêm hai việc** (cùng bản phát hành với đợt 1): ngành hàng không được đếm lần nào thì xu hướng và nhịp bổ sung là
  trống, không phải 0; sản phẩm ngoài kế hoạch mà camera còn nghi ngờ thì người xem nhận số 0, vì trang của họ không được
  biết là nghi ngờ nên không tự gập lại được.
- **Câu về Reliability** không nói ai đã kiểm ảnh ("photos checked", không phải "photos the team checked"): 411 khung ngày
  23/12 do agent gán theo lời hoang.
- **Home** giữ dòng Reliability dưới tên sản phẩm (hình ở mục 4.1 bỏ cho ngắn). **Settings** ghi đủ tên sản phẩm.
- **Kế hoạch kệ:** tập ô tích không đổi thì chỉ lưu giờ. Nhờ vậy tiệm đang dùng danh sách tự động vẫn tự động sau khi đặt giờ.
- **Khoảng không đo** qua đêm hay nhiều ngày ghi cả ngày bắt đầu: `between 16:50, 18 Dec and 06:00 (not measured)`.
- **Phiên đăng nhập:** mất kết nối tới máy chủ đăng nhập không còn làm người đang dùng bị đăng xuất; đăng xuất đúng lúc token
  đang được làm mới thì phiên cũ không sống lại.
- **Người xem** cũng không nhận câu trả lời của đội trên từng cảnh báo, số đơn vị không khớp SKU và các số về máy đếm; ảnh kệ
  của họ không vẽ món còn nghi ngờ ngoài kế hoạch (luật 10).
- **Thứ tự phát hành:** backend trước, website sau.

Đo thật ngày 23/12/2026 (tài khoản quản trị, 1440 px, dữ liệu live), trong ngoặc là ước tính ở mục 1:

| Trang | Chiều cao (px) | Số chữ | Nút và ô bấm |
|---|---|---|---|
| Home | 481 (525) | 71 (81) | 5 (4) |
| Dashboard | 1.141 (1.070) | 283 (282) | 21 (16) |
| Category | 629 (630) | 103 (115) | 9 (9) |
| Settings | 525 (590) | 117 (114) | 4 (2) |
| Trang giới thiệu | 785 (775) | 175 (175) | 1 (1) |

Dashboard nhiều nút hơn ước tính vì năm dòng sản phẩm nay bấm được, mở thẻ ở Category. Điện thoại 390 px: Dashboard 2.749 → 1.959 px.

## 15. Đợt 3 làm khác bản này ở đâu

- **Model:**
  - `What went wrong` ghi lỗi nhiều đơn vị trước, bỏ phần đầu tên mà hai sản phẩm có chung; hộp đặt lên hàng khác ghi `2 boxes on other goods`.
  - Câu về hộp ngoài phạm vi nay nói đúng thứ được đếm: `7.3% of the boxes could not be judged ... and are left out of every number.` Câu cũ gọi chúng là hàng không
    phải của mình và khuyên khoanh vùng.
  - Luật đủ mẫu áp cho từng con số: ngoài 10 khung trong 2 ngày, chính số đó phải có từ 20 lượt đếm.
  - Ảnh cuối quá một ngày thì bước xác nhận nói máy đếm bỏ lệnh sau 30 phút (`ops/decide.py`), không nói lệnh sẽ chờ.
- **Label:** câu giải thích từng loại việc nằm trong khung danh sách; việc của vòng train và việc so sánh có nút `Only these`; trong màn gán nhãn, dấu tích đứng ở nút sản phẩm, không
  ở trên ảnh. Bản nháp lưu theo tài khoản.
- **Đăng nhập và phiên:**
  - Mỗi lượt gọi Cognito có hạn 10 giây, quá thì `No connection. Try again.` Mở trang với token hết hạn thì chờ nhiều nhất 3 giây rồi dùng danh tính đã lưu; số liệu vẫn phải chờ token mới.
  - Đăng xuất hay đổi tài khoản ở một tab thì các tab khác theo ngay. Trước đây tab cũ có thể ghi câu trả lời dưới tên người mới.
  - Đăng ký bằng địa chỉ đã có tài khoản: `This email already has an account. Log in instead.`, kèm nút xin mã mới cho người chưa từng nhập mã.
- **Đã thử trên Cognito thật (23/12, tài khoản kiểm):** địa chỉ chưa xác nhận + đúng mật khẩu thì nhận `UserNotConfirmedException`; mật khẩu yếu thì Cognito chỉ nêu một luật, kí hiệu xét sau
  cùng; lệnh gửi lại mã được nhận cả với tài khoản đã xác nhận, nên trang không tự gửi.
- **Còn lại, đã biết, chưa sửa:** hai tab đổi phiên trong cùng 10 giây thì một tab có thể phải đăng nhập lại; lượt làm mới phiên lâu hơn 3 giây thì mỗi lượt đọc tự làm mới một lần.

Đo thật ngày 23/12/2026 (tài khoản quản trị, 1440 px), trong ngoặc là ước tính ở mục 1:

| Trang | Chiều cao (px) | Số chữ | Nút và ô bấm |
|---|---|---|---|
| Model, 2 khung đã gán | 1.275 (1.250) | 275 (260) | 11 (11) |
| Model, dữ liệu live: 132 khung | 1.456 | 395 | 11 |
| Label, 15 ngày chờ | khoảng 550 (620) | 167 (175) | 4 (4) |
| Đăng nhập | 338 | 14 | 6 |
| Đăng ký | 381 | 40 | 5 |

Model dài hơn ước tính khi có nhiều khung vì mỗi sản phẩm có thêm lỗi để kể. Điện thoại 390 px: Model 6.401 → 2.495 px.
