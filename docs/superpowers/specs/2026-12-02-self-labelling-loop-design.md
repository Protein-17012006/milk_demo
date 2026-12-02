# Vòng chậm tự chấm: bỏ người và agent khỏi việc hằng ngày — thiết kế

- Ngày 02/12/2026. Người yêu cầu: hoang. Trạng thái: chờ hoang duyệt, sau một lượt đọc độc lập của người sẽ xây (02/12).
- Nhánh `feat/self-labelling`, tách từ `feat/slide-barbecue` d19e65c. Worktree `C:\Users\huyho\milk_wt\self-label`.
- Liên quan:
  - spec phần 4: `2026-11-29-operations-loop-part4-slow-loop-design.md` (gọi tắt "spec P4");
  - spec auto-label: `2026-11-25-auto-label-design.md`;
  - spec Barbecue: `2026-11-30-slide-barbecue-fifth-flavour-design.md`.

## 1. Vì sao làm

hoang, 02/12:
> "pipeline có cơ chế tự chấm và label chứ không dùng agent vì tốn kém, phải làm sao để pipeline tự chấm và vận hành hiệu quả."

Sau khi xem hai hướng, hoang chọn: *"ok hướng A"*.

**Hiện trạng, kiểm ngày 02/12:**
- Không người nào gán nhãn từ 29/11 11:25. Sáng 02/12 một agent chấm hết hàng chờ: 129 khung AUD, TRN, CMP và 20 khung REV. Việc đó cùng các việc khác đã dùng hết hạn mức 5 giờ của phiên.
- Mỗi giờ tiệm mở cửa, backend sinh một khung chấm điểm (AUD) và một khung dạy (TRN): khoảng 32 khung một ngày, khoảng 450 khung một chu kỳ 14 ngày. Khung chờ không bao giờ hết hạn.
- Vòng chậm (spec P4) cần người ở ba chỗ:
  1. tối đa 20 khung review (REV) mỗi lượt, để người quyết các lon máy không chắc và đánh dấu lon sót;
  2. khung AUD và TRN của ngày giữ riêng, làm đề kiểm tra cho cổng (S2 cần ít nhất 100 lon biết vị);
  3. khi một bản mới chạy song song: 30 khung chấm điểm đã chấm trong ít nhất 3 ngày, trước khi có kết luận để Put live.

**Số đo sáng 02/12** (1.193 lon Slide có câu trả lời mù, 22/11–02/12; sổ của kế hoạch Barbecue, mục "Self-labelling"):

| Câu hỏi | Kết quả |
|---|---|
| Lon vòng tự chấp nhận trên 20 khung REV có đúng không | agent đồng ý 140/140 |
| Bộ nhận vị của model và kho ảnh màu cùng gọi một vị | đúng 99,0%, trên 75% số lon |
| Kho ảnh màu một mình, độ chắc từ 0,8 | đúng 98,1%, trên 84% số lon; không đọc được Hot (0/7) |
| Kho ảnh màu trên các lon vòng để lại cho người | chỉ đúng 21/26 |
| 120 lon sót agent tìm ra nằm ở đâu trong sổ của vòng | 93 trên lon vòng đang để chờ (vốn đã che xám khi train); 19 trên lon vòng loại vì "ghost" (đang dạy thành nền); 5 không có trong sổ; 1 trên lon đã chấp nhận |

Đọc số: nhãn vòng tự nhận là đúng. Chỗ vòng không chắc thì nó đã che xám, nên không dạy sai. Bước người duyệt chỉ vá được một chỗ hở thật: lon bị loại kiểu "ghost".

## 2. Mục tiêu, không làm, thất bại dù chạy

