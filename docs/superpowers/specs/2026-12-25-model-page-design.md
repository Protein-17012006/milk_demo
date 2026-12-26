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

Trái: hai ảnh, trước lúc tụt và mới nhất, khung trắng mảnh quanh cái máy đếm, không ghi tên; số dưới ảnh là số khung vẽ trên đúng ảnh đó. Món biến mất thì ảnh trước là ảnh hôm qua gần giờ này nhất mà máy còn đếm được món đó. Phải: câu chữ và đường số đơn vị của hôm qua và hôm nay, có tên đại lượng, giờ ở hai đầu
và số ở đầu, ở cuối. Đường vẽ từ từng lần đọc chứ không từ trung bình giờ, để số trên đường khớp số trong câu.
"Units per photo fell from 13 to 2 at 06:55 and have stayed there. The shelf is still in the photo." · "Slide Original 145g was there in 125 of 151 checks yesterday, and in 4 of 52 today." · "Sold out, or not seen? Only the photos can tell."

### 3.3 Thẻ 100 đơn vị
- Ba số cộng đủ 100, tính trên đơn vị mà người đọc được vị. Bấm "missed" hay "called something else" thì mở cửa sổ ảnh.
- **Khoảng "Likely between"** tính theo ngày, vì ảnh cùng một ngày giống nhau. Kèm câu "The labels can be wrong too; this range does not include that."
- Ảnh nào người gán không đánh dấu cái sót thì không vào phép đếm sót, và dưới ảnh đó ghi "Missed units were not marked in this photo." Luật tự nhận ra: trong ảnh của một người gán, một ngày, không
  ảnh có hàng nào có dấu sót, và có từ 3 ảnh như vậy hoặc ngày đó người gán khác có đánh dấu. Bản đang chạy có hai ảnh như vậy (06:40 và 07:05 ngày 18/12). Mọi số trong tài liệu này đã bỏ hai ảnh đó.
- **Đợt gán.** Điểm của một bản chỉ tính trên đợt gán gần nhất: đoạn dài nhất các ngày có nhãn gần đây, tối đa 14 ngày, mà một người gán từ 85% số ảnh.
  Hai người đánh dấu cái sót khác nhau thì ra hai điểm khác nhau. Đợt phải đủ làm điểm (30 ảnh, 3 ngày): ngày mới mà chưa đủ
  (hai người chia nhau gán, hay một người gán mới bắt đầu) thì đứng chờ, điểm cũ ở lại. Các ngày chờ tự đủ 30 ảnh và 3 ngày mà vẫn không ai gán phần lớn thì lấy 14 ngày mới nhất, ghi rõ mấy người.
  `newest_labelled_photo` mới hơn `to` là còn nhãn mới chưa vào điểm: trang nên nói ra.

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
  "Stopped automatically at 22:40, 8 Dec: on some photos of the empty table it drew more boxes than the live version. Over all photos without the shelf it drew fewer, 82 against 257."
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
Một route cho cả trang, thay năm lượt gọi. `backend/model_page.py` ráp trang từ `model_score.py` (ảnh đã gán), `model_days.py` (từng ngày, ba luật) và `model_photos.py` (khung nào được mở); `api/api_model_page.py` chỉ đọc bảng. Điều chưa biết là null, không bao giờ là 0.
Món gọi bằng nhãn model, `sku_names` đổi ra tên. Backend trả số và mã ngắn; câu chữ là việc của website.
```
now, camera_id, store_id, cameras[], display (như `displays` của GET /products), live_version, live_since
score          {right, missed, wrong_name, of, per_100, of_100 (ba số nguyên cộng đủ 100), likely_by_day, too_hidden_to_name, photos_with_goods, photos, days, from, to,
                labelled_by {agent, person}, people, state none|early|full|old, newest_labelled_photo}
groups[]       {key back|lower|front|something_else|all_day:<món>, sku, lost, per_100, of, places, photos, by_day {ngày: [mất, có]}, too_hidden_here, zero_days, by_time,
                picture {photo, taken_at, url, x, y, lost_in, there_in}}            null khi có ngày chưa vẽ mép khay
days[]         {day, today, version, state scored|not_marked|no_goods|not_labelled, các số của score, by_product, photos, photos_not_marked, units_by_hour, units_middle_hour,
                readings, shelf_in_view, last_units, last_units_at, stood_out[] new_version|product_gone|fell|product_pulls}
products[]     {sku, on_the_shelf_plan, of, right, missed, called, days, by_day}
trust          {named_right, weakest, boxes_not_judged, counts_of_one_product_in_one_photo, said_0_but_it_was_there}
version_before {version, live_from, comparable, các khoá của score}
candidate      {version, now_status waiting|running|stopped, running_since, stopped_reason, decided_at, shelf_in_view, empty_table, unclear, labelled_photos, units, live_right, candidate_right, verdict, criteria}
questions[]    {rule fell_by_half|nothing_on_the_shelf|product_gone, ..., before, now {taken_at, url, units, boxes}}, kèm readings {hôm qua, hôm nay}
signs          {day, today, until, shelf_in_view {value, usual}, units_per_photo {value, usual}, usual_from, usual_to}
versions       {state, items[], actions {put_live, discard, rollback: null khi được bấm, câu lí do khi không}}
```
Nhóm `all_day` gom mọi cái sót của món đó trong đợt; số của riêng ngày bằng 0 lấy ở `by_day` của `zero_days`. Trang đọc cả đời của bản đang chạy và 30 ngày trước đó, tối đa 180 ngày: nhãn cũ thì điểm hoá xám chứ không mất dần. Ngày đã qua
chỉ lấy từ thứ giữ lâu (nhãn, `model-health`, `hour#`, `day#`), không lấy lần kiểm 5 phút (giữ 15 ngày). Bảng shelf cộng cả tiệm, nên số theo giờ và theo ngày chỉ đúng khi mỗi tiệm một camera; camera thứ hai
trong một tiệm cần thiết kế riêng ([bản 23/12](2026-12-23-website-tidy-design.md), mục 13).

