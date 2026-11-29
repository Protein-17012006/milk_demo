# Lon sót "không thấy vị" (B1), và lon bị che vẫn là lon sót (B2)

Ngày 29/11/2026. hoang duyệt B1 và luật B2 ("B1 + lon che: vẫn đánh dấu"), và chọn cách đếm "Đếm riêng". Đây là một
thay đổi nhỏ, nằm trong lần deploy gộp của nhánh `feat/deploy-bundle-20261129`.

## Vì sao

Khi đánh dấu một lon model bỏ sót, người chấm bắt buộc phải chọn vị (`validate_labels` đòi một tên trong danh mục).
Lon Slide ở tầng dưới hay trong thùng giấy thường chỉ lộ nắp, nên người chấm phải đoán. Ngày 28/11, 7 trên 47 cặp
điểm sót cùng chỗ, ở hai frame cách nhau dưới 30 phút, mang hai tên khác nhau. Lần đoán đi vào số theo vị trên trang
Model, vào kết luận chạy song song và vào độ khớp của người chấm. Về sau nó còn đi vào dữ liệu train (phần 4).

## Mục tiêu

- Người chấm chọn được "Slide — không thấy vị" cho một lon sót khi không đọc được vị.
- Một lon như vậy không được ghi công hay bị tính lỗi cho vị nào. Nó được đếm riêng (lựa chọn của hoang).
- Lon bị che (dưới túi kẹo, sau hộp nhựa trong, sau lưới) vẫn được đánh dấu là lon sót, vì nó thật sự có trên kệ (luật
  B2 của hoang). Câu hướng dẫn trong màn chấm nói rõ điều này.

Không làm:
- Không đổi gì với ô model đã vẽ. Ô Slide đã được blind labels giấu tên sẵn.
- Không sửa các điểm sót cũ.
- TH chỉ có một sản phẩm nên không có lựa chọn này.

Phải tránh:
- Một lon "không thấy vị" lọt vào số của một vị.
- Một dòng "sản phẩm" mới hiện ra ở danh mục, Dashboard hay kế hoạch kệ.

## Cách làm (đã chọn)

Có ba cách đã cân nhắc:
1. **Điểm sót không có vị, kèm nhóm** (cách được chọn).
2. **Một sản phẩm giả "Slide (mọi vị)".** Bị loại, vì mọi số theo SKU sẽ coi nó là SKU, ngược với "Đếm riêng".
3. **Vẫn bắt chọn vị, gắn thêm cờ "không chắc".** Bị loại, vì lần đoán vẫn lọt vào mọi chỗ quên đọc cờ.

Dạng lưu: `{"sku_id": null, "look_alikes": ["cheese145", "original145", "sourcream150", "hot160"], "x": …, "y": …}`.
`look_alikes` là nhóm sản phẩm giống nhau mà `blind_labels.look_alike_groups` tính từ SKU Master (cùng brand và
category, còn bán, chưa gộp). Nó giữ đúng thứ tự tên sản phẩm của nhóm lúc lưu.

## Từng chỗ đọc điểm sót

| Chỗ | Điểm có vị | Điểm "không thấy vị" |
|---|---|---|
| `validate_labels` | tên phải có trong danh mục | `look_alikes` phải là một nhóm hiện có, từ 2 sản phẩm trở lên |
| API lưu (`PUT /model/audits/{id}`) | `{sku_id, x, y}` | `{sku_id: null, look_alikes, x, y}` |
| API trả về một frame | như cũ | thêm `missed_groups`: mỗi nhóm có `look_alikes` và tên hiện cho người chấm |
| KPI Datagent theo vị, bảng có/không có hàng (`_truth_counts`, `comparison_rows`) | như cũ | bỏ qua |
| Bảng theo sản phẩm (`_per_sku`) | `missed_units` của vị đó | bỏ qua; tóm tắt có thêm số đếm riêng theo nhóm |
| Bảng nhầm lẫn (`MISSED|<vị>`) | như cũ | bỏ qua |
| Kết luận chạy song song (`compare.tally`) | đơn vị không bản nào đúng | là bằng chứng cho khung, không vào `per_sku` |
| Độ khớp người chấm (`label_agreement`) | khớp khi cùng vị, cách ≤ 40 px | khớp khi cách ≤ 40 px và vị kia thuộc cùng nhóm, có tên hay không cũng được |
| Code train (`auto_label_review`, `auto_label_run`) | chỉ đọc x, y | không đổi |
| Trang Model | như cũ | dưới bảng Per SKU, mỗi nhóm một dòng: "Slide — flavour not visible: 3 missed units, left out of the per-SKU numbers." |
| Màn chấm | chọn vị | thêm lựa chọn "<brand> — flavour not visible" cho mỗi nhóm; chấm cam có dấu "?" |

## Để người làm tự quyết (đã quyết, hoang sửa được)

- Tên hiện của nhóm lấy từ `brand` của SKU Master: "Slide — flavour not visible". Màn chấm và trang Model đều bằng tiếng Anh.
- Độ khớp: một lon "không thấy vị" của người chấm khớp với lon có tên của đáp án ở cùng chỗ, nếu tên đó thuộc nhóm, và
  ngược lại. Lý do: cả hai đều thấy có một lon ở đó; vị thì một bên không thể đọc được.
- Câu hướng dẫn B2 trong màn chấm: "A can that is covered (under a bag, behind a tub or a net) is still on the shelf:
  mark it too. Only its lid shows? Pick '<brand> — flavour not visible'."