**Mục tiêu**
1. Một chu kỳ train chạy từ đầu tới cổng mà không cần người hay agent, trừ một lần chấm ngày giữ riêng.
2. Agent chỉ còn hai dịp: ngày giữ riêng mỗi chu kỳ (khoảng 3 lượt agent), và các khung của một bản đang chạy song song khi có bản qua cổng (khoảng 4 lượt). Hiện nay là khoảng 38 lượt một chu kỳ.
3. Lon thật không còn bị dạy thành nền vì bị loại kiểu "ghost".
4. Chu kỳ tự dừng, với lý do bằng số trên trang Model, khi nhãn máy tự gán lệch với đề kiểm tra, hoặc khi không có đề kiểm tra.
5. Hàng chờ gán nhãn không phình mãi.

**Không làm**
- Không bỏ việc gán nhãn trên website. Người gán thì nhãn vẫn được dùng đúng như hiện nay (dạy vị, vào kho ảnh màu, đếm cho điều kiện 300 nhãn).
- Không cho nhãn máy tự nhận vào kho ảnh màu. Kho ảnh vẫn chỉ nhận nhãn của người và của agent trên khung phía train.
- Pipeline không tự gọi agent: không API key, không lịch tự động. Hai dịp chấm ở trên do một phiên Claude làm khi hoang yêu cầu.
- Không deploy backend hay website.
- Không đổi cổng 1 và cổng C.
- TH giữ như cũ.

**Thất bại dù chạy**
- Một model mới qua cổng mà không có đề kiểm tra độc lập nào.
- Cơ chế đóng khung quá hạn chạm vào khung của ngày giữ riêng hay của một bản đang chạy song song.
- Một khung người đang chấm dở bị đóng.
- Che xám nhiều tới mức model không còn học nền, và box thừa tăng.
- Agent bị gọi hằng ngày trở lại qua một đường khác.

## 3. Ràng buộc (đọc từ code, nhánh d19e65c)

- **Khung theo giờ:** `sample_frames` trong `backend/ingest/handler.py`, chạy theo lịch `HourlyOfficialRule` (mỗi giờ). Không có công tắc nào để giảm hay tắt; muốn đổi phải deploy backend.
- **Điều kiện bật một lượt** (`ops/decide.py`): đủ 14 ngày, hoặc đủ 300 nhãn vị sạch mới. Nhãn sạch chỉ đếm trên khung TRN, REV, CMP đã xong và không thuộc ngày giữ riêng.
- **Chặng 2 chờ gì** (`_launch_wait`): khung REV của lượt xong hoặc tới giờ chốt; ngày giữ riêng đã qua và khung AUD của nó đã xong, hoặc quá 48 giờ kể từ cuối ngày đó. Khung AUD bị `skipped` vẫn tính là chưa xong.
- **Ngày giữ riêng thường đã cũ khi lượt kế chạy.** Ngày được rút lúc chặng 2 của lượt trước bắt đầu và rơi vào 1–3 ngày sau đó. Lượt kế bắt đầu 14 ngày sau lượt trước. Vậy khi lượt kế tới chặng 2, ngày giữ riêng đã qua khoảng 11–13 ngày, và luật chờ 48 giờ không còn giữ gì.
- **`s2-check` cộng dồn mọi ngày giữ riêng đã rút.** Khi ngày 03/12 đã được chấm đủ 100 lon, bước này qua ở mọi chu kỳ sau, kể cả khi ngày giữ riêng mới chưa ai chấm.
- **`review_cap` bằng 0 chạy được:** `queue` và `push` cho ra danh sách rỗng, chặng 2 không chờ khung REV. Không cần sửa code.
- **Khung REV** được đẩy lên với chữ "Right" máy điền sẵn cho lon máy đã chấp nhận, và mang giờ chụp của frame trong đoạn, thường đã cũ vài ngày. Câu trả lời trên khung REV chỉ được dùng lại khi khung đã xong.
- **Cài đặt và danh sách bước được đọc lại mỗi khi một chặng khởi động.** Một lượt tạo trước khi cài code mới vẫn nhận thay đổi ở các chặng nó chưa chạy.
- **Khung chụp lúc có bản chạy song song:** box mà hai bản đọc khác nhau không có `sku_id`; nó mang `live_sku` và `cand_sku` riêng.
- **Quyết định của máy** (`auto_label.decide`) và việc viết nhãn (`auto_label_labels.frame_labels`):
  - `accept`: có box;
  - `review`, `masked`: che xám;
  - `drop` (`ghost`, `gallery_none`, `human_not_product`): không viết gì, nên điểm ảnh đó dạy "nền".
  - "ghost" là lon mà cả hai nguồn (model Slide và YOLOE) thấy ở dưới 30% số frame của đoạn.
