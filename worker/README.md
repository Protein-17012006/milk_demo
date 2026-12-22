# Worker đếm trên GPU

Kiến trúc hybrid: AWS là hub (nhận luồng từ tiệm, dashboard, lưu trữ), còn việc đếm chạy trên GPU của một máy
trong team. Từ 23/11/2026 đó là máy HUYHOANG (Windows, xem mục "Chạy trên Windows"); trước đó là máy long
(Linux, systemd). Worker kéo luồng từ hub qua RTSPS, đếm, rồi gửi kết quả về hub qua HTTPS kèm token. Máy chạy
worker **không mở cổng nào, không lưu ảnh**: ảnh đã che mặt do hub lưu lên S3. Đặt `MILK_RESULTS_BUCKET` thì worker tự
ghi đúng những file đó lên S3 bằng key AWS riêng của máy (quyền hẹp, `infra/gpu-access.yaml`), không gửi gì cho hub nữa;
cách bật và cách quay lại ở `docs/runbook.md`.

```
camera -> relay tại tiệm -> hub AWS (MediaMTX) --RTSPS--> worker trên máy GPU
                                   ^                            |
                                   +------ HTTPS + token -------+  (kết quả, ảnh đã che mặt)
```

## Cần có

- `ffmpeg` và `ffprobe` (`sudo apt install ffmpeg`).
- Python của môi trường đang chạy model (torch, ultralytics, lancedb), cộng thêm
  `pip install -r server/requirements-worker.txt`.
- File `worker.env` do hoang gửi riêng. File này chứa mật khẩu và token: không commit, không
  dán lên Confluence hay Sheet.
- Che người trước khi lưu hoặc hiển thị, hai lớp chạy nối nhau:
  - `MILK_PERSON_MODEL`: trọng số YOLO bản COCO gốc (ví dụ `yolo26s.pt`), che cả người. Bắt được
    cả người nhìn từ trên xuống, trường hợp YuNet bỏ sót.
  - `MILK_YUNET`: model YuNet `face_detection_yunet_2023mar.onnx`
    ([opencv_zoo](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet)), che mặt.

  Không nạp được cả hai thì worker vẫn đếm nhưng hub không lưu ảnh nào.

## Chạy thử

```bash
git clone <repo> ~/milk-camera && cd ~/milk-camera/server
python -m milk.counter --env ~/milk-camera/worker.env
```

Đúng thì log có dòng `camera CAM-S01-A, pipeline ... on cuda` và dashboard hiện
`Model: ... (cuda · gpu-worker)`.

## Phiên bản model

Mỗi kết quả worker lưu đều có trường `model_version`. Trang Model trên website dựa vào trường này để so trước và sau
mỗi lần đổi model. Kết quả còn có `detections`: từng hộp với độ tin cậy riêng của nó.

Có hai cách đặt model cho worker. Cách thứ hai là cách dùng trên máy đếm thật.

### Cách cũ: biến trong `worker.env`

Khi `worker.env` không có `MILK_RELEASES_DIR`, worker đọc `MILK_PIPELINE`, các biến `MILK_LONG_*`, `MILK_SLIDE_*` và
`MILK_MODEL_VERSION` thẳng từ file đó. Không đặt `MILK_MODEL_VERSION` thì worker tự ghép `MILK_PIPELINE` với tên thư
mục chứa `MILK_SLIDE_WEIGHTS`, ví dụ `long+slide:runs_v3`.

### Bản chạy (release) và trang Model

Khi `worker.env` có `MILK_RELEASES_DIR=<thư mục>`, worker bỏ qua các biến model trong `worker.env` và đọc chúng từ một
*bản chạy*. Thiết kế: `docs/superpowers/specs/2026-11-27-operations-loop-design.md`, mục 5.2.

```
<MILK_RELEASES_DIR>\
  live.json                  {"live": "<id>", "previous": "<id>"|null, "candidate": "<id>"|null}
  <id>\release.json          các biến model của bản đó, và tiêu chí để chấm khi nó chạy song song
  worker-status.json         worker ghi lúc khởi động: nó đã nạp bản nào
  candidate-status.json      worker ghi về bản ứng viên: số lượt đọc, số lượt trễ, lý do dừng
```

