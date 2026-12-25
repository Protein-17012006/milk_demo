# Trang Model: máy đếm đúng bao nhiêu, mất ở đâu, từng ngày ra sao — thiết kế

*25/12/2026. hoang chọn trong bốn bản bấm được bằng số thật: "chốt bản D". Thay mục 4.4 của [bản 23/12](2026-12-23-website-tidy-design.md)
và phần hiển thị của [bản 23/11](2026-11-23-model-quality-page-design.md).*

## 1. Vì sao

hoang, 25/12: trang Model cần "1 đợt nâng cấp lại về cách thông tin được hiển thị, hiện tại datagent không strict về dữ liệu", để "observation
model performance, monitoring".

Trang đang live nói sai điều quan trọng nhất. Ba số to đều đẹp (96,7%, 84,4%, 94,7%), trong khi trên 100 đơn vị thấy được trên kệ máy chỉ đếm
đúng 80. Ngày 09/12 hai thùng kẹo che lon, máy thấy 36 trên 222 đơn vị suốt 13 giờ mà trang vẫn sẽ ghi 95,2% màu xanh. Phát lại 18 lần
model hay dây chuyền đếm đã hỏng thật từ 22/11: trang đang live thấy ngay 2, thấy một phần 6, không thấy 10.

**Đạt là:** mở trang thì biết bốn điều mà không cần bấm: đếm đúng bao nhiêu trên 100, phần sai nằm ở đâu, từng ngày ra sao và hôm nay có gì lạ,
bản nào đang chạy. Trang đứng vững khi camera đã tắt, và không vơi đi theo ngày.

**Không làm:** đổi cách đếm; đổi luật gán nhãn mù; một "điểm sức khoẻ" gộp; ước lượng độ đúng khi không có nhãn; danh sách việc cho đội (việc
của đội chỉ ở trang Label).

## 2. Các hướng đã cân nhắc

| Hướng | Được | Mất |
|---|---|---|
| A. Ảnh kệ có dấu, cạnh chín kệ nhỏ | thấy tận mắt chỗ sót | xu hướng dài yếu |
| B. 100 đơn vị, phần mất mở ra năm ảnh | nói rõ nhất sai ở đâu, vì sao | theo dõi từng ngày yếu |
| C. Mỗi ngày một dòng | theo dõi tốt nhất, bền nhất khi đổi camera | muốn biết sai ở đâu phải bấm |
| **D. Phần trên của B, rồi C (hoang chọn)** | đủ cả hai việc | trang dài hơn; phải vẽ mép khay cho mỗi góc đặt camera |

## 3. Trang

```
Model
Not counting. Last reading 16:40, 18 Dec (7 days ago)   Everything below is about 10–18 Dec.
[dải câu hỏi: chỉ khi có gì lạ]
+- Of 100 units you can see on the shelf -------------------------------------------------------------+
|  80 right      17 missed >      3 called something else >                                           |
|  [########################################################################][            ][##]        |
|  Likely between 76 and 84. Single days: 66 to 88. The labels can be wrong too; ...                  |
|  119 photos, 10–18 Dec. An AI agent labelled 111, two people 8. Nobody has rechecked ...            |
|  [ảnh]            [ảnh]            [ảnh]              [ảnh]               [ảnh]                      |
|  8 Back row       6 Lower shelf    3 Called something 2 TH true MILK,     1 Front row                |
|  147 of 647 ...   114 of 197 ...   else  48 of 1,504  18 Dec  0 of 36     18 of 895 ...              |
|  [chín cột ngày]  [chín cột]       [chín cột]         [chín cột]          [chín cột]                 |
|  See the 34 places > ...                                                                            |
+-----------------------------------------------------------------------------------------------------+
+- Day by day ----------------------------------------------------------------------- [Earlier days] -+
|  Day       Units per photo, 06:00 to 21:00        Of 100 units, right        What stood out          |
|  18 Dec >  ____________________            14     [##########][      ][#] 66  TH true MILK: seen ... |
|  17 Dec >  ______________________________  15     [##############][  ]    85                         |
+-----------------------------------------------------------------------------------------------------+
+- What you can rely on: The name. / The count. / Zero. -----------------------------------------------+
+- Live version, since 10 Dec ...                    [Roll back] Off while the counting machine is off. +
> By product  > Signs that need no labels  > All versions  > How this is measured  > Download the numbers
```