- **Cổng 1** đo trên đáp án vẽ tay của hai cửa sổ cố định (23/11, 25/11). Nó không dùng `review_cap`.
- **S2 của cổng C** lấy khung AUD và TRN đã xong của các ngày giữ riêng; `s2-check` đòi ít nhất 100 lon biết vị.
- **Kết luận của một bản chạy song song** (`backend/compare.py`): cần đủ số ngày và số khung chấm điểm (AUD) đã chấm ghi trong tiêu chí của bản đó (mặc định 3 ngày, 30 khung). Khung so sánh (CMP) không tính vào số khung; nó chỉ góp phần thắng thua trên từng box.
- **Trang Model** chỉ tính số từ khung AUD đã xong. **Dashboard** hiện "N frames to label" = mọi khung đang chờ, không giới hạn ngày.
- **Công cụ agent** (`training/store_view/agent_answers.py`): `complete --day` (chỉ nhận khung AUD và TRN), `fill` (nhận cả khung CMP), `review`. Mọi lệnh ghi đều có điều kiện và có chạy thử. Các script cắt ảnh, ghép câu trả lời của lượt 02/12 nằm ngoài repo, ở `ops_loop_tools_20261127\queue_20261202\`.
- Profile `milk` trên HUYHOANG ghi được bảng audits.

## 4. Các cách đã cân nhắc

| Cách | Được | Mất |
|---|---|---|
| **A. Vòng tự gán nhãn; agent chỉ chấm một mẫu nhỏ mỗi chu kỳ** (hoang chọn 02/12) | Còn một thước đo nằm ngoài pipeline. Agent giảm từ khoảng 38 lượt xuống khoảng 3 lượt một chu kỳ | Vẫn còn agent; số trên trang Model chỉ có ở ngày giữ riêng |
| B. Không agent: kho ảnh màu chấm luôn ngày giữ riêng | Không tốn lượt agent nào | Kho ảnh không đọc được Hot (0/7) và yếu ở lon khó (21/26). Model được chấm bằng chính một phần của pipeline, nên lỗi chung không ai thấy |
| C. Agent vẫn chấm hằng ngày, bằng model rẻ hơn | Số trên trang Model đủ mọi ngày | Vẫn tốn hằng ngày, trái yêu cầu của hoang |

## 5. Thiết kế

### 5.1 Toàn cảnh

```
giữa hai lượt (khoảng 11 ngày)
  ngày giữ riêng của chu kỳ qua  →  một phiên Claude chấm ngày đó khi hoang yêu cầu (5.4)

chặng 1 (đêm đầu của lượt)
  gom frame → chia đoạn → kho ảnh màu → tự gán nhãn → cổng 1
  → KHÔNG đẩy khung review (5.2)
        │ ngày giữ riêng chưa chấm: chờ thêm tối đa 48 giờ
        ▼
chặng 2 (đêm kế)
  xuất nhãn → KIỂM NHÃN TỰ GÁN trên ngày giữ riêng (5.5)
        │        ├─ ngày đó chưa ai chấm → dừng, "thiếu đề kiểm tra"
        │        └─ nhãn tự gán lệch     → dừng, ghi số
        ▼
  viết nhãn (lon "ghost" che xám, 5.3) → tập train → train → cổng C
        │
        ├─ qua cổng: bản mới chạy song song ≥ 3 ngày → một phiên Claude chấm các khung của nó (5.4)
        │            → trang Model có kết luận → team_admin bấm Put live
        └─ trượt: dòng "Stopped" có số

