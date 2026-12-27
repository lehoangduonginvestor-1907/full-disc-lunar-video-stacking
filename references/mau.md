# Màu: cách làm và cách kiểm tra

## Hai bản màu

**Natural** là ảnh chính. Màu thật của mặt đất tăng 1,3 lần, trung tính hơi ấm.

**Mineral** là ảnh phụ. Biển nhiều titan ngả xanh, đất giàu sắt và lâu đời ngả nâu. Công thức nằm trong `render.py`; chỉ tăng bão hòa 6 lần mà không bù góc nắng thì ra màu nhạt và loang.

**Mono** khi dữ liệu màu không tin được hoặc người dùng thích đơn sắc.

## Vì sao phải kiểm tra độ tin của màu

Ống kính và điện thoại tạo ám màu theo vị trí trong khung. Muốn tách nó khỏi màu mặt đất, cùng một điểm trên Mặt Trăng phải được quay ở nhiều chỗ khác nhau. Đã thử lấy bớt clip của đêm A rồi so bản đồ màu với bản dùng đủ 14 clip (tín hiệu khoáng vật cỡ ±0,021):

| Số clip | Số lần thử | Sai số màu cỡ lớn |
|---|---|---|
| 1 | 14 | 0,005 tới 0,032 |
| 2 | 4 | 0,012 tới 0,017 |
| 3 | 4 | 0,003 tới 0,009 |
| 5 | 3 | 0,002 tới 0,010 |
| 8 | 2 | 0,004 |

`chroma.py` ước lượng sai số này từ số clip và quãng đường Mặt Trăng đi trong khung **ở mỗi clip** (đúng trong khoảng 1,6 lần). Nhiều clip ngắn không thay được vài clip dài: đêm B có 30 clip nhưng mỗi clip Mặt Trăng chỉ dịch ±0,05 bán kính, sai số ra ±0,014, không đủ để làm mineral. Trên 0,011 thì đừng làm mineral, kể cả khi người dùng muốn: nói rõ lý do và đưa bản natural. Ví dụ thật: clip 1080p quay một mình cho ra Tycho xanh và biển Tĩnh Lặng nâu, ngược hẳn sự thật.

## Kiểm tra nhanh bản mineral có đúng địa chất không

Khi vùng đó có nắng (cao trên khoảng 15 độ):

- Biển Tĩnh Lặng (Tranquillitatis) phải xanh rõ hơn biển Trong Sáng (Serenitatis) bên cạnh.
- Cao nguyên nam phải nâu nhạt đều.
- Tycho và tia của nó xanh trắng nhạt.
- Cao nguyên Aristarchus nâu, hố Aristarchus sáng trắng.

Sai một trong các điểm này thì nghi ám màu của máy trước, đừng vội tăng giảm độ đậm.

## Chỉnh độ đậm

Tín hiệu màu lớn hơn nhiễu khoảng 5 lần, nên độ đậm là chuyện gu. Hệ số `--sat` nhân với công thức có sẵn. Đo trên đêm A (độ rộng màu là độ lệch chuẩn của ln(R/B)):

| Bản | Độ rộng màu | Pixel sát trắng (> 250) | Nhìn thấy gì |
|---|---|---|---|
| `--sat 1` (mặc định) | 0,13 | 0,00% | dịu, cao nguyên nâu nhạt |
| `--sat 2` | 0,22 | 0,00% | rõ màu, cao nguyên ngả cam |
| `--sat 3` | 0,29 | 0,01% | kiểu mineral đậm hay thấy trên mạng; phóng 250% vẫn mịn, nhưng dải sát rìa nhạt màu hơn bên trong |
| Tăng bão hòa bằng phần mềm chỉnh ảnh trên ảnh đã xuất | 0,37 | 0,6 tới 9% | đậm nhất, nhưng cháy nhẹ vùng Tycho và rìa |

Khi người dùng xin mineral mà không nói độ đậm thì giao bản mặc định, và nói thêm một câu là có thể làm đậm hơn bằng `--sat`.

Muốn đậm thì tăng `--sat` khi dựng ảnh, đừng tăng độ bão hòa trên ảnh đã xuất: `render.py` biết chừa chỗ cho vùng sáng, còn phần mềm chỉnh ảnh thì không. Luôn xuất ra tên mới, giữ bản cũ để so.