- **`live`** là bản worker đang chạy. Id của nó là `model_version` trên mọi kết quả.
- **`candidate`** là bản chạy song song: nó đọc lại đúng các frame bản live vừa lưu, sau khi lượt đọc đã xong. Kết quả
  của nó được lưu riêng và không hiện cho người xem. Worker chỉ chạy bản ứng viên khi đọc theo nhịp
  (`MILK_SAMPLE_EVERY_S` lớn hơn 0).
- **Một bản chạy chứa trọn bộ biến model.** Biến nào bản đó không ghi thì coi như không đặt, dù `worker.env` có ghi.
- **`live.json` hoặc bản live đọc không được thì worker dừng**, không lặng lẽ chạy bằng biến cũ. Bản ứng viên hỏng thì
  bản live vẫn chạy.

**Tạo một bản chạy:**

```
python -m ops.make_release --root C:\Users\huyho\Datagent\releases --id <id mới> --kind rules ^
    --from-release <id bản đang live> --set MILK_SLIDE_CONF=0.35
```

`--kind` là `detector` (đổi trọng số), `gallery` (đổi kho ảnh), `rules` (đổi luật đọc) hoặc `baseline`. Một bản đã tạo
không bao giờ bị ghi đè. Tạo xong không đổi gì ở bản live.

**Đưa một bản lên chạy thật:** không sửa file nào bằng tay. Task `milk-ops` (`worker\windows\run-ops.ps1`, chạy
`python -m ops.runner`) thấy thư mục mới, cho nó chạy song song với bản live, và chép số liệu lên website. Trên trang
Model, khối "Model versions" hiện kết luận từ các frame người đã chấm; `team_admin` bấm `Put live`, `Discard` hoặc
`Roll back`. `milk-ops` đổi `live.json`, khởi động lại task `milk-worker`, và chỉ báo xong khi `worker-status.json`
ghi đúng bản mới.

**Khi `milk-ops` hỏng** (log ở `logs\ops-<ngày>.log`):

1. Đổi bằng tay: sửa `live.json` cho `live` trỏ tới bản muốn chạy, để `candidate` là `null`, rồi
   `Stop-ScheduledTask milk-worker; Start-ScheduledTask milk-worker`. Khi `milk-ops` chạy lại, nó lấy `live.json` làm
   chuẩn và sửa bảng trên website theo.
2. Bỏ hẳn cách này: xoá dòng `MILK_RELEASES_DIR` khỏi `worker.env` và khởi động lại task. Worker quay về đọc biến trong
   `worker.env` như cách cũ.

## Chạy trên Windows (máy HUYHOANG, từ 23/11)