mỗi ngày: milk-ops đóng khung chờ quá 3 ngày (5.6)
```

### 5.2 Không đẩy khung review

- `review_cap` trong cấu hình camera đổi từ 20 thành 0. Chỉ đổi cấu hình.
- Lon máy không chắc tiếp tục bị che xám, như hiện nay khi khung review hết giờ.
- Các câu trả lời đã có trên khung REV cũ (20 khung tới 02/12) vẫn được dùng lại như hiện nay.
- Cái mất: lon khó không còn ai quyết, nên chúng không bao giờ thành nhãn. Số đo ở mục 1 cho thấy không có nguồn tự động nào quyết được chúng đủ tin (kho ảnh màu chỉ đúng 21/26).

### 5.3 Lon "ghost" được che xám

- Khi viết nhãn, một lon bị `drop` vì lý do `ghost` được che xám: ở box của nó trên frame nào máy thấy nó, còn không thì ở box trung vị của nó. Đây là cách một lon `accept` không thấy trên frame đang được xử lý.
- Hai kiểu `drop` còn lại giữ nguyên là nền:
  - `gallery_none`: YOLOE thấy vật, kho ảnh bảo không phải vị nào;
  - `human_not_product`: người bảo không phải sản phẩm.
- Quyết định, hàng chờ và các số của cổng 1 không đổi. Chỉ file nhãn đổi.
- **Đo trước khi bật**, trên đề xuất đã lưu của các ngày 22/11–01/12:
  - số lon ghost mỗi đoạn;
  - phần vùng Slide bị che xám mỗi frame, trước và sau thay đổi.
  - Nếu sau thay đổi, frame trung vị bị che quá một phần ba vùng Slide thì dừng và báo hoang, vì model sẽ thiếu nền để học.
- Thước đo sau khi bật: box thừa trên S1 của cổng C (ngưỡng 0,3 mỗi frame đã có).
- Chỗ hở còn lại: lon mà vòng không có trong sổ (5 trong 120). Chúng vẫn là nền.

### 5.4 Đề kiểm tra: agent chấm hai dịp

**Dịp 1, mỗi chu kỳ: ngày giữ riêng.**
- Chấm mọi khung AUD và TRN đang chờ của ngày giữ riêng mới nhất, khoảng 32 khung.
- **Chấm lúc nào:** bất cứ lúc nào từ khi ngày đó qua tới trước chặng 2 của lượt kế. Thường là một khoảng chừng 11 ngày.
- **Chặng 2 chờ thêm khi cần.** Luật chờ của chặng 2 đổi mốc: nó chờ khung AUD của ngày giữ riêng mới nhất xong, tối đa 48 giờ, tính từ mốc muộn hơn giữa cuối ngày giữ riêng và lúc chặng 1 xong. Hiện nay mốc chỉ là cuối ngày giữ riêng, nên với một ngày đã cũ thì chặng 2 không chờ gì.
- **Điều gì nhắc việc này:** dòng tóm tắt `training` mà milk-ops ghi vào `#state` nói lượt đang chờ đề kiểm tra của ngày nào và tới giờ nào. Phiên Claude nào kiểm tra vận hành cũng đọc dòng đó và đề nghị chấm khi tới hạn. Website chưa hiện dòng này.
- Cách chấm như lượt 02/12:
  - lon Slide chấm mù trên ảnh cắt, 5 vị hoặc "không chắc";
  - hộp TH chấm trên một tờ ảnh mỗi khung;
  - không chắc thì ghi Out of scope;
  - trên lon Slide, agent không bao giờ ghi "Not our SKU".
- Ghi bằng `agent_answers complete --day <ngày> --camera <camera>`: chạy thử, hoang OK, rồi `--apply`.
- Ước tính 3 lượt agent: 2 cho Slide, 1 cho TH.
- Không đánh dấu lon sót trong dịp này. Vì vậy "tìm thấy" trên S2 chỉ đo việc bản mới có làm mất lon mà bản live đang thấy hay không; hoang đã chấp nhận điều này cho ngày 03/12.