Trong ngày đổi bản, hàng của bản đang chạy đứng đầu và mang số hiện tại ngay từ phút đầu, cả khi nó chưa có giờ trọn nào.
### 5.2 `GET /model/photos?version=&from=&to=`
Dấu và link ảnh của khung đã chấm; để trống thì là các ngày của điểm. Mỗi dấu có `group` (đúng khoá nhóm của trang) và `place` (một đơn vị đứng yên một nơi trong một ngày). Khung chỉ mở khi:
1. là `AUD-` và đã xong;
2. ngày đó đã qua và không còn khung nào chờ gán, tính cả `TRN-`, `CMP-`, `REV-`: ảnh cùng ngày cho thấy cùng những món ở cùng chỗ;
3. ngày đó không có đáp án mẫu, trừ khi người hỏi là `team_admin`;
4. không thuộc một lượt chạy song song chưa xong;
5. không thuộc một phần sáu khung agent gán để dành cho người soát lại (tính từ mã khung, nên không đổi; người gán lại thì khung tự mở). Bản đang chạy: 20 trên 121 khung.

Khung bị giữ lại thì chỉ nói số (`held_back`), không nói vì sao: "Photos for 38 of these 50."
### 5.3 Mép khay
Mỗi góc đặt camera có hai đường vẽ tay (mép khay, vạch hàng sau), ngày bắt đầu và ngày cuối, ở mục `tray#<camera>` của bảng shelf. Người viết bằng `scripts/model_page_facts.py`, cùng chỗ với câu "khác gì" và giờ lên live của mỗi bản.
### 5.4 Khoá ba nút
Nay khi máy đếm tắt, `ops/runner.py` đổi `live.json` trước rồi mới khởi động lại máy đếm. Lệnh khởi động hỏng, lượt sau `ops/decide.py` không xét hạn nữa vì con trỏ đã đổi: yêu cầu treo, và máy đếm bật lại sẽ chạy bản cũ, trong khi trang
nói "nothing is changed". `model_versions.can()` từ chối khi ảnh cuối quá 24 giờ, và website tắt nút. Không khoá sớm hơn: bản mới làm sập máy đếm thì Roll back là lối thoát.
Ảnh mang giờ đi trước đồng hồ được tính là chụp lúc nhận: để nguyên giờ đó thì khoá không bật, và ngày đọc của trang vượt quá hôm nay. Số tồn kho cũng vậy: giờ đó giữ món đã bán hết ở "còn hàng" tới khi đồng hồ đuổi kịp.

Roll back đổi chỗ bản đang chạy và bản trước, nên lùi lần hai từ một trang cũ đưa bản vừa bỏ lên lại. Vì vậy yêu cầu Roll back kèm `version_id`, bản sẽ quay về; tới lúc nhận mà đó không còn là bản trước thì máy chủ trả 409 `LIVE_CHANGED` và không ghi gì. Website cũ không gửi thì được nhận như trước.

## 6. Năm cảnh phải đúng
Camera đã tắt; camera chạy bình thường; có chuyện (09/12 lúc 12:00, trang phải báo ngay đầu); bản mới chưa có ảnh nào được chấm; có bản ứng viên. Mỗi cảnh ở máy tính và 390 px, nền tối và sáng. Ở cửa sổ 1536 x 816 thẻ đầu nằm trọn khi không có dải câu hỏi.