### 3.1 Dòng đầu trang
Cùng hàm và cùng màu với Home, Dashboard, Category (`lib/reading-line.ts`). Máy im thì thêm "Everything below is about 10–18 Dec."

### 3.2 Dải câu hỏi
Chỉ hiện khi một luật kêu, tối đa hai câu, viền cam, **luôn là câu hỏi, không kết luận**: số tụt có khi vì hàng vơi thật.
1. *Tụt một nửa:* số giữa của sáu lần đọc sau không quá nửa của sáu lần trước, kệ vẫn trong ảnh. Hết khi hai lần đọc liền về trên nửa mức cũ.
2. *Món biến mất:* món trong kế hoạch kệ hôm qua có ở từ 50% số lần kiểm, hôm nay tới 15%, sau ít nhất 24 lần kiểm.
3. *Kệ mà không có gì:* lần đọc gần nhất thấy kệ mà đếm 0.

Trái: hai ảnh, trước lúc tụt và mới nhất, khung trắng mảnh quanh cái máy đếm, không ghi tên. Phải: câu chữ và đường số đơn vị của hôm qua và hôm nay, có tên đại lượng, giờ ở hai đầu
và số ở đầu, ở cuối. Đường vẽ từ từng lần đọc chứ không từ trung bình giờ, để số trên đường khớp số trong câu.
"Units per photo fell from 13 to 2 at 06:55 and have stayed there. The shelf is still in the photo." · "Slide Original 145g was there in 125 of 151 checks yesterday, and in 4 of 52 today." · "Sold out, or not seen? Only the photos can tell."

### 3.3 Thẻ 100 đơn vị
- Ba số cộng đủ 100, tính trên đơn vị mà người đọc được vị. Bấm "missed" hay "called something else" thì mở cửa sổ ảnh.
- **Khoảng "Likely between"** tính theo ngày, vì ảnh cùng một ngày giống nhau. Kèm câu "The labels can be wrong too; this range does not include that."
- Ảnh nào người gán không đánh dấu cái sót thì không vào phép đếm sót, và dưới ảnh đó ghi "Missed units were not marked in this photo." Luật tự nhận ra: trong ảnh của một người gán, một ngày, không
  ảnh có hàng nào có dấu sót, và có từ 3 ảnh như vậy hoặc ngày đó người gán khác có đánh dấu. Bản đang chạy có hai ảnh như vậy (06:40 và 07:05 ngày 18/12). Mọi số trong tài liệu này đã bỏ hai ảnh đó.
- **Đợt gán.** Điểm của một bản chỉ tính trên đợt gán gần nhất: đoạn dài nhất các ngày có nhãn gần đây, tối đa 14 ngày, mà một người gán từ 85% số ảnh.
  Hai người đánh dấu cái sót khác nhau thì ra hai điểm khác nhau.

| Trạng thái | Khi nào | Vẽ |
|---|---|---|
| đủ | từ 30 ảnh có hàng và từ 7 ngày | như trên |
| sớm | từ 30 ảnh, 3 đến 6 ngày | thanh nhạt, thêm "Early score, 4 days" |
| chưa có | dưới 30 ảnh hoặc dưới 3 ngày | khung viền đứt "No score yet: 7 of 30 photos labelled, the newest from 4 Dec.", dưới là điểm bản trước màu xám nếu có |
| cũ | có dải câu hỏi, hoặc hơn 7 ngày chạy chưa có nhãn | cả khối xám, "Score from photos up to 16 Dec. It may not hold today." |