**Dịp 2, chỉ khi có bản qua cổng: bản chạy song song.**
- Sau ít nhất 3 ngày chạy song song, chấm:
  - khung chấm điểm (AUD) đang chờ của khoảng thời gian đó, trải trên ít nhất 3 ngày, đủ số khung tiêu chí của bản yêu cầu (mặc định 30). Ghi bằng `complete`;
  - khung so sánh (CMP) đang chờ của cùng khoảng thời gian. Ghi bằng `fill`, vì `complete` không nhận khung CMP.
- Cùng cách chấm như dịp 1. Ước tính 4 lượt agent.
- Việc Put live vẫn do team_admin bấm.

**Câu trả lời mới: "lon Slide của một vị chưa có trong danh mục".**
- Agent được phép trả lời như vậy khi thấy rõ một lon Slide mà không khớp vị nào trong nhóm. Đây là trường hợp Barbecue trước 30/11.
- Trên box, câu này được lưu là Out of scope, để không dạy gì. Bản ghi của agent trên khung giữ đúng chữ `other_flavour`.
- Lệnh ghi in số lon như vậy và các khung chứa chúng. Từ 5 lon trong một ngày, báo cáo của lượt chấm phải nêu việc này lên đầu.

**Công cụ vào repo.**
- Các script của lượt 02/12 (xuất hàng chờ, cắt ảnh và làm bản đồ, tờ TH, ghép câu trả lời thành file chọn, đọc lại sau khi ghi) được đưa vào repo, có test cho phần thuần.
- Lời dặn cho agent (Slide, TH) và cách chọn ảnh mẫu được lưu thành file trong repo.
- Một trang hướng dẫn ngắn nêu thứ tự các lệnh cho cả hai dịp, để phiên Claude nào cũng làm lại được trong khoảng 20 phút.

**Khi không ai chấm.** Hết thời gian chờ, chặng 2 vẫn bắt đầu, và bước kiểm nhãn tự gán (5.5) dừng lượt với dòng "Stopped" kiểu "held-out day 2026-12-17 was not judged". Không có đề kiểm tra thì không có model mới. `s2-check` không làm được việc chặn này, vì nó cộng dồn cả các ngày giữ riêng cũ đã chấm.

### 5.5 Kiểm nhãn tự gán (bước mới ở chặng 2, trước khi dựng tập train)

Mục đích: biết luật "hai nguồn cùng gọi một vị" của vòng có còn đúng trên một ngày vòng chưa từng thấy hay không, trước khi tốn 4 giờ train.

- **Ngày được kiểm:** ngày giữ riêng mới nhất, tức ngày được rút sau lượt train trước. Các ngày giữ riêng cũ hơn không tính.
- **Đầu vào:**
  - bản xuất nhãn của chặng 2;
  - kho ảnh màu của lượt (không chứa ngày giữ riêng);
  - frame của ngày đó;
  - weights Slide của bản gốc mà chặng 2 đem ra train tiếp.
- **Với mỗi box Slide trên khung AUD và TRN đã xong của ngày đó** mà câu trả lời bên ngoài là một vị sạch hoặc `other_flavour`:
  - vị của model = vị mà weights Slide của bản gốc gọi khi chạy lại trên chính frame đó, lấy ở box của nó có tâm nằm trong box đã chấm. Không dùng tên worker đã ghi trên box: ngày giữ riêng thường rơi vào lúc có bản chạy song song, khi đó box hai bản đọc khác nhau không có tên, và bản live của ngày đó có thể không còn là bản đang gán nhãn;
  - vị của kho ảnh = kết quả đọc màu trên ảnh cắt của box, chỉ tính khi độ chắc từ 0,8 và không phải "none";
  - khi hai nguồn gọi cùng một vị, đó là **nhãn tự gán** của lon ấy.