## 7. Bỏ gì, dời gì
- Bỏ khỏi màn hình: "Right name", "Right count, within 2", "Seen when it is there" với mục tiêu của khách; bảng 12 KPI; Median confidence, Flagged readings, Count jumps, Time per image, Captures per hour; ô chọn "Frames from".
- Dời sang Label, chỉ quản trị thấy: Labeller agreement và danh sách answer keys. Relabel dời theo, chỉ hiện khi còn khung chấm theo luật cũ.
- Các route `/model/summary` và `/model/health` giữ tới khi tệp tải về và các trang khác thôi dùng.

## 8. Thứ tự làm
1. Backend: 5.1 đến 5.4, lên trước (dựng 25/12/2026, live từ 26/12/2026). 2. Website (dựng và phát hành 26/12/2026). 3. Khi camera về: ba dấu hiệu chưa lưu (một đơn vị hai tên trong 30 giây, hộp trên bàn trống ban đêm, kệ có giống mọi khi), một dòng lưu mỗi ngày vì số theo giờ chỉ giữ 90 ngày, vẽ lại mép khay,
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

## 11. Đã dựng đợt 1 (25/12/2026): khác bản bấm được ở đâu
Chạy đúng Lambda trên bản chép 23/12, năm cảnh: mọi số tính từ nhãn khớp bản bấm được đã sửa (điểm, khoảng, năm nhóm, số chỗ, món, từng ngày, ba câu tin được gì, câu hỏi). Phát lại hai ca hỏng thật: 09/12 12:02 và 18/12 09:02 đều hỏi đúng.
Trang giữ nguyên tới 20/02/2027 khi camera tắt. Khác ở những chỗ bảng thật không giữ đủ:
- **Số theo giờ:** bảng giờ chỉ có số giữa của mọi ảnh. Giờ mà dưới ba phần tư số lần đọc thấy kệ thì lấy trung bình mỗi lần kiểm. Chừng 27 trên 400 giờ khác, một giờ khác quá 2 đơn vị (06:00 ngày 03/12: 11 so với 16).
- **"What stood out" của ngày cũ tính theo giờ,** nên ghi "from 11 to 2 at 07:00" cho 09/12 thay vì "from 13 to 2 at 06:55". 12/12 và 27/11 không còn câu nào: theo giờ thì 12/12 xuống từ 15 còn 8, chưa tới nửa; 27/11 chỉ tụt một giờ.
- **Món làm lệch ngày** chỉ nêu khi nó kéo ngày xuống: TH 18/12, Hot & Spicy 02/12 và 07/12.
- **Bảng hai chiều của bản ứng viên** chỉ có từ bản phát hành này trở đi: lượt 08/12 không có số.
- **Bản cũ hơn** có tên thật của nó, mỗi bản một hàng, thay cho "older".

Còn để cho máy GPU, một lần cài riêng: `next_steps` tự trả `live.json` về (5.4); ghi giờ lên live khi Put live và khi Roll back; ghi giờ dừng của bản ứng viên (câu mẫu "Stopped automatically at 22:40" cần nó).

## 12. Đã dựng đợt 2 (26/12/2026): khác bản thiết kế ở đâu
Website dựng và phát hành 26/12/2026. Đã xem trên sân khấu dữ liệu ở năm cảnh, và với API thật (chỉ đọc). Chỗ khác mục 3 đến 7 và bản bấm được:
- **Ảnh cắt** lấy vùng quanh các dấu của dữ liệu, không theo toạ độ viết sẵn của một camera; không có dấu thì hiện nguyên khung.
- **Câu chữ** chỉ sinh từ dữ liệu: bỏ các câu tả vùng viết tay ("Usually only the lid shows"), chú thích giữ tối đa hai dòng. Tên ngắn của món do website suy ra.
- **Câu thêm:** "No score yet" khi đủ 30 ảnh mà chưa đủ 3 ngày; "Newer labelled photos, up to <ngày>, are not in this score yet."; câu "fell" kèm giờ về lại và số của nhãn; chữ cho các chỗ chưa biết.
- **Dòng đầu trang** xét "Counting" theo cùng luật với Home (`lib/reading-line.ts`): lần thấy kệ cuối đã quá 30 phút giờ mở cửa thì là "Not counting".
- **Dải câu hỏi** là một khối; hai ảnh chỉ của câu đầu; đường đơn vị vẽ từng lần đọc.
- **Nút số trên thẻ** ghi số trên 100, tiêu đề cửa sổ ảnh ghi số đơn vị (như bản bấm được). Khi có ảnh bị giữ lại, tiêu đề của một loại lỗi bỏ số chỗ. Ảnh không có chỗ nào thành một dòng cuối danh sách. Cửa sổ dùng `Dialog` chung.
- **Khối bản model:** không có vế "never got right (0 of 27)"; API chỉ gửi hai dấu hiệu không cần nhãn; chỉ tự đọc lại khi có yêu cầu đang chờ. Lí do dừng của một bản là câu ngắn (`reasonWords`), không có mã, số hay tên người trong ghi chú của máy; khuôn lạ thì chỉ "Stopped." (hoang, 26/12/2026).
- **By product:** nhóm cả ngày ghi từng ngày; "never said 0" hoặc "not known" thay cho ô trống.
- **Tệp tải về** không gọi `/model/health`; 12 chỉ số tính cho bản đang chạy trên mọi ảnh đã gán.
- **Trên Label**, quản trị mở trang là đọc `/model/summary?days=0` (lượt đọc nặng) và `/model/labellers`.
- **Phần gập** là các dòng kẻ, không phải thẻ.

