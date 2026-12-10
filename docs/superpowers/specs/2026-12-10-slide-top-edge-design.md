# Luật mép trên cho đường đọc Slide — thiết kế ngắn

Ngày 10/12/2026. Người quyết định: hoang ("ok làm theo lời khuyên", 10/12 ~10:35). Cách làm việc của đợt này: làm
luôn, không có vòng duyệt thiết kế; các lựa chọn dưới đây là của người viết, ghi ra để hoang sửa nếu cần.

## Vì sao

Các bản Slide train trên khung hình cửa hàng (v4real, V5, R1) vẽ hộp có tên ở hàng pixel đầu tiên của khung hình khi
quầy đã đóng ban đêm. Vòng lặp dừng candidate khi nó vẽ nhiều hơn bản live quá 1,0 hộp trên 100 khung hình đêm, tính
theo từng khung (`ops/decide.py`, `night_rate`). v4real bị dừng vì luật này ngày 08/12 (17,5). Trên 136 khung hình đêm
trống của benchmark, con số của luật là: R1 7,4, V5 35,3, v4real 31,6. R1 đang chạy song song từ 10/12 10:26 và nhiều
khả năng bị dừng tối 10/12.

Số đo trên benchmark (`_robust_bench`, 298 khung hình dev, hộp "chạm mép trên" = đỉnh hộp cách mép trên khung hình
không quá 2 px):

| Bản | Hộp có tên chạm mép trên, cả 298 khung | Trong đó có tâm nằm trong vùng kệ | Con số của luật sau khi bỏ các hộp đó |
|---|---|---|---|
| R1 | 17 | 0 | 0,0 |
| V5 | 70 | 0 | 0,7 |
| v4real | 63 | 0 | 0,0 |

Vùng kệ bắt đầu ở y = 113, nên không lon nào trên kệ chạm tới mép trên. Bỏ các hộp này không làm mất lon nào của
benchmark.

## Mục tiêu

- Một release có thể yêu cầu bỏ các hộp Slide chạm mép trên của ảnh mà model đọc.
- Bản live hiện tại (`long-store-v1-det+slide-v3`) đọc y như trước: nó không đặt thiết lập này.

## Không làm

- Không lọc theo vùng kệ. Việc có đếm lon Slide nằm ngoài kệ hay không là câu hỏi sản phẩm còn mở.
- Không đổi luật hộp ban đêm của vòng lặp. Hộp sai vẫn là hộp sai trên dữ liệu; che nó khỏi luật thì không sửa gì.
- Không đụng các mép khác của khung hình: chưa có số liệu nào cho thấy cần.
- Không đụng đường đọc sữa (`long`).

## Các cách đã cân nhắc

1. **Thiết lập riêng của release, áp trong `SlidePipeline.detect` (chọn).** Khóa `MILK_SLIDE_TOP_EDGE` = số pixel; mặc
   định 0 = tắt. Release nào đặt thì bản đó bỏ hộp; lần chạy song song đo đúng thứ sẽ lên live. Bản live không đổi.
2. Luật chung cho mọi release trong đường đọc. Đổi luôn kết quả của bản live (v3 có 18 hộp chạm mép trên ở 298 khung)
   mà không qua chạy song song, và trái nguyên tắc "một release đọc như nhau ở mọi ngày".
3. Sửa luật hộp ban đêm để bỏ qua hộp ở mép trên. Worker vẫn ghi các hộp đó vào capture.
4. Train lại để model tự hết. R1 đã giảm khoảng 80 % nhưng chưa hết; mỗi lần thử mất một đêm GPU.

## Thiết kế

- `server/milk/slide_adapter.py`:
  - `top_edge_px(raw)`: đọc thiết lập. Thiếu hoặc rỗng → 0. Không phải số, số âm, `nan`, `inf`, hoặc lớn hơn 32 px
    → `ValueError` khi nạp pipeline, trước khi nạp weights (candidate ghi sai **giá trị** thì dừng với lỗi, không
    chạy tiếp với luật bị tắt hay với các lon ở hàng đầu của kệ bị bỏ). Giới hạn 32 px: hộp có đỉnh xa mép hơn thế
    thì không còn là "chạm mép".
  - `off_top_edge(dets, px)`: bỏ hộp có `y <= px`; `px = 0` giữ nguyên danh sách.
  - `SlidePipeline.detect` gọi `off_top_edge` sau `to_detections`, tức sau bước gộp hộp trùng: benchmark đo trên hộp
    đã gộp, nên luật áp đúng chỗ đã đo.
- Tọa độ là của ảnh model đọc. Worker trên HUYHOANG không đặt `MILK_ROI` (kiểm tra 10/12), nên ảnh đó là cả khung hình.
- Hộp Slide bị bỏ thì không còn che hộp của đường đọc sữa nằm dưới nó (`pipeline.merge`). Bản live vốn đã như vậy ở
  các khung đó, nên candidate và live bằng nhau ở điểm này.
- Giá trị dùng cho release: 2 (px), đúng ngưỡng đã đo.

## Kiểm tra

- Test trong `tests/test_pipeline.py`: hàm lọc, cách đọc thiết lập, và `SlidePipeline` với một YOLO giả (không đặt
  khóa → giữ mọi hộp; đặt 2 → bỏ hộp mép trên; đặt sai → lỗi khi nạp).
- Trên HUYHOANG, trước khi đưa lên worker: chấm lại R1 qua `bench_predict` với release có `MILK_SLIDE_TOP_EDGE=2`.
  Phải ra: số lon tìm được trên dev bằng R1 (1322/1600), con số của luật hộp ban đêm 0,0.

## Đưa lên

- Nhánh deploy = commit đang chạy trên HUYHOANG (d19e65c) + riêng commit code này. Không đưa cả `main`: `main` còn
  chứa các phần chưa được duyệt cài lên worker.
- Khởi động lại `milk-worker` giữa hai cửa sổ lấy mẫu. `milk-ops` không cần khởi động lại (không đổi `ops/`).
- Release mới của R1 có thêm khóa này. R1 không có khóa đang chạy song song; release mới chờ tới khi bản đó dừng.
- Release có khóa chỉ được tạo sau khi worker đã chạy code mới. Code cũ hơn commit này bỏ qua khóa mà không báo gì:
  nếu phải lùi code trong lúc một release có khóa đang live hoặc đang chạy song song thì lùi release đó trước, vì
  cùng một `model_version` sẽ đọc lại có hộp ở mép trên.

## Ghi lại từ review (10/12), chưa làm

- Gõ sai **tên** khóa (ví dụ `MILK_SLIDE_TOPEDGE`) thì release vẫn nạp được và luật tắt: `release.load_release` chỉ
  kiểm tra tiền tố `MILK_SLIDE_`. Bước chấm benchmark trước khi tạo release (con số của luật hộp ban đêm phải là
  0,0) bắt được lỗi này. Kiểm tra tên khóa trong `load_release` là việc riêng.
- `training/store_view/evaluate.py` `apply_env` chỉ xóa các khóa `MILK_LONG_*` giữa hai lần đo, nên một khóa
  `MILK_SLIDE_*` đặt cho bản mới còn lại cho bản cũ. Công cụ offline; đúng với mọi khóa Slide từ trước.