- **Thư mục gốc** `C:\Users\huyho\Datagent`, đặt tên giống `~/Desktop/Datagent` của máy long. Bên trong có:
  - `carton_recognition\`, `yolo\`, `slide_pilot\runs_v3\`, `ingest_bench\data\models\`.
  - `milk_demo\` (repo này), `worker.env`.
  - `.venv\`: Python 3.12, torch 2.11.0+cu128, ultralytics 8.4.47, lancedb 0.40.0, opencv-contrib-python 4.10.0.84.
- **`worker.env`**: đường dẫn viết bằng `/`, ví dụ `C:/Users/huyho/Datagent/...`. Chỉ `SYSTEM` và người dùng máy
  được đọc file (đặt bằng `icacls`).
- **ffmpeg**: cài bằng `winget install --id Gyan.FFmpeg -e`. Script chạy nền tự tìm ffmpeg, vì PATH của
  `SYSTEM` không có thư mục của winget.
- **Chứng chỉ của hub**: hub dùng chứng chỉ TLS tự ký (`CN=milk-demo-ingest`), và ffmpeg 9 trên Windows từ chối
  chứng chỉ đó (log báo `Peer certificate failed verification`). Lấy chứng chỉ ngay trên hub bằng
  `.\infra\remote-run.ps1 "cat /etc/mediamtx/server.crt"`, lưu thành `C:\Users\huyho\Datagent\hub-ingest.crt`, rồi
  thêm hai dòng vào `worker.env`:

  ```
  MILK_STREAM_CA_FILE=C:/Users/huyho/Datagent/hub-ingest.crt
  MILK_STREAM_TLS_NAME=milk-demo-ingest
  ```

  Worker vẫn kiểm chứng chỉ, nhưng chỉ tin đúng chứng chỉ của hub. Dựng lại hub là sinh chứng chỉ mới, nên phải
  chép lại file này.
- **Đăng ký chạy nền** (một lần, PowerShell quyền admin):
  `powershell -ExecutionPolicy Bypass -File worker\windows\register-task.ps1 -Root C:\Users\huyho\Datagent`.
  Lệnh này tạo task `milk-worker`:
  - Chạy `worker\windows\run-worker.ps1` khi máy khởi động, dưới tài khoản `SYSTEM`.
  - Worker chạy ở mức ưu tiên thấp. Worker thoát thì 5 giây sau chạy lại.
  - Log ở `logs\worker-YYYY-MM-DD.log`, giữ 14 ngày.
- **Bật và tắt**: `Start-ScheduledTask milk-worker` và `Stop-ScheduledTask milk-worker`. Trước khi bật, phải tắt
  worker ở máy khác đang đếm cùng camera.
- **Nạp torch trước**: trên Windows, gói `milk` nạp torch trước mọi thư viện native khác. Nếu ssl và cv2 nạp trước
  torch thì pyarrow (lancedb dùng) làm tiến trình chết với lỗi 0xC0000005. Chi tiết ở `server/milk/torch_first.py`.
  Sau mỗi lần nâng torch hoặc pyarrow, chạy `python -m pytest tests/test_torch_first.py` trên máy đó.

## Vòng chậm (phần 4)

Vòng chậm tự train lại model đếm lon Slide trên máy HUYHOANG, bằng nhãn người gán, rồi đưa bản mới qua cửa của phần
1: nó chỉ tạo một thư mục release, không bao giờ sửa `live.json` hay khởi động lại worker. Thiết kế:
`docs/superpowers/specs/2026-11-29-operations-loop-part4-slow-loop-design.md`.

Task `milk-ops` (`python -m ops.runner`) quyết định khi nào làm gì (`ops/decide.py`, hàm `cycle_steps`), mỗi phút
một bước. Mỗi chặng của một lần train là một tiến trình riêng, `python -m ops.cycle`, chạy ở mức ưu tiên thấp. Tiến
trình đó chạy lần lượt các lệnh `python -m training.store_view.…`, và chạy tiếp từ bước chưa xong khi bị dừng giữa
chừng hay khi máy khởi động lại.

- **Khi nào bắt đầu:** 14 ngày sau lần train trước, hoặc khi có 300 nhãn vị sạch mới; xét mỗi 30 phút. Không bắt
  đầu khi có bản ứng viên đang chạy song song hay đang chờ.
- **Chặng 1** chạy ngay:
  - Lấy frame về (`harvest`), chia đoạn, xuất audit, dựng nhãn sạch và kho ảnh màu.
  - Tới đêm (22:00–06:00) mới chạy các bước dùng GPU: đề xuất lon trên các đoạn train và đoạn giữ riêng, ảnh nền ban
    đêm.
  - Quyết lại với kho ảnh mới, áp cổng 1, rồi đẩy tối đa 20 frame review lên trang Model.
- **Chặng 2** chạy vào đêm đầu tiên thoả cả ba điều kiện:
  - mọi frame review đã xong, hoặc đã tới 21:00 của ngày sau đêm đẩy frame;
  - ngày giữ riêng mới nhất đã qua, và frame chấm điểm của nó đã chấm xong hoặc đã quá 48 giờ;
  - không có bản ứng viên.

  Các bước: lấy frame, xuất audit và câu trả lời review, viết nhãn, kiểm S2, dựng và kiểm tập train, train (GPU), ảnh
  nền của các đêm mới (`negatives2`, GPU), cổng C (GPU), rồi tạo release.
- **Kết quả:**
  - Qua cổng: có thư mục mới trong `releases\` (id dạng `…+slide-v4real-<YYYYMMDD>`). `milk-ops` cho nó chạy song
    song như mọi bản khác.
  - Không qua (cổng 1, kiểm dữ liệu, cổng C) hay lỗi: trang Model có một dòng "Stopped" mang tên lần chạy, kèm lý do.
- **GPU bận hay hết giờ:**
  - Một bước GPU không bắt đầu ngoài đêm hay sau giờ chặn của nó: 05:45; train 05:30; cổng C 05:15.
  - Train cần GPU trống ít nhất 18 GB, và đủ trọn 4 giờ trước 05:30 (trừ 45 phút dự phòng). Cổng C cũng cần 18 GB.
  - Thiếu thì chặng tạm dừng (`stage1_paused` hay `stage2_paused`) và chỉ chạy lại vào một đêm sau, không phải ngay
    đêm đó.
- **Lỗi:**
  - Một chặng thôi ghi nhịp sống quá 10 phút thì được chạy lại, tối đa 2 lần. Một lần không khởi chạy được chặng cũng
    tính vào đó. Quá số đó thì lần chạy thành `failed`.
  - Sau một lần chạy lỗi, 24 giờ sau mới bắt đầu lần mới. Lỗi hai lần liền thì chờ tới lịch 14 ngày.

**Bật và tắt:** ghi `C:\Users\huyho\Datagent\training\CAM-S01-A\settings.json` dạng `{"enabled": true}` hoặc
`{"enabled": false}`, rồi khởi động lại `milk-ops` (`Stop-ScheduledTask milk-ops; Start-ScheduledTask milk-ops`).
- Cấu hình camera trong repo (`training/store_view/cameras/CAM-S01-A.json`, khối `training`) để `"enabled": false`.
  `settings.json` ghi đè từng khoá của khối đó, nên cũng dùng để đổi một ngưỡng mà không sửa repo, ví dụ
  `min_train_hours` (mặc định bằng `train_hours`), `train_batch` (mặc định 8), `min_free_gb`, `review_cap`.
- Tắt vòng không dừng một chặng đang chạy: chặng đó chạy tiếp tới khi tự tạm dừng (bước GPU ngoài đêm) hay xong.
  Muốn dừng ngay thì kết thúc tiến trình `python -m ops.cycle` của nó cùng các tiến trình con
  (`taskkill /T /F /PID <pid>`).

**File trạng thái:** tất cả nằm dưới `C:\Users\huyho\Datagent\training\CAM-S01-A\`, không bao giờ vào repo.

```
settings.json             cờ bật/tắt, và các khoá ghi đè khối "training" của cấu hình camera; "mask_ghosts": true =
                          nhãn tô xám lon bị loại vì ghost và cổng 1 tính chúng là đã phủ (mỗi lượt giữ giá trị
                          cổng 1 đã dùng, ghi trong gate1.json, dù công tắc đổi giữa hai chặng); "box_source":
                          "sam3" = bước propose tìm lon bằng SAM 3 (trọng số ở _sam3\sam3, chạy trong .venv-sam3),
                          bỏ khoá này hay ghi "yoloe" = YOLOE như trước; đoạn đã có file đề xuất thì giữ nguyên