Sửa sau lượt soát trước khi phát hành (26/12/2026), khác bản thiết kế ở các chỗ sau:
- **Ảnh của một nhóm:** khi món chỉ mất ở một phần số ảnh, chú thích ghi "Missed here in X of the Y photos with it."; dòng trong danh sách ảnh cũng ghi "Missed here". Dòng danh sách ghi thêm số ảnh bị che không đọc được ("too hidden to name in N"), và câu thiếu ảnh ghi cả số chỗ.
- **Bảng bản mới:** ba nhóm ảnh. "Shelf in the photo"; "No shelf in the photo (right is about 0)", cả ban ngày khi kệ nằm ngoài khung, nên không gọi là "Empty table at night" (gần 0 chứ không phải 0: ảnh kệ bị che một lúc cũng vào đây, 2 trên 120 ảnh ngày 08/12); và, khi có, "Not clear if the shelf is in the photo": vùng kệ chấm yếu mà bản đang chạy không thấy hộp chắc nào. Gộp nhóm sau vào bàn trống thì bản đang chạy càng sót, bản mới càng bị đọc là vẽ hộp lên chỗ trống (08/12 tính tới 21:59: 81 trên 159 ảnh; gộp thì 118 so với 258 hộp, tách ra thì phần không có kệ là 44 so với 34).
- **Chỉ nói khi biết:** câu "The shelf is still in the photo." chỉ hiện khi camera đang đếm và thấy kệ; "Everything below is about ..." chỉ hiện khi không có ngày nào mới hơn điểm số; đọc trang hỏng thì không ghi "Counting" hay "Not counting"; giờ không có lần đọc là "no reading"; người gán không được gửi là "not known"; bản không ghi nhãn là "Labels not recorded.".
- **Câu về 85%** ở "How this is measured" chỉ nói khi số ảnh theo người gán cho thấy đúng vậy.
- **Chưa có điểm** thì ghi số ảnh được tính, không ghi "labelled": "7 of 30 photos count so far, the newest labelled one from 4 Dec." Ảnh chưa đánh dấu cái sót cũng đã có nhãn mà không được tính; "How this is measured" nói có bao nhiêu ảnh như vậy.
- **Bước xác nhận** đặt con trỏ bàn phím ở Cancel, không ở Confirm, để hai lần Enter không gửi yêu cầu. Gửi xong, trang chờ tới khi thấy đúng yêu cầu đó. Máy chủ từ chối thì trích lời máy chủ ("Discard was refused: ..."), nói cả trong lúc yêu cầu kia còn chạy; yêu cầu kia xong thì thôi, trang cho thấy hiện trạng. Câu hỏi và yêu cầu chốt từ lúc bấm nút: trang đọc lại trong lúc câu hỏi còn mở thì Confirm vẫn là việc đã hỏi. Từ chối vì bản đang chạy đã đổi (5.4) thì để câu đó lại tới khi bấm nút khác, vì trang đọc lại là hiện bản khác. Câu hỏi của Roll back nói sẽ về bản nào khi biết giờ đổi ("the version that was live until 11:02, 26 Dec"), và nói bản đang chạy đã đổi từ lần hỏi trước, nếu có. Không có trả lời thì ghi là yêu cầu có thể đã tới.
- **Cửa sổ ảnh đang mở mà số của trang đổi:** ảnh, số và tên bản cũ đứng nguyên với nhau tới khi có câu trả lời mới, hỏi lại mỗi khi một số do các ảnh đó tạo ra đổi (cả khi chỉ sửa một nhãn); hỏi lại không được thì có "The newest photos could not be loaded." và "Try again".
