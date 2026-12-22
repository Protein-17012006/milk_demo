# SAM 3 đếm thêm những lon model đang chạy bỏ sót — thiết kế

Ngày 22/12/2026. Trạng thái: hoang chọn hướng (*"ok duyệt"*) và duyệt bản thiết kế này (*"duyệt"*) cùng ngày. Đã viết xong trên
laptop; chưa cài lên máy nào.

Liên quan:
- `2026-11-24-reliability-design.md` mục 1.1: vùng tủ `MILK_DISPLAY_ZONE`.
- `2026-11-25-auto-label-design.md` mục 5.2: SAM 3 làm nguồn hộp của vòng train.
- `2026-11-27-operations-loop-design.md` mục 5.2: release, Roll back.

## 1. Vì sao làm

Model đang chạy (R1) tìm đủ lon thấy rõ nhưng sót lon bị che một phần, nhất là ở tầng dưới. Train thêm chỉ nhích lên
từng chút và cần nhãn của người. SAM 3 tìm theo chữ "can", không cần nhãn, và thấy phần lớn số lon đó. Đến nay nó chỉ
được dùng để tạo nhãn. Worker đọc 30 giây mỗi 5 phút nên SAM 3 (0,19 giây mỗi ảnh) đủ nhanh để tham gia đếm.

**Công của người:** không nhãn nào cho mỗi sản phẩm hay mỗi camera. Mỗi camera cần vùng tủ, là cài đặt đã có sẵn.

## 2. Hệ thống sẽ làm gì

1. Mỗi lần worker lưu một capture, nếu model đang chạy gọi tên được từ 3 sản phẩm trong vùng tủ (ở tủ này là lon Slide)
   thì worker đưa ảnh vùng tủ (nới 60 px mỗi phía) cho SAM 3.
2. Hộp của SAM 3 được tính là **lon thêm** khi đủ ba điều: điểm từ 0,6; tâm nằm trong vùng tủ; không trùng hộp nào của
   release (luật `merge` sẵn có, chung từ nửa hộp nhỏ hơn).
3. Lon thêm nằm ở trường riêng `extra_cans` của capture: số lon, các hộp, thời gian chạy. `rows`, `detections`,
   `units_found` và cờ giữ nguyên, nên **số theo từng vị không đổi**.
4. Backend cộng số lon thêm vào dòng tồn kho `UNRECOGNIZED`, làm mượt qua 3 capture như mọi dòng khác. Trang Category
   (tài khoản của đội) đã có câu "N units on the shelf matched no SKU" đọc từ dòng này; website không phải sửa.
5. Lon thêm **không** vào hàng chờ soát, khung gán nhãn, các chỉ số trang Model hay CV Output.

Khi SAM 3 chưa nạp xong, lỗi hoặc quá 3 giây: capture vẫn được lưu với số của model đang chạy, `extra_cans` ghi lí do, và
backend giữ số lon thêm cũ thay vì kéo về 0. SAM 3 được khởi động lại, nhiều nhất 10 phút một lần. Số cũ chỉ được giữ
30 phút: SAM 3 không trở lại thì số lon thêm về 0. Các hộp không tên của chính release luôn tính theo capture mới nhất.

**Bật và tắt:** `MILK_SLIDE_FINDER=sam3` trong release, nên Roll back là tắt. `MILK_SAM3_ROOT` trong `worker.env` chỉ chỗ đặt
môi trường và trọng số. Không có vùng tủ thì không chạy.

## 3. Số đo

Tính ngày 22/12/2026 từ hộp đã lưu, 8 ngày dev, 1.720 lon, đáp án đã có người soát. Không mở ngày niêm phong. Ba con số là
ba kiểu cắt ảnh đã đo; kiểu cắt ở mục 2 chưa đo riêng. Code đã viết chạy lại trên các hộp đó ra đúng các số này.

| | R1 đang chạy | R1 + SAM 3 theo mục 2 |
|---|---|---|
| Lon tìm được | 0,769 | 0,918 / 0,922 / 0,928 |
| Tầng dưới (402 lon) | 153 | 296 / 300 / 313 |
| 81 khung tháng 12: lệch trung bình (trị tuyệt đối) | 4,1 lon | 1,3 / 1,5 / 1,5 lon |
| Khung lệch không quá 2 lon | 19 | 70 / 70 / 67 |
| Khung lệch nặng nhất | 9 lon | 4 lon |
| Lon thêm trên 138 khung không có lon | | 0 |

