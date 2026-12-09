# Độ bền khi tiệm thay đổi, phần 2: vòng nhãn — thiết kế

- Ngày 09/12/2026. Người yêu cầu: hoang (*"merge sau đó làm tiếp phần 2"*). Như phần 1, không qua vòng duyệt bản thiết kế (*"thực hiện hướng A và triển khai buil luôn"*); mọi lựa chọn ngoài hai câu đó là của người viết, liệt kê ở mục 8 để hoang sửa.
- Nhánh `feat/robustness-labels`, tách từ `main` 2a774f9 (đã có phần 1). Worktree `C:\Users\huyho\milk_wt\robust-labels`.
- Bản thiết kế chung: `2026-12-09-robustness-data-first-design.md` (mục 2 nêu phần 2 bằng một dòng). Bản này là thiết kế chi tiết của phần 2 và thay dòng đó ở những chỗ số đo bên dưới bác nó.
- Liên quan: spec tự gán nhãn `2026-12-02-self-labelling-loop-design.md` (đã nằm trên `main`, các công tắc `mask_ghosts`, `label_free`, `close_stale` đang tắt), spec vòng chậm `2026-11-29-operations-loop-part4-slow-loop-design.md`.

## 1. Vì sao làm

Phần 1 cho thấy model đang live (v3) mù tầng dưới (6/290 lon trên bộ đo) và yếu khi kệ bị che (0,61); v4real khá hơn (142/290; 0,79) nhưng chưa live. Phần 2 hỏi: vì sao những lon đó không vào được tập train, và sửa chỗ nào trong vòng nhãn thì chúng vào được.

Vòng nhãn hôm nay (đọc từ code `main`, 09/12):

- Một lon chỉ thành nhãn khi nguồn A (model Slide **đang live**, conf 0,05) và nguồn B (YOLOE) cùng thấy nó ở ít nhất 30% số khung của đoạn, và vị A gọi khớp với kho ảnh màu ở 80% số khung (`auto_label.decide`).
- Lon chỉ B thấy (A dưới 30% số khung, B từ 60% trở lên), hoặc hai nguồn lệch nhau, vào hàng chờ duyệt và bị **tô xám**; mỗi chu kỳ chỉ 5 đoạn được người duyệt.
- Lon thấy ở dưới 30% số khung là "ghost": không nhãn, không tô xám, tức **dạy thành nền** (công tắc `mask_ghosts` có sẵn, đang tắt).

Hai phép thử trên dữ liệu của lần chạy 1507 (90 đoạn, 22/11–01/12; chỉ đọc), ngày 09/12:

| Quyết định của máy | Số lon (track) | Lượt lon-khung | Có box | Vị trí |
|---|---|---|---|---|
| nhận (`accept`) | 561 | 14.222 | 14.020 (98,6%) | 547 trên 561 ở tầng trên (y < 450) |
| ghost (dạy thành nền) | 359 | 9.641 | 968 | 107 ở tầng dưới (y ≥ 550) |
| chờ duyệt, chỉ YOLOE thấy (`no_A_flavour`) | 354 | 8.985 | 8.037 | 153 ở tầng dưới |
| chờ duyệt, A thấy yếu (`weak`) | 123 | 3.004 | 1.233 | 51 ở tầng dưới |
| chờ duyệt, lý do khác | 286 | 7.158 | 6.599 | gần hết ở tầng trên |

- **Chép nhãn theo vị trí gần như không thêm gì.** Lon đã nhận có box ở 98,6% số khung của đoạn; chỉ còn 202 lượt lon-khung thiếu box (1,4%), và phần lớn chỗ đó trông khác hẳn lúc lon được thấy (độ giống ZNCC trung vị 0,15–0,27, so với 0,97 ở khung có box): bị che hoặc đã đổi. Dòng "chép nhãn theo vị trí" của bản thiết kế chung vì vậy **không được xây**.
- **Tầng dưới không có nhãn vì nguồn A không thấy nó.** Ở vùng y ≥ 550 chỉ có 10 lon được nhận, trong khi 153 lon chỉ YOLOE thấy, 107 ghost và 51 lon "yếu" nằm ở đó. Người duyệt đã trả lời 83 lon "chỉ YOLOE thấy": 41 là lon Slide có vị, 35 ngoài phạm vi, 7 không phải sản phẩm. Nhìn ảnh mẫu: ghost gồm lon Slide thật bị che một phần, hàng khác và vài box trên khung tối.
- Hệ quả: vòng nhãn dạy lại cho model đúng những gì model đang live đã thấy. Model live mù tầng dưới thì nhãn cũng mù tầng dưới.