- **Các nhóm mất**, xếp theo số đơn vị mất, mỗi đơn vị mất chỉ thuộc một nhóm, cộng đủ phần sót và gọi nhầm. Xét lần lượt: món bằng 0 cả ngày (tên nhóm tự sinh: món và
  ngày), gọi nhầm, rồi chỗ đứng (hàng trước, hàng sau, tầng dưới). Mỗi nhóm: một ảnh cắt có dấu ở đúng chỗ kèm "Missed in 9 of the 11 photos where it was there", con số, một câu có mẫu số và số chỗ, cột nhỏ theo ngày, "See the 34 places".
  Dưới năm cột một dòng: "Bars: share missed or misnamed each day. Pale: fewer than 30 units that day. Dashed: none on the shelf that day." Thẻ phải nằm trọn trong 816 px: chú thích ảnh tối đa hai dòng.
- Đơn vị bị che tới mức không ai đọc được vị ghi riêng một dòng ở cuối thẻ, kèm số khi tính cả chúng.
- Camera chưa có mép khay thì chỉ chia sót và gọi nhầm: "Not split by place: no shelf line was drawn for these days."
- Camera chạy mà không luật nào kêu: "Nothing unusual since 06:00 today. That does not mean right: on 10–16 Dec it missed 16 of 100, and nothing here would have shown it."

### 3.4 Day by day
- Chín hàng, mới nhất trên cùng, có vạch khi sang bản trước; "Earlier days" mở các hàng cũ. **Không khoảng nào đếm lùi từ hôm nay**: camera tắt thì trang đứng yên.
- Mỗi hàng: đường số đơn vị mỗi ảnh theo giờ (một thước 0 đến 25 cho mọi hàng, đứt ở giờ kệ không trong ảnh), số giữa của ngày, thanh đúng, sót, gọi nhầm, và "What stood out" (luật đã kêu, đổi bản, món làm lệch
  ngày từ 10 điểm). Đường và thanh là hai phép đo khác nhau: không tô khoảng giữa chúng.
- Ngày chưa có nhãn: "not labelled yet". Ngày người gán không đánh dấu cái sót: "missed units were not marked". Không vẽ thanh gần đầy cho những ngày đó.
- Mọi thanh dài bằng nhau; cỡ mẫu nhỏ ghi ở cột "What stood out". Trên điện thoại số đi kèm đơn vị: "14 units", "69 right".
- Số "now" chỉ khi lần đọc cuối thấy kệ; tiệm đóng thì "18 at 21:00", không bao giờ "0 now".
- Bấm một hàng thì mở ngay dưới nó: sót và gọi nhầm theo món, bao nhiêu lần đọc thấy kệ, ai gán, "Open the 11 photos". Hàng đang mở không tự đóng khi bấm "Earlier days".

### 3.5 What you can rely on
"The name. When it counts a unit, the name is right 1,456 times of 1,511. Weakest: Slide Barbecue 150g. Of 62 units it called Barbecue, 48 were." · "The count. More often low than high. Of 547 counts of one product in one photo: 277 exact, 239 low, 31 high." ·
"Zero. When it says 0 units, the product may still be there: Hot & Spicy was, 11 of 13 times; Barbecue 6 of 61; TH true MILK 9 of 107." Số "0" chỉ tính trên ảnh có hàng,
luôn chia theo món, và một ảnh chỉ tính là "nói 0" khi không có hộp nào mang tên món đó, kể cả hộp không chấm được.

### 3.6 Bản model
- Một câu nói bản này khác bản trước ở đâu; điểm của bản trước kèm ngày và khoảng, và câu "Other days and another shelf: part of the gap is the shelf." Chỉ đặt hai điểm cạnh nhau khi cùng ảnh, hoặc
  hai đợt gán có cùng một người gán chính; không thì "Cannot compare yet: the two were labelled in different ways."