- **Vì sao cần vùng tủ.** Không có nó, SAM 3 đếm cả hũ kẹo tròn trên bàn bên cạnh: một khung thừa 26 hộp. Trung bình vẫn
  đẹp vì khung thừa bù khung thiếu.
- **Vì sao cần 3 sản phẩm.** Khi tủ bị dời đi, chỗ đó có thể là hàng khác, ví dụ hộp thiếc tròn.
- **Ngày mới** (09 đến 17/12, chưa model nào học): trong 103 chỗ chỉ SAM 3 thấy mà người đã đọc mù, luật này giữ 94, và 89
  trong đó là lon Slide. Nó bỏ 3 lon thật và 6 trong 11 chỗ là hàng khác.
- **Giới hạn.** Một camera, một loại hàng. Luật vùng tủ được chọn sau khi thấy số dev. SAM 3 từng trượt hộp sữa nhỏ xếp sát
  (46/104), nên chưa dùng cho loại hàng đó.

## 4. Các cách đã cân nhắc

| Cách | Được | Mất |
|---|---|---|
| **A. Tiến trình riêng, trường riêng (chọn)** | SAM 3 hỏng không làm dừng đếm; không sinh việc cho người | phải sửa cả worker và backend |
| B. Ghi như hộp không tên | chỉ sửa worker | mỗi capture mở lại một mục trong hàng chờ soát, khung gán nhãn thêm khoảng 4 hộp phải trả lời |
| C. Nạp SAM 3 trong worker | ít thành phần hơn | cần thư viện mới trong môi trường của worker, trên máy đang chặn DLL mới; SAM 3 sập thì mất cả số đếm |

## 5. Các phần phải làm

| Phần | Việc |
|---|---|
| `server/milk/finder.py` (mới) | cắt ảnh, gọi tiến trình SAM 3, giới hạn thời gian, luật ở mục 2 |
| `training/store_view/sam3_serve.py` (mới) | tiến trình SAM 3, chạy trong `.venv-sam3`, nhận ảnh và trả hộp qua stdin/stdout; tự thoát khi worker thoát |
| `training/store_view/sam3_boxes.py` | nhận vùng cắt theo từng ảnh |
| `server/milk/counter.py`, `config.py` | gọi finder khi lưu capture; đọc cài đặt |
| `backend/ingest/ingest_captures.py` | đọc `extra_cans`, cộng vào dòng `UNRECOGNIZED`, không tạo mục chờ soát |
| `scripts/live_check.py` | một dòng: bao nhiêu capture của giờ qua có câu trả lời của SAM 3, bao nhiêu lần không hỏi vì ít hàng |
| Tài liệu | `architecture.md`, `runbook.md`, `worker/README.md` |

## 6. Coi là xong khi

1. Code mới chạy trên hộp đã lưu ra đúng các số ở mục 3.
2. Tắt cài đặt thì bản ghi capture giống hệt hiện nay.
3. Giết tiến trình SAM 3 giữa chừng: đếm vẫn chạy, capture ghi lí do, số cũ không về 0 trong 30 phút.
4. Capture có lon thêm không tạo mục nào trong hàng chờ soát, và khung gán nhãn không có thêm hộp.
5. Cả bộ test đạt.

## 7. Đưa lên chạy thật (mỗi bước xin phép riêng)

1. Camera lắp lại; đặt lại vùng tủ nếu góc nhìn đổi.
2. Cài worker và release lên máy GPU. Kiểm trước: SAM 3 chạy được dưới tài khoản SYSTEM (chưa thấy ghi lần nào), và đo lại
   bộ dev với đúng kiểu cắt ở mục 2, phải từ 0,91.
3. Chạy câm vài ngày: `extra_cans` được ghi, chưa nơi nào hiện.
4. Release backend: số lon thêm hiện ở trang Category.

## 8. Không làm trong đợt này

- Gọi tên lon thêm. Hơn một nửa số lon đó người cũng không đọc được vị.
- Hiện số lon thêm cho người xem Dashboard, hay đưa vào CV Output.
- Đổi luật hết hàng, bật lại vòng train, đổi model đang chạy.
