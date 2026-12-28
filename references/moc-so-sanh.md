# Mốc so sánh

Số đo của hai đêm thật, để biết đêm mới khá hơn hay kém hơn ở điểm nào. **Chỉ để so, không phải để chép tham số**: cỡ đĩa, seeing, góc nắng và vị trí điện thoại mỗi đêm một khác. Nếu người dùng có đêm cũ của chính họ (trong `cua-toi.md` hoặc thư mục làm việc cũ) thì so với đêm đó có ích hơn.

Cả hai đêm quay bằng Galaxy Note 20 5G gí vào thị kính, app camera gốc, 4K60 H.264 8-bit, kính không bám sao, keyframe mỗi giây.

- **Đêm A:** trăng tàn, góc pha 36,5 độ, cao 38-45 độ, tháng 12.
- **Đêm B:** trăng đang lên, góc pha 62 độ, tháng 2. Cỡ đĩa lớn hơn nhưng clip ngắn và ít phút hơn.

| Đại lượng | Đêm A | Đêm B | Lệnh |
|---|---|---|---|
| Dữ liệu dùng được | 14 clip, 1448 giây | 30 clip, 402 giây | probe |
| Đường kính đĩa | 1162 px, 54% chiều cao khung | 1326 px, 61% | geometry |
| Điểm sáng nhất | 85% thang đo, không cháy | 75% | probe |
| Sai số hình học | 0,85 px (1,49 nếu bỏ qua méo) | 0,76 px (1,78) | geometry |
| Sai số hiệu chuẩn sáng | 1,0% | 2,0% (máy đổi phơi sáng và cân bằng trắng giữa các clip) | calibrate |
| Độ sáng mặt đất so với bản đồ Mặt Trăng | lệch 4% | lệch 4% | calibrate |
| 3% giây nét nhất so với trung vị | nét gấp 1,42 lần | nét gấp 1,56 lần | calibrate |
| Frame bị loại khi stack | 0,2% | 5,0% | stack |
| Vòng sáng giả ở rìa | gấp 1,6-1,9 lần, góc nặng nhất 3,3 | 1,00-1,07 lần, góc nặng nhất 1,3 | merge |
| Vùng nét của ống kính trong khung | từ 1812 px trở lên, trùm cả đĩa | rộng 878 px, nhỏ hơn đĩa | lens |
| Độ nét còn lại ở chi tiết cỡ 8 px, theo hướng kém nhất | 0,85-1,04 ở mọi phía | trên 0,30; dưới 0,59; phải 0,87 | lens |
| Độ mờ của stack (f0) | 0,288 chu kỳ/px | 0,266 chu kỳ/px | sharpen |
| Đích làm nét (ft) | 0,56 chu kỳ/px | 0,45 chu kỳ/px | sharpen |
| Nhiễu còn lại | 0,37 / 255 | 0,53 / 255 | render |
| Vọt quá cạnh | 12 / 255 | 12 / 255 | render |
| Viền kép | 1,3% | 0,7% | render |
| Vòng mờ quanh hố nhỏ | 1,1% độ sáng của hố | 1,0% độ sáng của hố | render |
| Vạch đen sát mép bóng | 1,9% | 2,5% | render |
| Làm nét ở rìa so với trong đĩa | 1,04 lần | 1,26 lần | render |
| Chi tiết thật nhỏ nhất | 4,8 / 4,5 / 4,0 km (10/50/90% số ô), là cận trên; so hai nhóm clip khác nhau thì 5-6 km | 5,2 / 4,5 / 3,5 km | check --resolution |
| Sai số màu cỡ lớn | ±0,0039, tín hiệu ±0,021 | ±0,014: không đủ để làm mineral | chroma |
| Tâm vùng sáng so với tâm khung | lệch 361 px | lệch 373 px | capture |
| Độ nét theo chỗ Mặt Trăng đi qua | cả đĩa 0,85, terminator 0,80 | cả đĩa 0,86, terminator 0,82 | capture |
| Thời gian được thấy nét | trong đĩa 82%, rìa sáng 94% | trong đĩa 78%, rìa sáng 37% | capture |
| Trôi | 8,0 px/s | 9,3 px/s | capture |
| Clip kém nhất so với clip tốt nhất | 0,78 | 0,69 | capture |