holdout_days.json         các ngày giữ riêng đã rút: chỉ thêm, không bao giờ xoá
runs\<id>\state.json      trạng thái lần chạy: status, bước đang chạy, các bước đã xong, nhịp sống, lỗi, kết quả
runs\<id>\run.json        sổ của lần chạy (spec 5.11), ghi lại mỗi khi một chặng dừng
runs\<id>\stage<N>.log    output của tiến trình chặng N
runs\<id>\steps.json      từng lần thử của mỗi bước: giờ bắt đầu, giờ kết thúc, mã thoát, lệnh
runs\<id>\gate1.json      số của cổng 1; reuse_to_check = các lần dùng lại vị ở chỗ đáp án trống, để người xem
                          (đáp án có thể thiếu lon bị che: thêm dòng nếu có lon, không tính là sai)
runs\<id>\gate.json       số của cổng C
runs\<id>\pushed.json     frame review đã đẩy, và các đoạn bị bỏ qua vì không còn frame nào
runs\<id>\result.json     {"release": "<id>"} khi lần chạy đã tạo release
```

- Trong `runs\<id>\` còn có `labels\` (nhãn, `used_audits.json`, `summary.json` đếm các lon mà câu trả lời của người
  đổi so với máy), `dataset\` (`README.json`, `check.json`), `train\` (`train.json`, `slide.pt`) và `fed_back.json`.
- `segments\slide\`, `proposals\` và `negatives\` dùng chung giữa các lần chạy.
- **`#state.training`:** dòng `#state` của camera trong bảng model-versions có bản tóm tắt cho website: `enabled`,
  `run`, `status`, `step`, `waiting_for` và `until` (chờ gì, tới khi nào), `next_schedule`, `clean_new` và
  `min_clean_labels`, `last_result`.