- **Số đo:**
  - số lon có nhãn tự gán;
  - số lon trong đó nhãn tự gán trùng câu trả lời bên ngoài. `other_flavour` luôn tính là lệch;
  - bảng nhầm theo vị.
- **Luật:**
  - qua khi tỉ lệ trùng từ 98% trở lên, trên ít nhất 50 lon có nhãn tự gán;
  - dưới 50 lon thì coi là không đo được, và cũng dừng. Khi lý do là ngày đó chưa có khung nào được chấm, dòng "Stopped" nói rõ như vậy (5.4).
- **Khi dừng:** lượt kết thúc trước khi train, với dòng "Stopped" kiểu "self-labels match the held-out check on 91% of 120 cans, needs 98%". Mọi số được ghi vào sổ của lượt.
- Chạy lại model trên khoảng 32 frame là việc nhỏ; bước này không được chiếm GPU của worker ngoài khung đêm.
- **Giới hạn:** đây là phép đo trên từng frame đơn. Luật thật của vòng đòi hai nguồn giữ cùng một vị trên ít nhất 80% số frame của một đoạn, tức là chặt hơn. Vì vậy phép đo này nghiêng về phía báo động sớm.
- Mã tham khảo: `queue_20261202\selflabel_spike.py` và `selflabel_more.py`. Sáng 02/12 chúng đo được 99,0% trên 75% số lon.

### 5.6 Đóng khung chờ quá hạn

- Mỗi ngày một lần, milk-ops đặt `skipped` cho khung đang chờ, theo hai luật.
- **Khung AUD và TRN**, khi đủ cả bốn điều:
  1. frame của khung được chụp hơn 3 ngày trước (ngày theo giờ Việt Nam);
  2. ngày đó không phải ngày giữ riêng;
  3. khung không thuộc khoảng thời gian của một bản đang chạy song song hay đang chờ quyết định;
  4. chưa ai đụng tới khung: câu trả lời vẫn rỗng như lúc khung sinh ra, và không có dấu nào của người hay agent.
- **Khung REV**, khi đủ cả hai điều:
  1. đã quá 3 ngày kể từ giờ chốt của lượt đã đẩy nó. Tuổi của khung REV không tính theo giờ chụp, vì frame của nó thường đã cũ từ lúc đẩy;
  2. chưa ai đụng tới khung: câu trả lời vẫn chỉ là các chữ "Right" máy điền sẵn.
- Khung CMP không bao giờ bị đóng.
- Khung bị đóng ghi thêm ai đóng (`milk-ops`), lúc nào và lý do "not judged within 3 days".
- Lệnh ghi có điều kiện: trạng thái vẫn là chờ và câu trả lời không đổi từ lúc đọc.
- Lần chạy đầu sẽ đóng số khung tồn. Trước lần đó phải có một bản chạy thử liệt kê các khung, và hoang OK.
- Tắt được bằng một dòng cấu hình.
- Kết quả: hàng chờ tối đa khoảng 3 ngày khung, khoảng 100 khung. Ai muốn gán nhãn vẫn có khung của ba ngày gần nhất.

### 5.7 Điều kiện bật một lượt

Không đổi. Khi không ai gán nhãn, lượt chỉ bật theo lịch 14 ngày. Khi có người gán đủ 300 nhãn vị sạch, lượt bật sớm như hiện nay.

### 5.8 Người xem thấy gì khác

- **Trang Model:** các số chất lượng chỉ có dữ liệu mới ở ngày giữ riêng của mỗi chu kỳ và ở những ngày có bản chạy song song. Các ngày khác trống, trừ khi có người gán nhãn.
- **Dashboard:** dòng "N frames to label" dừng ở khoảng 100 thay vì tăng mãi.
- **Dòng "Stopped" trên trang Model** có thêm hai lý do: nhãn tự gán lệch, và thiếu đề kiểm tra.

### 5.9 Cài lên HUYHOANG