Số đo bằng bản 1.3.0. f0, ft, viền kép và nhiễu không so được với số của bản 1.2 trở về trước, vì cách đo độ mờ đã đổi.

Thời gian chạy đêm A trên máy 14 luồng CPU, 31 GB RAM: probe 7 giây, geometry 1 phút, calibrate 2 phút, stack 9 phút, merge 16 giây, lens 20 giây, sharpen 20 giây, chroma 35 giây, mỗi lần render 10 giây.

Rìa đêm B mềm hơn hẳn đêm A, và đó là do nguồn: vùng nét của ống kính đêm đó chỉ rộng bằng hai phần ba đĩa, nên phần trên và phần dưới của Mặt Trăng chưa lần nào nằm trọn trong đó. Cùng một điện thoại mà vùng nét hai đêm khác nhau hơn hai lần, nên nhiều khả năng là do cách gá máy, khoảng cách tới thị kính hoặc lấy nét (chưa kiểm được cái nào).

Đáng chú ý: đêm B chỉ có 6,7 phút nhưng chi tiết nhỏ nhất tính theo km ngang đêm A 24 phút, vì đĩa lớn hơn trong khung. Phóng to bằng quang học đáng hơn quay thêm phút.

## Clip của máy khác

Mỗi máy một clip công khai tìm trên mạng, chạy với tham số mặc định của bản 1.4. Dùng để biết một clip đơn lẻ từ loại máy đó ra được tới đâu; đêm A và B nhiều dữ liệu hơn hẳn nên đừng so ngang.

| Đại lượng | Canon 550D | Canon 7D, kính 2500 mm | iPhone 5s gí thị kính | Sony Handycam |
|---|---|---|---|---|
| File | AVI 720p, phim đã dựng | MPEG-2 1080p, đã nén lại | MOV 1080p | MPEG-2 576 dòng, quét xen kẽ |
| Dùng được | 34 trong 44 giây: cuối phim là ảnh tĩnh kèm chữ | 41 trong 45 giây | 20 trong 102 giây: máy tự tăng sáng tới cháy | 160 trong 218 giây: Mặt Trăng trôi khỏi khung |
| Đường kính đĩa | 659 px, 92% chiều cao khung | 1984 px, 184% | 940 px, 87% | 479 px, 83% |
| Keyframe căn được | 43 trong 43 | 52 trong 52 | 24 trong 24 | 200 trong 201 |
| Sai số hiệu chuẩn sáng | 2,9% (XEM LẠI) | 0,6% | 1,3% | 0,9% |
| Đích làm nét (ft) | 0,41 chu kỳ/px | 0,31 | 0,27 | 0,27 |
| Nhiễu còn lại | 1,1 / 255 (XEM LẠI) | 0,54 | 0,65 (XEM LẠI: chỉ có 20 giây) | 0,28 |
| Làm nét ở rìa so với trong đĩa | 1,00 lần | 1,29 lần; 46% rìa chỉ còn nhiễu | 0,98 lần; 57% rìa chỉ còn nhiễu | 1,13 lần |
| Mục chưa đạt | nhiễu, hạt cỡ vệt giun, vạch đen sát mép bóng 10,5% (phim đã bị làm nét sẵn); vòng tròn người dựng phim vẽ cạnh đĩa vẫn còn trong ảnh | không có; 16% phần có nắng không được quay, để đen | nhiễu | không có |
| Đo được độ nhòe của ống kính | không, đĩa đứng yên trong khung | không, quá ít dữ liệu | có: vùng nét chỉ rộng 389 px, đĩa 940 px | không, đĩa quá nhỏ |

Sai số màu cỡ lớn: ba clip đầu từ ±0,04 trở lên, không đủ tin để làm mineral; Handycam ±0,007, ở mức phải xem kỹ, nhờ Mặt Trăng trôi hết chiều ngang khung trong lúc quay.