- Log của `milk-ops` ở `logs\ops-<ngày>.log`.

**Chạy tay một chặng:**
1. Tắt vòng trước (như trên). Kiểm `state.json`: không có chặng nào của lần chạy đó đang chạy (`stage1_running` hay
   `stage2_running` với nhịp sống mới). Nếu không, hai tiến trình ghi đè trạng thái của nhau.
2. Từ `C:\Users\huyho\Datagent\milk_demo`, dưới tài khoản người dùng máy:

   ```
   $env:AWS_PROFILE = "milk"
   C:\Users\huyho\Datagent\.venv-ops\Scripts\python.exe -m ops.cycle --root C:\Users\huyho\Datagent `
       --camera CAM-S01-A --run <id> --stage 1
   ```

   Dùng `--stage 2` cho chặng 2. Bước đã xong được bỏ qua, và bước GPU ngoài đêm làm chặng tạm dừng. Chặng 2 không
   chạy khi chặng 1 chưa xong. Một lần chạy đã kết thúc (`done` hay `failed`) không chạy lại.
3. Xong thì bật vòng lại.

**Lấy frame (`harvest`):**
- `--auto-range` (vòng chậm dùng) lấy các ngày từ ngày cuối của `manifest.jsonl` tới hôm qua (giờ ICT). Ngày cuối
  được lấy lại, nên một ngày mới lấy được nửa chừng (như 26/11, lấy lúc 14:47) được lấy cho đủ.
- Manifest được gộp theo capture id: dòng đã có thì giữ, dòng tìm thấy lại thì được cập nhật, dòng mới thì được thêm,
  không dòng nào bị bỏ. Audit id của mọi dòng được đọc lại. `--first/--last` cũng gộp như vậy.
- **Task `milk-harvest` hằng ngày.** Harvest tìm frame của hub qua bảng captures, mà bảng này chỉ giữ mỗi dòng 7 ngày
  (từ 23/12/2026 hub không xoá ảnh; trước đó giữ 30 ngày). Một ngày cũ hơn 7 ngày chỉ còn lấy được các frame đã gán nhãn. Vòng chậm chỉ lấy frame khi
  mỗi chặng bắt đầu, có khi cách nhau tới 14 ngày, nên một task lấy frame mỗi ngày. Task được cài khi đưa vòng chậm
  lên HUYHOANG:
  - chạy dưới `SYSTEM`, lúc 12:30 hằng ngày, và chạy bù khi lỡ giờ (máy tắt lúc đó);
  - lệnh: `C:\Users\huyho\Datagent\.venv-ops\Scripts\python.exe -m training.store_view.harvest --camera CAM-S01-A
    --auto-range --out C:\Users\huyho\Datagent\store_frames --profile milk`;
  - output ghi nối vào một file log.
- **Không bao giờ hai harvest cùng lúc.** Hai harvest chạy cùng lúc sẽ ghi đè manifest của nhau. Mỗi harvest giữ khoá
  `store_frames\CAM-S01-A\.harvest.lock` suốt lần chạy, từ trước khi đọc manifest tới sau khi ghi xong. Harvest thứ
  hai chờ tối đa 60 phút (`--lock-wait-min`), rồi dừng với lỗi "another harvest holds …". Khoá tự mở khi tiến trình
  giữ nó kết thúc, kể cả khi bị kill.

**Chấm lại mù (`rejudge`):** với frame dạy (TRN) và frame so sánh (CMP) cũ, câu trả lời Right không mang `blind`
trên box Slide chỉ được che xám. Công cụ này mở lại các frame đó để người chấm mù:

```
C:\Users\huyho\Datagent\.venv-ops\Scripts\python.exe -m training.store_view.rejudge --camera CAM-S01-A `
    --config training\store_view\cameras\CAM-S01-A.json --profile milk
```