- **Chỉ cài khi không có lượt nào đang dở.** Cài đặt và danh sách bước được đọc lại mỗi chặng, nên cài giữa chừng sẽ đổi cách chạy của lượt đang dở. Với lượt 5 vị của kế hoạch Barbecue, nghĩa là chờ nó kết thúc hẳn: qua cổng hoặc dừng. Lượt đó chạy trọn với `review_cap` 20 như kế hoạch của nó.
- Một bản đang chạy song song không cản việc cài: milk-ops khởi động lại mà không đụng tới worker.
- Cập nhật bản clone bằng git bundle, khởi động lại `milk-ops`.
- Thay đổi ở 5.2, 5.3, 5.4 (luật chờ), 5.5 có hiệu lực từ lượt kế tiếp. 5.6 chạy từ ngày cài.
- Lần chấm ngày 03/12 (sáng 04/12) vẫn làm bằng các script hiện có, trước khi phần này được cài.
- Mỗi bước trên live cần hoang OK.

## 6. Ai quyết gì

**hoang quyết (02/12):** hướng A; không dùng agent hằng ngày.

**Claude tự quyết** (hoang đổi được):
- Chỉ che xám kiểu loại `ghost`. `gallery_none` và `human_not_product` vẫn là nền.
- Ngưỡng dừng khi đo che xám: một phần ba vùng Slide ở frame trung vị.
- Dịp 1 chấm cả AUD lẫn TRN của ngày giữ riêng, và không đánh dấu lon sót.
- Dịp 1 do hoang yêu cầu một phiên Claude làm; chặng 2 chờ thêm tối đa 48 giờ sau chặng 1; hết giờ mà chưa chấm thì lượt dừng.
- Dịp 2 (khung của bản chạy song song) cũng do agent chấm. Nếu không thì không bản nào tới được bước Put live.
- Câu trả lời `other_flavour`, và mức 5 lon một ngày để báo.
- Kiểm nhãn tự gán:
  - đo trên frame đơn của ngày giữ riêng mới nhất;
  - vị của model lấy bằng cách chạy lại weights của bản gốc, không lấy tên worker đã ghi;
  - ngưỡng 98% (bằng ngưỡng "flavour" của cổng 1), tối thiểu 50 lon, độ chắc kho ảnh 0,8.
- Đóng khung chờ sau 3 ngày, do milk-ops làm, không sửa backend; khung REV tính tuổi từ giờ chốt của lượt; khung CMP không bị đóng.
- Kho ảnh màu không nhận nhãn máy.
- Cài sau khi lượt 5 vị kết thúc hẳn; lượt đó giữ `review_cap` 20.

## 7. Để người làm tự quyết

- Tên module và lệnh của các công cụ đưa vào repo; chỗ đặt lời dặn cho agent.
- Cách lưu `other_flavour` trong bản ghi của agent, và cách bước 5.5 đọc nó (nếu bản xuất audits chưa mang trường đó thì thêm).
- Bước 5.5 đứng ở đâu trong danh sách bước của chặng 2, chạy trong môi trường nào, bằng CPU hay GPU, và mã thoát nào cho ra dòng "Stopped".
- Tên các trường ghi khi đóng khung; milk-ops chạy việc đóng khung vào giờ nào; cách nhận ra một khung "chưa ai đụng tới" từ các trường đang có.
- Cách viết test: pytest; moto cho AWS.

## 8. Để sau

- Một tín hiệu hằng ngày không tốn agent cho trang Model: tỉ lệ model và kho ảnh màu gọi cùng một vị. Sáng 02/12 nó cho 83,9% so với 85,2% từ câu trả lời mù trên cùng các lon.
- Đánh dấu lon sót trên khung AUD của ngày giữ riêng (thêm khoảng 1 lượt agent mỗi chu kỳ), để "tìm thấy" trên S2 đo được cả lon bản live bỏ sót.
- Cho nhãn máy tự nhận vào kho ảnh màu, khi có số đo cho thấy kho ảnh cũ đi.
- Giảm số khung sinh mỗi giờ ngay ở backend.
- Tự gọi lượt chấm ngày giữ riêng theo lịch.