## 2. Mục tiêu, ngoài phạm vi

**Mục tiêu.** (1) Đo được, bằng bộ đo của phần 1, số phận của từng lon thật dưới tay bộ gán nhãn: thành nhãn, bị tô xám, bị dạy thành nền, hay khung không được dùng. (2) Cho bộ gán nhãn một nguồn A nhìn được ca khó (bản phát hành tốt nhất đang có, không nhất thiết bản live) và đo mức thay đổi. (3) Bảo đảm khung của bộ đo không bao giờ vào tập train, và bảng số của bộ đo tự biết model nào đã train trên ngày nào. (4) Dựng một bộ nhãn mới ("nhãn v2") cho các ngày train, sẵn cho một đêm train đối chứng.

**Ngoài phạm vi của phần 2.**

- Chép nhãn theo vị trí (số đo ở mục 1).
- Đổi thứ tự hàng chờ duyệt: hàng chờ đã xếp theo số lon chờ; giới hạn thật là 5 đoạn mỗi chu kỳ và thời gian của người duyệt, và thay đổi này không đo được ngoại tuyến. Để lại.
- Ngày kệ dời (28/11, 08/12 bị `days.json` loại cả ngày): bộ gán nhãn và bộ dựng ảnh đều gắn với một vùng cố định; gỡ nó là việc của phần 3 (cửa sổ ngẫu nhiên trên toàn khung).
- Bật bất cứ công tắc nào trên vòng đang chạy. Phần 2 xây code sau công tắc mặc định tắt và đưa số; bật là quyết định của hoang (mục 7).
- Mọi thứ ngoài phạm vi của bản thiết kế chung (kiến trúc, 3D, camera, đưa v4real lên live).

**Điều làm hỏng việc dù code chạy đúng.** Khung của bộ đo lọt vào tập train; một bảng "nhãn tốt hơn" tính trên chính nhãn máy thay vì trên nhãn của bộ đo; một bước agent hay LLM trong vòng chạy đều; một lệnh của phần 2 ghi vào thư mục của vòng hoặc đổi hành vi mặc định của vòng.

## 3. Ràng buộc

Như bản thiết kế chung (mục 3), thêm:

- Mọi lệnh hiện có giữ nguyên hành vi khi không truyền tuỳ chọn mới; mọi khoá cấu hình mới mặc định là không có.
- Việc vận hành chạy trong `C:\Users\huyho\Datagent\_robust_bench\labels_p2\` trên HUYHOANG; thư mục của vòng (`training\`, `store_labels\`, `releases\`) chỉ đọc.
- Không sửa `slide_gate.py`, `auto_label.decide` (luật nhận nhãn đã được hoang duyệt ngày 02/12), `backend/`, `frontend/`, `server/`.

## 4. Các hướng đã cân nhắc

- **A. Cho bộ gán nhãn đôi mắt tốt hơn, và đo bằng bộ đo** (chọn). Nguồn A là một bản phát hành do cấu hình chỉ định; luật nhận nhãn giữ nguyên (YOLOE và kho ảnh màu vẫn phải đồng ý). Rẻ, đo được ngay, đúng chỗ có khối lượng (mục 1).
- **B. Nhận lon chỉ YOLOE thấy bằng vị của kho ảnh màu.** Mở được 8.037 box, nhưng trong 83 lon loại này đã được người trả lời chỉ 41 là lon Slide có vị; kho ảnh màu không đọc được Hot (1/9) và nắp hồng chung của Original và Hot; nhãn sai vị đi thẳng vào tập train. Không làm.
- **C. Chép nhãn theo vị trí** (dòng trong bản thiết kế chung). Số đo: thêm tối đa 1,4%. Không làm.
- **D. Thêm lớp "lon chưa rõ vị".** Đổi tập lớp của model và đường đếm của worker; thuộc quyết định kiến trúc. Không làm.

## 5. Thiết kế

### 5.1 Kiểm toán nhãn (`label_audit`)

Lệnh mới `python -m training.store_view.label_audit` trả lời một câu hỏi "nếu như": **nếu khung này của bộ đo là một khung train, bộ gán nhãn sẽ viết gì lên nó, và mỗi lon thật của bộ đo rơi vào đâu.** Khung đó có được phép vào tập train hay không là câu hỏi khác (mục 5.4); phần lớn khung của bộ đo nằm ở ngày không train, nên kiểm toán không lọc theo phần giữ riêng hay khung chấm điểm.

Đầu vào: đúng các tham số của lệnh `labels` (`--config`, `--group`, `--segments`, `--frames`, `--proposals`, `--truth`, `--rows`, `--missed`, `--review`, `--class-order`, `--mask-ghosts`), thêm `--bench`, `--region` (vùng mà bộ dựng ảnh giữ lại), `--name`, `--out`, `--sealed`. Nó đọc đầu vào bằng `_segment_inputs` (câu trả lời của người đã được áp lên quyết định của máy) rồi gọi thẳng `frame_labels` cho từng khung: cùng hàm mà lệnh `labels` dùng để viết nhãn và vùng xám. Nó không viết ảnh hay nhãn nào.

Mỗi record của bộ đo thuộc một trong hai nhóm:

- **Không dùng được** (`unused`, mọi lon của record cùng trạng thái này), kèm lý do: `no_segment` (không thuộc đoạn nào), `kind:<loại>` (thuộc đoạn không phải đoạn ngày: `negative`, `transient`; bộ gán nhãn chỉ làm đoạn ngày), `not_sampled` (thuộc đoạn ngày nhưng không có trong `frames` của tệp đề xuất), `too_short` (đoạn có lon chưa đủ khung để quyết: lệnh `labels` bỏ cả đoạn).
- **Được kiểm toán**: lấy nhãn và vùng xám của khung từ `frame_labels`. Bỏ các nhãn có tâm nằm ngoài `--region` nới 40 px (bộ dựng ảnh cũng bỏ chúng). Ghép nhãn còn lại với lon bằng luật ghép của bộ đo (`bench_eval.match_cans`; nhãn coi như box của model, cùng độ tin 1,0, theo thứ tự `frame_labels` trả về). Mỗi lon nhận đúng một trạng thái, xét theo thứ tự:
  1. `outside`: vị trí của lon (tâm box, hoặc điểm) nằm ngoài `--region` nới 40 px: bộ dựng ảnh tô xám chỗ đó.
  2. `labelled`: được một nhãn ghép; ghi kèm vị của nhãn.
  3. `greyed`: vị trí của lon nằm trong một vùng xám.
  4. `background`: còn lại, tức bị dạy là nền.

Quy trách nhiệm: mỗi lon `greyed` hoặc `background` ghi quyết định (sau câu trả lời của người) của track phủ nó trên khung đó, dạng `<trạng thái>:<lý do>` (ví dụ `review:no_A_flavour`, `drop:ghost`, `accept:both`, `masked:out_of_scope`). Track phủ lon khi vùng của nó trên khung (box của chính nó ở khung đó, không có thì box trung vị) chứa vị trí của lon; nhiều track cùng phủ thì lấy vùng nhỏ nhất, bằng nhau thì track đứng trước trong tệp đề xuất. Không track nào phủ: `no_track`.

Phía nhãn: mỗi nhãn (sau khi bỏ nhãn ngoài vùng) là `on_can` (ghép được với một lon), `on_ignore` (tâm nằm trên đơn vị `ignore`), còn lại là `off_can` nếu record `complete` và tâm nhãn nằm trong `region` của tệp bộ đo, ngược lại `unverified`.

Kết quả: `audit-<name>.json` và `audit-<name>.md` trong `--out` (thêm `-sealed` khi chấm tập `sealed`). Một hàng cho mỗi lát cắt (các lát cắt của `bench_eval.slices_of`): số ngày, số đoạn, số lon, `labelled`, `greyed`, `background`, `outside`, `unused`, và số nhãn đúng vị trên số nhãn mà lon có vị đã biết. Một bảng quy trách nhiệm. Một bảng lý do `unused`. Một dòng phía nhãn. Nguồn gốc: sha256 của tệp bộ đo, thư mục đề xuất, `mask_ghosts`, tập được chấm. Đây là số mô tả: không khoảng tin cậy, không kết luận hơn/kém.

Giới hạn cần ghi cùng bảng:

- Bộ dựng ảnh còn bỏ một nhãn khi dưới 60% box nằm trong cửa sổ cắt; kiểm toán không mô phỏng bước này (chỉ chạm các lon sát mép trái và mép trên của vùng).
- Câu trả lời của người (rows, review của lần chạy 1507) chỉ có cho 22/11–01/12. Trên các ngày sau đó kiểm toán cho thấy máy một mình, tức mức sàn. Tệp review chỉ đúng với chính các đề xuất và tệp đoạn mà người đã duyệt (mục 5.3); ở V3 nó không được truyền (mục 5.6).
- Số thật ngày 09/12: 333 record của bộ đo đều mang mã `CAP-`; 184 nằm trong đoạn ngày (149 `dev`, 35 `sealed`), 140 nằm trong đoạn đêm (`negative`, khung trống), 7 trong đoạn `transient`, 2 không thuộc đoạn nào. Chỉ 184 record đầu được kiểm toán.

### 5.2 Đưa khung của bộ đo vào mẫu khi kiểm toán (`propose --also-frames`)

`propose` lấy 30 khung trải đều mỗi đoạn, nên khung của bộ đo thường không có trong mẫu. Tuỳ chọn mới:

- `--also-frames FILE`: `FILE` là một tệp bộ đo, hoặc một danh sách mã khung (JSON). Với mỗi đoạn, các mã trong tệp mà là thành viên của đoạn và có ảnh trên đĩa (gọi là k khung, kể cả khung chấm điểm) được đưa vào mẫu; phần còn lại của mẫu là `per_segment − k` khung trải đều trên các thành viên khác. Mẫu vì vậy **giữ nguyên cỡ** `per_segment` (khi k ≥ `per_segment`: mẫu là đúng k khung đó), xếp theo thứ tự của đoạn. Các ngưỡng của luật nhận nhãn tính theo tỷ lệ trên số khung của mẫu, nên giữ cỡ mẫu là giữ luật. Số thật: trong 153 đoạn có khung của bộ đo, 121 đoạn chỉ có 1 khung, và một đoạn ngày có nhiều nhất 9.
- `--only-also`: chỉ đề xuất những đoạn có ít nhất một khung như vậy.

Thư mục đề xuất làm bằng `--also-frames` chỉ dùng cho kiểm toán; lệnh `labels` thật không đọc nó (việc vận hành tách thư mục). Mẫu của kiểm toán khác mẫu thật ở tối đa k khung; quyết định của track vì vậy gần nhưng không trùng tuyệt đối với lần chạy thật, và bảng kiểm toán ghi rõ điều này.

### 5.3 Nguồn A của bộ gán nhãn theo cấu hình (`label_release`)

Khoá cấu hình mới `label_release` (mã một bản phát hành trong `releases\`). Khi có:

- Các bước `propose_train` và `propose_holdout` của vòng lấy trọng số Slide của bản đó làm nguồn A. Bản không tồn tại hoặc không có `MILK_SLIDE_WEIGHTS` thì bước dừng với lỗi, không rơi về bản live.
- Đề xuất được ghi vào **thư mục riêng của bản đó**: `proposals\<group>@<bản>` và `proposals\<group>_holdout@<bản>`; hai bước `redecide` đọc đúng các thư mục này. Lý do: `propose` để nguyên đoạn nào đã có tệp đề xuất, nên nếu dùng chung thư mục thì các đoạn cũ giữ mãi đề xuất của nguồn A cũ.
- Bản ghi của lần chạy (`run.json`) có thêm `label_release`.
- Khoá được **chốt theo lần chạy** (bổ sung ngày 09/12, sau review cả nhánh): lần chạy ghi lại giá trị của khoá khi giai đoạn 1 của nó bắt đầu và chưa có bước nào xong (trường `label_release` trong trạng thái lần chạy), và mọi bước của lần chạy đó (hai bước `propose`, hai bước `redecide`, hai bước xuất câu trả lời, bản ghi `run.json`) dùng giá trị đã chốt. Đổi khoá khi một lần chạy đang dở chỉ có tác dụng từ lần chạy kế tiếp; lần chạy đã có bước xong mà không có giá trị chốt thì dùng bản live.

Khi không có khoá: mọi thứ như hôm nay (bản live, thư mục `proposals\<group>`).

Hệ quả cần biết trước khi bật: chu kỳ đầu sau khi đặt khoá sẽ đề xuất lại **mọi** đoạn ngày bằng nguồn A mới, qua các đêm GPU (bước này tự dừng lúc hết đêm và chạy tiếp đêm sau). V4 đo thời gian đó. Bước `gate1` chấm bộ gán nhãn trên phần giữ riêng; nó đọc đề xuất của `propose_holdout`, nên nó chấm đúng bộ gán nhãn đang được dùng.

Luật nhận nhãn không đổi. Thứ đổi là A thấy được nhiều lon hơn, nên nhiều track đủ điều kiện "cả hai nguồn thấy, vị khớp kho ảnh màu" hơn. Tên lớp của bản được chọn phải nằm trong thứ tự lớp của lần chạy; nếu không, lệnh `labels` dừng với lỗi có sẵn (`frame_labels`).

**Câu trả lời duyệt đi theo lon (bổ sung ngày 09/12, tìm ra lúc đang xây).** Câu trả lời của người trên khung duyệt được lưu theo đoạn và mã track, mà mã track là thứ tự `propose` gặp lon lần đầu (`<đoạn>-t<n>`). Đề xuất lại bằng nguồn A khác thì lon được đánh số khác, nên áp câu trả lời theo mã sẽ rơi vào lon khác mà không có lỗi nào báo. Số thật của lần chạy 1507: 514 câu trả lời (390 gọi vị, 113 ngoài phạm vi, 11 không phải sản phẩm) trên 40 đoạn. Vì vậy:

- `auto_label_review export --proposals DIR`: mỗi câu trả lời được trao cho lon của `DIR` nằm đúng chỗ người đã trả lời. Box của câu trả lời lấy từ dòng audit (`ai_boxes_json`), trên khung duyệt (`capture_id`); lon nhận là track có box ở khung đó (không có thì box trung vị) trùng ít nhất 0,5 IoU; cặp trùng nhiều nhất được xét trước, mỗi lon nhận một câu trả lời. Câu trả lời không tìm được lon thì bỏ ra và được đếm, không bao giờ giữ lại dưới mã cũ. Không truyền tuỳ chọn thì tệp ra y như hôm nay.
- Vòng truyền `--proposals` (thư mục đề xuất của lần chạy) cho hai bước xuất câu trả lời (`review_prev`, `review_export`) khi `label_release` được đặt, hoặc khi đã có một thư mục `proposals\<group>@...`: câu trả lời cho trong thời gian dùng một bản gán nhãn mang mã của thư mục ấy, nên quay về bản live cũng phải đặt theo vị trí.
- Giới hạn còn lại: mỗi đoạn chỉ có một khung duyệt (một audit `REV-` cho một đoạn), nên ở các đoạn đã duyệt (40 đoạn của lần chạy 1507), lon mà chỉ nguồn A mới thấy sẽ ở trạng thái chờ (tô xám) và không được hỏi lại.

### 5.4 Khung của bộ đo không bao giờ vào tập train (`--bench`)

- `slide_dataset build --bench FILE`: khung có mã trong tệp bộ đo bị bỏ, cả khung có nhãn lẫn khung âm (khung trống ban đêm của bộ đo đúng là loại khung mà bước `negatives` hay chọn), đếm vào `skipped_bench`. Phép kiểm dữ liệu sẵn có của lệnh này (hàm `check`, chạy ngay sau khi dựng) thêm một lỗi khi tập đã dựng vẫn chứa một khung của bộ đo; lệnh khi đó thoát với mã lỗi dữ liệu như các lỗi dữ liệu khác.
- Khoá cấu hình `bench_file` (đường dẫn tệp bộ đo): khi có, bước `dataset` của vòng truyền `--bench`.

Chốt chặn đặt ở bước dựng tập vì đó là cửa duy nhất vào tập train. Bước `propose` không cần lọc: một khung của bộ đo lọt vào mẫu chỉ góp vào việc theo dõi lon, nhãn của nó bị bỏ ở bước dựng.

Khung liền kề cùng đoạn với một khung của bộ đo vẫn có thể vào tập train khi ngày đó là ngày train; đó là lát cắt `train-day` của bộ đo, đọc riêng (mục 5.5). Giữ nguyên ngày cho việc đo là quyết định ở mục 7.

### 5.5 Bộ đo biết model đã train trên ngày nào

`bench_predict --train-frames FILE`: `FILE` là `README.json` của một tập train (khoá `frames`), một tệp bộ đo, hoặc một danh sách mã khung. Tệp dự đoán ghi thêm `train_days`: các ngày có ít nhất một khung trong danh sách đó. Khung của phần `val` và khung âm cũng tính là đã thấy.

`bench_eval`: khi ít nhất một tệp dự đoán được chấm có `train_days`, tag `train-day` / `not-train-day` của từng record được tính lại lúc chấm, bằng luật của lần nhập (`bench_manifest._exposure`), trên **hợp** của `train_days` trong đầu tệp bộ đo và `train_days` của mọi tệp dự đoán được chấm. Ngày mà một trong các model đã thấy thì không còn là ngày lạ. Kết quả ghi `train_days` đã dùng. Khi không tệp nào có khoá này: không tính lại gì, bảng ra y như hôm nay.

Việc này đóng điểm để ngỏ của phần 1 (lựa chọn I4): từ nay một model train trên ngày mới không còn được chấm "ngày lạ" trên chính ngày đó.

### 5.6 Việc vận hành (controller làm)

Trong `_robust_bench\labels_p2\`:

- **V1.** Tệp đoạn. Cho kiểm toán: `_robust_bench\days\all.json` của phần 1 (22/11–08/12, 17 ngày). Cho nhãn v2: bản chép chỉ đọc của `segments\slide\` của vòng (22/11–01/12).
- **V2.** `propose --also-frames bench.json --only-also` hai lần trên tệp đoạn của kiểm toán: A = v3 (live) và A = v4real; kho ảnh màu của lần chạy 1507.
- **V3.** `label_audit` cho bốn cấu hình: A = v3 hoặc v4real, `mask_ghosts` tắt hoặc bật. Truyền rows2 và missed2 của lần chạy 1507 (theo mã khung và vị trí), **không truyền tệp review**: câu trả lời duyệt đi theo mã đoạn và mã track, mà đoạn của bộ đo cắt khác đoạn của vòng (trong 40 mã đoạn đã duyệt, 35 mã chỉ vào khung khác ở tệp đoạn của bộ đo, 23 mã không chung khung nào). Báo bảng số phận lon và bảng quy trách nhiệm.
- **V4.** Nhãn v2 cho các ngày train: `propose` A = v4real trên các đoạn train của vòng (không `--also-frames`), `redecide`, `auto_label_review export --audits-file` (audits2 của lần chạy 1507) `--proposals` (thư mục vừa `redecide`) để câu trả lời duyệt đi theo lon (mục 5.3), `mask-report`, `labels --mask-ghosts` với rows2, missed2 và tệp review vừa đặt lại, `slide_dataset build --bench`. So số track được nhận và số box theo tầng với nhãn v1; ghi thời gian `propose` và số câu trả lời đặt được, không đặt được.
- **V5 (cần hoang OK).** Một đêm train công thức của lần chạy 1507 trên nhãn v2, chấm trên bộ đo, so với dải nhiễu của ba lần seed.

## 6. Thước đo để biết có tác dụng

- Kiểm toán: tỷ lệ lon của bộ đo thành `labelled` tăng, `background` giảm, khi đổi A và khi bật `mask_ghosts`; `off_can` trên khung `complete` không tăng; đúng vị của nhãn không giảm.
- Nhãn v2: số track được nhận ở tầng dưới (y ≥ 550) so với 10 của nhãn v1; phần xám của vùng kệ ở khung trung vị dưới 1/3 (`mask-report`, luật dừng có sẵn).
- V5: hiệu ghép cặp trên bộ đo so với dải seed; box có tên trên khung trống không tăng.

## 7. Việc cần hoang quyết (không chặn phần code)

1. Bật `mask_ghosts` và đặt `label_release` trên vòng đang chạy, sau khi có số của V3 và V4. Đặt `label_release` làm chu kỳ kế tiếp đề xuất lại mọi đoạn (mục 5.3).
2. Đặt `bench_file` trên vòng (khung của bộ đo không vào tập train).
3. Giữ các ngày 02, 04, 05, 06, 08/12 làm ngày đo: ở chu kỳ tới vòng sẽ tự đưa các ngày dùng được sau 01/12 vào tập train, và lát cắt "ngày lạ" của bộ đo sẽ chỉ còn 2–3 ngày (dưới ngưỡng 6 ngày để kết luận). Cách giữ: thêm các ngày đó vào `holdout_days.json` của vòng (tệp chỉ thêm, không xoá; chúng sẽ được tính vào tập S2/S3 của cổng). Người viết đề xuất giữ, và lấy ngày train mới từ 09/12 trở đi.
4. Một đêm GPU cho V5.

## 8. Lựa chọn của người viết

- Không xây "chép nhãn theo vị trí" và không đổi thứ tự hàng chờ duyệt (mục 1, mục 2).
- Kiểm toán là phép "nếu như" trên đầu ra của bộ gán nhãn: gọi `_segment_inputs` và `frame_labels` của chính lệnh `labels`, bỏ qua bộ lọc khung chấm điểm và phần giữ riêng, giữ luật bỏ đoạn `too_short`.
- Thứ tự trạng thái của lon: `outside`, `labelled`, `greyed`, `background`. Lon `greyed` xét theo vị trí (tâm box hoặc điểm), không theo phần diện tích bị phủ.
- Kiểm toán không mô phỏng luật 60% của cửa sổ cắt.
- Nhiều track phủ một lon: lấy vùng nhỏ nhất.
- `--also-frames` giữ cỡ mẫu `per_segment` thay vì cộng thêm khung.
- `label_release` sai thì dừng, không rơi về bản live; đề xuất vào thư mục riêng theo bản; `gate1` chấm bộ gán nhãn đang dùng.
- `--bench` chỉ ở bước dựng tập, không ở `propose`.
- Hợp `train_days` của đầu tệp bộ đo và của mọi tệp dự đoán khi chấm; khung `val` và khung âm tính là đã thấy.
- Nhãn v2 dùng v4real làm nguồn A: bản tốt nhất đang có trên bộ đo; box thừa của nó ở mép trên khung nằm ngoài vùng của bộ gán nhãn.
- (Bổ sung 09/12) Khi đề xuất được làm lại, câu trả lời duyệt được đặt theo vị trí (IoU từ 0,5 trên khung duyệt); câu không tìm được lon thì bỏ, không giữ mã cũ. Vòng tự làm việc này khi `label_release` được đặt hoặc đã từng được dùng; không có khoá mới.
- (Bổ sung 09/12) Kiểm toán ở V3 không dùng tệp review, vì đoạn của bộ đo cắt khác đoạn của vòng.

## 9. Để lại cho người xây

Tên hàm nội bộ, cách in bảng Markdown, cách tổ chức test, miễn là các chữ ký và giá trị ghi trong kế hoạch được giữ.