- Không có `--apply` thì lệnh chỉ in danh sách và không ghi gì. Mỗi frame có giờ chụp, các câu trả lời sẽ bị bỏ (kèm
  SKU gợi ý trên box) và số câu trả lời giữ lại.
- Chỉ chạy với `--apply` khi hoang đã OK danh sách đó. Mỗi frame được đặt về `pending`; câu trả lời cũ được giữ ở
  `verdicts_before_blind_json`.

## Chạy nền

Theo quy tắc dùng máy chung (job dài hơn 30 phút thì ghi vào `RESOURCES.md`), chạy bằng
systemd của user, có giới hạn RAM và nice 10 như các job P05, P06. File mẫu:
[milk-worker.service](milk-worker.service).

## Tiết kiệm băng thông

Hai chiều dữ liệu tốn tiền:
- **Video từ hub về máy chạy worker:** AWS tính phí ra internet. 100 GB đầu mỗi tháng miễn phí, sau đó $0,12/GB.
  Luồng 2560×1440 khoảng 2,5–3,2 GB mỗi giờ.
- **Ảnh kết quả gửi lên hub qua CloudFront:** $0,06/GB, khoảng 1,6–3,8 GB mỗi giờ.

`MILK_MAX_FPS` và `MILK_PUBLISH_FPS` giới hạn số khung đếm và số lần gửi về dashboard mỗi giây.

### Đếm theo nhịp

Website chỉ cần một lần đếm chính thức mỗi giờ, nên không cần đọc luồng liên tục:

```
MILK_SAMPLE_EVERY_S=300   # cứ 300 giây mở một lượt, ở các mốc 12:00, 12:05, ...
MILK_SAMPLE_FOR_S=30      # mỗi lượt đọc luồng 30 giây rồi ngắt
```

- **Ngoài lượt:**
  - Worker không mở luồng, nên MediaMTX trên hub cũng thôi kéo camera.
  - Hai chiều dữ liệu trên giảm khoảng 90%.
  - Worker vẫn gửi trạng thái mỗi 2 giây, kèm thông tin lượt đang mở hay không và lượt trước đếm được bao nhiêu
    khung.
- **Dashboard hub** dựa vào thông tin đó để hiện:
  - Xanh "Đếm theo nhịp · lượt kế tiếp HH:MM": giữa hai lượt, lượt trước ổn.
  - Xanh "Đang mở lượt đếm…": vài giây đầu lượt, lúc đang nối luồng.
  - **Đỏ** "Lượt đếm đang mở nhưng không nhận được luồng": camera hoặc hub có lỗi.
  - **Đỏ** "Lượt trước không nhận được khung nào": cả lượt trước không có khung nào.
- **Trong lượt:**
  - Bộ làm mượt bắt đầu lại từ đầu.
  - `MILK_SMOOTH_WINDOW − 1` khung đầu của lượt không được lưu. Từ khung đó trở đi lưu như bình thường, nên mỗi lượt
    lưu khoảng 3–4 lần. Bản ghi luôn giữ số đếm thô của từng khung.
- **Sinh lại `worker.env`:** dùng `infra/worker-env.ps1`. Script ghi đủ mọi khoá, kể cả hai biến đếm theo nhịp
  (mặc định 300/30) và chứng chỉ hub. Trong script có sẵn ví dụ cho HUYHOANG.
- **Cần dashboard live** (ví dụ ngày demo): đặt `MILK_SAMPLE_EVERY_S=0` rồi khởi động lại worker. Bỏ trống thì cũng
  là đếm liên tục.

### Kiểm thấy tủ

Tiệm cất tủ kính vào ban đêm (khoảng 20:40). Khung lúc đó không có tủ, và đếm ra 0 lon sẽ bị hiểu là hết hàng. Worker
so vùng tủ của mỗi khung với các mẫu nó tự học, rồi ghi `display_score` và `display_visible` vào từng bản ghi để
backend không tính khung "không thấy tủ" là 0.