- **Bản ứng viên đang chạy song song:** khối này lên ngay dưới thẻ đầu, có bảng hai cột "Live" và "New" trên cùng ảnh, đủ hai chiều (lúc có kệ và lúc bàn trống). Số đúng chỉ
  tính trên khung `AUD-`: khung `CMP-` được chọn vì hai bản đọc khác nhau, cộng vào thì bản mới trông tốt hơn thật. Bị dừng thì bảng ở lại kèm lí do bằng chữ thường:
  "Stopped automatically at 22:40, 8 Dec: on some night photos of the empty table it drew more boxes than the live version. Over all night photos it drew fewer, 82 against 257."
- Put live, Discard, Roll back giữ luật đang có (chỉ `team_admin`, có xác nhận, một yêu cầu một lúc). **Thêm một khoá:** ảnh cuối quá 24 giờ thì cả ba tắt, "Off while the counting machine is off." Lí do ở mục 5.4.

### 3.7 Phần gập
- **By product:** thật có, đúng, sót, gọi nhầm thành gì, "Said 0, but it was there".
- **Signs that need no labels:** hôm nay cạnh mức thường của cùng những giờ đó; tự mở khi camera chạy. Câu cuối: "None of these can see a missed unit. Only labelled photos can."
- **All versions**, **How this is measured**, và **Download the numbers**: tệp CSV đủ 12 KPI của khách với mục tiêu và cỡ mẫu, theo món, theo ngày.

### 3.8 Cửa sổ ảnh
Mở từ mọi con số lỗi, mọi nhóm, mọi ngày. Trái là ảnh có dấu, dưới là dải giờ của đúng chỗ đang xem; phải là danh sách chỗ, sót nhiều ảnh nhất trước ("Hot & Spicy. Missed in 9 of 11 photos, 18 Dec."). Một *chỗ* là một đơn vị
đứng yên một nơi trong một ngày. Chân: giờ chụp và ai gán. Phím mũi tên sang chỗ kế và không mất tiêu điểm, Esc đóng, Back đóng cửa sổ chứ không rời trang. Trên điện thoại chọn một chỗ thì ảnh cuộn vào tầm mắt.
**Số trên nút, số ở tiêu đề và tổng của danh sách phải bằng nhau:** món và vùng của mỗi dấu lấy theo từng ảnh, không theo số đông của chỗ. Hộp người không chấm được vẽ bằng dấu xám và có trong chú giải.

## 4. Luật chung
- **Mẫu nhỏ:** dưới 30 đơn vị hoặc dưới 3 ngày thì "44 of 44", không phần trăm, không thanh. Dưới 100 đơn vị, hoặc ngày dưới 8 ảnh: thanh nhạt kèm cỡ mẫu.
- **Không có dữ liệu:** khung viền đứt và chữ, không bao giờ là 0, không bao giờ xanh. Trang không dùng xanh lá.
- **Màu:** cam là chỗ máy sai; sót là viền rỗng, gọi nhầm là đặc; đúng là xám sáng, trên ảnh là chấm trắng.
- **Từ:** units, photo, right, missed, called something else, 0 units, check, live version, version before. Không dùng recall, precision, drift, accuracy.
- Nhãn của agent thì nói là của agent, và nói chưa ai soát lại.