```
MILK_DISPLAY_ZONE=0.336,0.083,0.242,0.361                           # x,y,w,h theo tỉ lệ khung, như MILK_ROI
MILK_DISPLAY_MIN=0.6                                                # dưới mức này thì coi là không thấy tủ
MILK_DISPLAY_REFS=C:/Users/huyho/Datagent/display_refs_CAM-S01-A.npz  # nơi giữ các mẫu đã học, để khởi động lại không mất
```

- **Giá trị cho CAM-S01-A:** `MILK_DISPLAY_ZONE` và `MILK_DISPLAY_REFS` như trên. `MILK_DISPLAY_MIN` để mặc định 0,6.
- **Không đặt `MILK_DISPLAY_ZONE`:** worker chạy như trước và ghi `display_score = null`, `display_visible = true`.
- **Mẫu:**
  - Khung có ít nhất 3 hộp độ tin cậy từ 0,8 trở lên, tâm nằm trong vùng tủ, thì thành một mẫu.
  - Tối đa một mẫu mỗi 10 phút, giữ 50 mẫu mới nhất.
  - Chưa có mẫu nào thì `display_score = null` và coi là thấy tủ.
- **Điểm:** độ giống với mẫu giống nhất, từ 0 đến 1, làm tròn 3 chữ số.
  - Vùng tủ được thu nhỏ còn rộng 192 px rồi chia 4 phần (2 × 2). Mỗi phần được so về màu (histogram
    hue × saturation, sau khi cân bằng trắng kiểu gray-world) và về hình (histogram hướng cạnh).
  - Điểm là trung bình của màu và hình. Một mình màu, hay một mình hình, chỉ được tối đa 0,5, nên phải giống cả hai
    mới đạt 0,6.
  - Vì sao không chỉ so màu: tối 23/11, sau khi cất tủ, chỗ đó còn giỏ trái cây, bánh kẹo và gói snack đỏ. So màu cả
    vùng cho các khung đó 0,53–0,73, cao hơn chính tủ lúc 08:45 sáng 24/11 (0,69, vì tủ đặt lệch). Cách mới, trên
    chuỗi thật 23–24/11: có tủ từ 0,72 trở lên, tủ đã cất từ 0,51 trở xuống.
- **File mẫu cũ:** file của bản chỉ so màu, hoặc file hỏng, bị bỏ qua. Worker bắt đầu với 0 mẫu và học lại.

### Lon model bỏ sót (SAM 3)

Model đang chạy sót lon bị che một phần. Khi release đang chạy có `MILK_SLIDE_FINDER=sam3`, worker mở thêm một tiến trình
SAM 3 và hỏi nó về vùng tủ của mỗi capture được lưu. Kết quả nằm ở trường `extra_cans` của capture, không có vị, và không
đổi số nào khác. Thiết kế: `docs/superpowers/specs/2026-12-22-sam3-count-design.md`.

```
MILK_SAM3_ROOT=C:/Users/huyho/Datagent   # worker.env: thư mục chứa .venv-sam3 và _sam3\sam3 (trọng số)
MILK_DISPLAY_ZONE=...                    # phải có: lon ngoài vùng tủ không phải hàng của ta
```

- **Đếm gì:** hộp SAM 3 có điểm từ 0,6, tâm trong vùng tủ, không trùng hộp nào của release. Chỉ hỏi khi release gọi tên
  được từ 3 sản phẩm trong vùng tủ.
- **`extra_cans`:** `{"units": 4, "boxes": [[x, y, w, h, điểm], ...], "ms": 190}`. Không có số thì `units` là `null` và `why`
  nói lí do: `loading`, `no answer` (quá 3 giây), `stopped` (chờ khởi động lại, nhiều nhất 10 phút một lần), `error`,
  `not set up: ...`. Ít hơn 3 sản phẩm thì `units` là 0 và `why` là `few cans`.
- **SAM 3 hỏng:** worker vẫn đếm như thường. Backend giữ số lon thêm cũ tối đa 30 phút rồi bỏ. Log có dòng bắt đầu bằng `SAM 3`; chữ của chính nó có `sam3:` ở đầu.
- **Bản ứng viên** không chạy SAM 3, dù có đặt biến. Đặt sai giá trị thì bản ứng viên dừng.