## 5. Dữ liệu
### 5.1 `GET /model/page?camera_id=`
Một route cho cả trang, thay năm lượt gọi. Trả: `now`, `last_reading`, `live_since`, `score` (đúng, sót, nhầm, quá khuất, khoảng, ngày, số ảnh, ai gán, trạng thái), `groups[]`, `days[]` (theo ngày và bản), `products[]`, `trust`,
`version_before`, `candidate`, `questions[]`, `signs`. Tính trong `backend/model_page.py`, chấm bằng `audit_scoring.py` sẵn có; lọc theo camera.
### 5.2 `GET /model/photos`
Dấu và link ảnh của khung đã chấm. Khung chỉ mở khi: là `AUD-` và đã xong; mọi khung cùng ngày của camera đó đã xong, tính cả `TRN-`; không phải đáp án mẫu, trừ khi người hỏi là `team_admin`; không thuộc một lượt chạy song song chưa xong;
không nằm trong mẫu để dành cho người soát lại nhãn. Khung bị giữ lại thì cửa sổ nói số: "Photos for 38 of these 50."
### 5.3 Mép khay
Mỗi góc đặt camera có hai đường vẽ tay (mép khay, vạch hàng sau) và ngày bắt đầu, lưu trong bảng shelf.
### 5.4 Khoá ba nút
Nay khi máy đếm tắt, `ops/runner.py` đổi `live.json` trước rồi mới khởi động lại máy đếm. Lệnh khởi động hỏng, lượt sau `ops/decide.py` không xét hạn nữa vì con trỏ đã đổi: yêu cầu treo, và máy đếm bật lại sẽ chạy bản cũ, trong khi trang
nói "nothing is changed". `model_versions.can()` từ chối khi ảnh cuối quá 24 giờ, và website tắt nút. Không khoá sớm hơn: bản mới làm sập máy đếm thì Roll back là lối thoát.

## 6. Năm cảnh phải đúng
Camera đã tắt; camera chạy bình thường; có chuyện (09/12 lúc 12:00, trang phải báo ngay đầu); bản mới chưa có ảnh nào được chấm; có bản ứng viên. Mỗi cảnh ở máy tính và 390 px, nền tối và sáng. Ở cửa sổ 1536 x 816 thẻ đầu nằm trọn khi không có dải câu hỏi.

## 7. Bỏ gì, dời gì
- Bỏ khỏi màn hình: "Right name", "Right count, within 2", "Seen when it is there" với mục tiêu của khách; bảng 12 KPI; Median confidence, Flagged readings, Count jumps, Time per image, Captures per hour; ô chọn "Frames from".
- Dời sang Label, chỉ quản trị thấy: Labeller agreement và danh sách answer keys. Relabel dời theo, chỉ hiện khi còn khung chấm theo luật cũ.
- Các route `/model/summary` và `/model/health` giữ tới khi tệp tải về và các trang khác thôi dùng.

## 8. Thứ tự làm
1. Backend: 5.1 đến 5.4, lên trước. 2. Website. 3. Khi camera về: ba dấu hiệu chưa lưu (một đơn vị hai tên trong 30 giây, hộp trên bàn trống ban đêm, kệ có giống mọi khi), một dòng lưu mỗi ngày vì số theo giờ chỉ giữ 90 ngày, vẽ lại mép khay,
tính lại ngưỡng sau ba ngày.

## 9. Kiểm
- Backend: ra lại đúng các số của mục 3 trên bản chép ngày 23/12; năm luật giữ ảnh, mỗi luật một test; ba luật câu hỏi trên chuỗi thật của 09/12, 12/12, 18/12; `can()` khi ảnh cũ.
- Website: bốn trạng thái của điểm, mẫu nhỏ, năm cảnh trên sân khấu dữ liệu, bộ kiểm trình duyệt viết lại phần trang Model, rồi chạy với API thật, chỉ đọc.
- Phát lại 18 lần hỏng: ghi số ca thấy ngay, phải bấm, không thấy. Một người mới nhìn mười giây rồi kể lại.

## 10. Chưa chắc
- 111 trên 119 ảnh do agent gán, chưa ai soát: con số 80 có thể còn cao hơn thật.
- Khoảng 76–84 rút lại theo ngày nên xê dịch chừng nửa điểm tuỳ lượt rút. Các số khác của cảnh hôm nay được tính bằng hai bộ mã riêng từ dữ liệu gốc và khớp.
- Các ngưỡng (30 ảnh, 3 và 7 ngày, 85%, 24 lần kiểm, một nửa, 15%) đặt sau khi đã nhìn dữ liệu của một kệ, một góc camera.
- Hai bản model được chấm trên những ngày khác nhau, không phải cùng ảnh.
- Mục 5.4 đọc từ code, chưa thử trên máy thật.
