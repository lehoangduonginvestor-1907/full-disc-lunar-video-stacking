---
name: moon-video-stacking
description: Biến các clip quay Mặt Trăng qua kính thiên văn (điện thoại gí thị kính, máy ảnh DSLR/mirrorless, camera khác) thành một ảnh nét và sạch - chọn những giây nét nhất, căn, stack, làm nét, ra bản màu tự nhiên, mineral moon hoặc đơn sắc, tự kiểm tra lỗi - và chỉ cách quay (máy, định dạng, số phút, phơi sáng). Dùng skill này mỗi khi người dùng có video Mặt Trăng cần xử lý, hỏi nên quay Mặt Trăng thế nào, nhắc tới stack trăng, lucky imaging, mineral moon, drizzle, hoặc PIPP, AutoStakkert, WaveSharp, RegiStax cho Mặt Trăng, hỏi vì sao ảnh trăng bị mờ, viền, vệt giun hay sai màu, hoặc muốn so clip đêm nay với đêm trước, kể cả khi họ chỉ nói "xử lý đống video trăng này đi". Use for any request to film, stack, sharpen or colour-process Moon videos (lunar lucky imaging with a phone or camera on a telescope). Không dùng cho ảnh bầu trời sâu hoặc hành tinh.
license: MIT
metadata:
  version: "1.5.0"
  author: "Lê Hoàng Dương + Claude Opus 5.6"
---

# Stack video Mặt Trăng

Skill này gồm một cuốn sổ tay (file này và `references/`) và một hộp đồ nghề (`scripts/`). Hộp đồ nghề lo phần tính toán nặng. Việc của bạn là đo dữ liệu mới, quyết định bước nào cần hay không, nhìn ảnh bằng mắt, và nói thật kết quả. Mọi thứ chạy trên máy người dùng, không gửi gì ra mạng.

Tài liệu và chữ in ra của công cụ là tiếng Việt. Trả lời bằng ngôn ngữ của người dùng, dịch lại khi cần. (Docs and tool output are in Vietnamese; answer in the user's own language.)

Nếu có file `references/cua-toi.md` thì đọc nó trước: đó là ghi chú về đồ nghề, gu ảnh và các đêm cũ của chính người dùng này.

## Bốn nguyên tắc

1. **Đo trước, quyết sau.** Các công cụ tự suy ra tham số từ dữ liệu. Con số của các đêm mẫu trong `references/` chỉ là mốc để so sánh; chép chúng sang đêm khác là cách nhanh nhất để làm hỏng ảnh, vì cỡ đĩa, seeing, góc nắng và vị trí điện thoại đều đã khác.
2. **Chỉ dùng xử lý tín hiệu thật.** Không dùng AI phóng to hay vẽ thêm chi tiết. Mọi chi tiết trong ảnh cuối phải có trong dữ liệu.
3. **Không tin một bản render chỉ vì bảng số toàn "đạt".** Viền kép, vệt giun, vòng mờ quanh hố nhỏ, chỏm sọc ở rìa cục bộ hay cặp màu giả chỉ lộ khi nhìn bằng mắt. Phải mở **cả ảnh toàn đĩa** lẫn hai tờ `_check100.png` (có ô toàn đĩa 360° kéo sáng nền/rìa) và `_check250.png`.
4. **Không ghi đè.** Mỗi đêm một thư mục làm việc mới, mỗi lần thử một tên file mới. Clip gốc chỉ đọc.

## Khi người dùng chưa quay, hoặc hỏi nên quay thế nào

Đọc `references/cach-quay.md` rồi trả lời theo đồ họ đang có. Ngắn nhất là: quay 4K, tắt HDR, không zoom số, đĩa chiếm 60 tới 85% chiều cao khung, không để cháy sáng, lấy nét lại trước mỗi clip, gom 8 tới 10 phút chia làm từ 3 clip (tối thiểu 2 phút). Muốn bản mineral thì từ 5 clip dài 1 tới 3 phút, trong lúc quay để Mặt Trăng trôi ngang khung.

## Bắt đầu

Người dùng thường chỉ nói muốn ảnh ra sao. Nếu họ không nói gì thêm, mặc định là: bản natural làm ảnh chính, bản mineral nếu màu đủ tin, TIFF 16-bit không nén kèm PNG, và một file ghi chép ngắn. Đừng hỏi lại những thứ này.

Cần Python 3.9 trở lên có `av`, `opencv-python`, `numpy`, `pillow`; kiểm tra bằng `python S/moonlib.py`. Thiếu thì hỏi người dùng trước khi cài. Đặt thư mục làm việc `W` ở ổ còn ít nhất 10 GB, tốt nhất ngay trong thư mục của đêm đó (ví dụ `<đêm đó>/Processing/work`, ảnh ra ở `<đêm đó>/Processing/final`). Bước stack cần khoảng 1 GB RAM cho mỗi tiến trình và tự giảm số tiến trình khi máy ít RAM.

Trong các lệnh dưới, `S` là thư mục `scripts` của skill này; nhớ đặt đường dẫn trong ngoặc kép vì tên thư mục của người dùng có dấu cách. Trên macOS và Linux lệnh có thể là `python3`. Thêm `-h` vào lệnh nào để xem đủ tùy chọn.

## Quy trình mặc định

| Bước | Lệnh | Phải xem gì trước khi đi tiếp |
|---|---|---|
| 1. Khám clip | `python S/probe.py <thư mục clip> --work W` | Bảng clip và `probe.png`: clip bị loại có đúng là clip hỏng không? Clip chỉ tốt một phần thì công cụ tự lấy các giây tốt và in ra "chỉ dùng giây ...", kèm lý do bỏ phần còn lại. Bảng "CHẤM CÁCH QUAY": có mục THIẾU thì báo người dùng ngay, đừng đợi tới cuối |
| 2. Hình học | `python S/geometry.py --work W` | `geometry.png`: bắc ở trên, vòng tròn ôm khít rìa sáng, tên miệng hố nằm đúng chỗ |
| 3. Hiệu chuẩn | `python S/calibrate.py --work W` | "Đã căn n/m keyframe": n phải gần bằng m. Sai số ở dòng "Quang trắc" dưới 2%; clip nào nét, clip nào kém. Dòng "Mặt Trăng làm thước đo" cho biết đường cong sáng của máy đã được chỉnh theo bản đồ độ sáng của Mặt Trăng, nhờ vậy máy nào quay cũng ra tương phản như nhau |
| 4. Stack | `python S/stack.py --work W` | Chạy nền. Tỷ lệ frame bị loại vì căn không khớp dưới 10%. Loại vì mờ hơn hẳn các frame liền kề thì 5-15% là thường |
| 5. Trộn | `python S/merge.py --work W` | Phần thiếu dữ liệu dưới 1%; vòng sáng giả ở rìa cao gấp mấy lần |
| 5b. Đo ống kính | `python S/lens.py --work W` | `lens.png`: vạch đỏ là chỗ ống kính làm nhòe thành sọc. Vùng nét có rộng hơn đĩa không? Nhỏ hơn thì nói với người dùng, đó là lý do rìa mềm. In ra "CHƯA ĐO ĐƯỢC" cũng không sao, cứ đi tiếp |
| 6. Làm nét | `python S/sharpen.py --work W` | f0 và ft so với `references/moc-so-sanh.md`. Có `lens.npz` thì bước này tự gỡ phần nhòe theo hướng |
| 7. Màu | `python S/chroma.py --work W` | Dòng "Sai số màu cỡ lớn": có đủ để làm mineral không |
| 8. Dựng ảnh | `python S/render.py --work W --style natural --out <thư mục ra> --name <tên>` | Bảng kiểm tra và hai tờ crop (xem mục dưới) |
| 9. Cách quay | `python S/capture.py --work W` | Gợi ý cho lần sau |

Bước 5, 5b, 6 và bước 7 không phụ thuộc nhau, chạy song song được. Bước 8 chạy lại nhiều lần được vì chỉ mất chừng 10 giây. Muốn thử nhanh cả chuỗi trước khi chạy thật thì dùng `stack.py --limit 60`. Với 24 phút video 4K60, cả chuỗi mất khoảng 14 phút trên máy 14 luồng CPU, riêng stack 9 phút (khoảng 23 giây cho mỗi phút video).

Không phải lần nào cũng cần cả chuỗi:

- Chỉ hỏi clip nào nét, đêm nay quay khá hơn chưa: bước 1-3 rồi bước 9.
- Chỉ muốn đổi màu, tương phản của ảnh đã làm: dùng lại `W` cũ, chỉ chạy bước 8 với tên mới.
- Có thêm clip cùng đêm: `W` mới, chạy lại từ bước 1 với tất cả clip.

Kiểu ảnh của bước 8: `natural`, `mineral`, `mono`, và hai ảnh trung gian `raw`, `sharp` khi người dùng muốn thấy từng giai đoạn.

## Khi dữ liệu khác bình thường

| Thấy gì | Làm gì |
|---|---|
| Hướng bắc báo "KHÔNG CHẮC", `calibrate.py` báo gần như không miệng hố nào khớp, hoặc tên miệng hố nằm sai chỗ | Nhìn `geometry.png`, lấy số độ "xoay" đã in ra, cộng trừ rồi chạy lại với `--north <độ>` (cộng 10 thì ảnh xoay 10 độ ngược chiều kim đồng hồ), thêm `--mirror -1` nếu ảnh lật gương |
| Lưỡi liềm, `geometry.py` báo hướng bắc "tính từ hướng nắng và giờ quay" | Hướng có thể lệch khoảng 5 độ, và công cụ không biết được ảnh có bị lật gương hay không. Hỏi người dùng có dùng gương chéo không, so vài miệng hố với bản đồ, sai thì `--north`, `--mirror -1` |
| `probe.py` in "chỉ dùng giây ..." | Bình thường: Mặt Trăng trôi khỏi khung, máy tự tăng sáng tới cháy, hoặc phim đã dựng có ảnh tĩnh chèn vào. Các bước sau chỉ đọc phần được giữ. Không đồng ý thì sửa `spans` của clip đó trong `project.json` (danh sách [từ, tới] tính bằng giây, `null` là cả clip) rồi chạy lại từ bước 2. Chữ hoặc hình vẽ đè lên chính Mặt Trăng thì công cụ không nhận ra: hãy xem `probe.png` và tự đặt `spans` |
| `probe.py` bỏ clip vì "cỡ đĩa đo được cứ thay đổi" | Mặt Trăng to hơn vòng nhìn của thị kính nên lúc nào cũng bị cắt mất một phần, hoặc clip đang phóng to thu nhỏ. Không cứu được bằng tham số: dặn người dùng lần sau dùng thị kính tiêu cự dài hơn, hoặc cắt lấy đoạn không zoom |
| Clip không có giờ quay (SER, AVI, file đã qua ứng dụng nhắn tin), hoặc `geometry.py` báo đồng hồ của máy sai | Công cụ đo góc pha, hướng bắc và độ lắc (bình động) ngay trong ảnh nên vẫn chạy tiếp được, hướng bắc thường lệch dưới 3 độ; in "KHÔNG CHẮC" thì phải nhìn `geometry.png`. Hỏi người dùng quay lúc nào, chạy lại `probe.py` với `--utc 2026-02-26T15:15` (giờ UTC, đè lên giờ trong file, sai một giờ không sao) |
| File máy ảnh ghi giờ địa phương như thể là UTC | Thường gặp ở DSLR, mirrorless. Lệch 7 tiếng làm góc pha sai 3-4 độ: ảnh vẫn tốt nhưng dải sát terminator tối đi một chút. Biết giờ đúng thì thêm `--utc` |
| Nguyệt thực | Bắt buộc có giờ quay đúng: không có thì bóng Trái Đất bị hiểu nhầm là phía đêm và bị xóa. Phần đang bị che chỉ còn rất tối, muốn thấy màu đỏ thì phải quay riêng clip phơi sáng dài hơn |
| Quang trắc trên 2% | Chạy lại `calibrate.py --tone none` rồi giữ bản có sai số nhỏ hơn. Điện thoại bị dịch giữa các clip: công cụ tự tách riêng từng clip và báo; nếu vẫn trên 4% thì bỏ clip lạ (đổi `use` thành `false` trong `project.json`) rồi chạy lại từ bước 2 |
| `calibrate.py` báo hơn 30% keyframe căn không khớp, hoặc gần như không keyframe nào khớp | Clip quá mờ, rung quá mạnh, hoặc lẫn clip của buổi khác. Xem `probe.png` và `calibrate.png`, bỏ clip lạ (đổi `use` thành `false` trong `project.json`) rồi chạy lại từ bước 2. Đừng làm tiếp: ảnh vẫn ra, nhưng nhòe đôi |
| Bảng kiểm báo "hình đĩa" XEM LẠI hoặc HỎNG | Các khung khớp nhau nhưng khớp vào một ảnh mốc bị kéo méo hoặc lệch chỗ, nên đĩa ra không tròn, có khi kèm một cung mờ ngoài rìa. Xem `calibrate.png` và `geometry.png`; bỏ clip rung hoặc bị chạm tay nhiều nhất rồi chạy lại từ bước 2. Trăng sát chân trời thì đĩa dẹt thật, vài phần trăm là do khí quyển |
| `calibrate.py` báo máy tự đổi phơi sáng | Công cụ đã đo và bù độ sáng cho từng frame. Cứ làm tiếp, rồi nhìn ảnh ra xem hai đầu đĩa có sáng tối vô lý không; nhắc người dùng lần sau khóa phơi sáng |
| `calibrate.py` báo mây làm các phía của đĩa sáng lệch nhau | Mây mỏng trôi qua: công cụ đã bù riêng từng vùng của từng frame, và tự lấy ít hơn ở những giây bị che. Sai số quang trắc còn dưới 3% là dùng được. Nói với người dùng là đêm có mây nên ảnh nhiễu hơn đêm trong |
| `probe.py` báo "NỀN TRỜI KHÔNG ĐEN" (ban ngày, chạng vạng) | Công cụ tự trừ nền trời, kể cả khi trời sáng lên hay tối đi trong lúc quay. Ảnh ra không màu, vùng gần terminator kém hơn ban đêm. Nếu đó là file quay kiểu Log thì chạy lại `probe.py` với `--log` |
| Muốn giữ ánh đất (phía đêm hơi sáng) của trăng lưỡi liềm | `render.py --veil 0`. Mặc định công cụ trừ lớp sáng phía đêm vì không phân biệt được ánh đất với ánh tán xạ trong kính |
| Chỉ 1-2 clip | Vẫn ra ảnh natural và mono tốt, chỉ là sáng tối giữa hai đầu đĩa có thể lệch nhẹ (1 clip: tới 30, 2 clip: tới 15 trên thang 255). Mineral dễ sai màu: chỉ làm khi `chroma.py` nói đủ tin |
| ft dưới 0,40 | Seeing kém, lệch nét hoặc ít frame. Nói thẳng với người dùng; tăng độ nét không bù được |
| Vòng sáng giả ở rìa gần 1,0 | Bình thường, không phải lỗi: hai đêm thật của cùng một điện thoại cho 1,6-1,9 và 1,0-1,07. Công cụ tự theo số đo |
| Nhiều clip vài giây | Ảnh natural và mono vẫn tốt. Màu không đủ tin để làm mineral vì trong mỗi clip Mặt Trăng gần như đứng yên: nói với người dùng lần sau quay clip dài 1 tới 3 phút |
| Đĩa lớn hơn khung hình | Các clip gộp lại phủ kín đĩa thì công cụ ghép ra cả đĩa. Chỗ không clip nào quay tới sẽ để đen, mép mờ dần, bước 5 in ra bao nhiêu phần trăm; bảng kiểm tra tự bỏ qua phần đó. Nói với người dùng là ảnh không trọn đĩa và cần quay thêm chỗ nào. Xem kỹ tên miệng hố trong `geometry.png`, lệch thì chỉnh bằng `--north` |
| File máy ảnh DSLR, mirrorless | MP4, MOV, MTS 8 hay 10-bit, dải sáng hẹp hay đầy đủ, quét liên tục hay xen kẽ đều đọc được. Mới chạy trên clip thật của hai máy Canon (bản đã dựng hoặc nén lại) và nhiều file giả lập, nên vẫn so màu và sáng tối của ảnh ra với khung video gốc. Quay kiểu Log thì thêm `--log` ở bước 1, ảnh ra không màu. Video RAW chưa hỗ trợ: nhờ họ xuất ra ProRes 422 hoặc H.264, giữ nguyên khung |
| File SER, AVI của camera thiên văn | Đọc được đơn sắc, Bayer và RGB, 8 tới 16-bit. Không có giờ trong file thì thêm `--utc`. `calibrate.py` tự đo file là tuyến tính hay đã có gamma và in ra; thấy ảnh quá gắt hoặc quá bệt thì ép bằng `--tone linear` hoặc `--tone phone` rồi giữ bản hợp với khung gốc hơn. Camera đơn sắc thì bước 7 tự bỏ qua, xuất `--style mono` |
| Video HDR (`probe.py` ghi HLG hoặc PQ) | Đọc được, công cụ tự đổi đường cong sáng và gam màu. Mới thử bằng clip giả lập, nên nhìn kỹ `geometry.png` và so màu, sáng tối của ảnh ra với khung video gốc; lần sau tắt HDR |
| Video đã qua PIPP hoặc đã căn giữa | Hỏi xin clip gốc: căn giữa làm mất vị trí trong khung, nên không đo được méo, tối góc và ám màu. Không có thì vẫn chạy được, sai số quang trắc sẽ cao |
| Clip chỉ có vài keyframe, hoặc cả clip một keyframe (file xuất lại từ phần mềm, tải từ mạng) | Đọc được, công cụ giải mã hết nên chậm hơn vài lần. Nếu đó là bản nén lại thì hỏi xin file gốc |
| Đĩa gần như đứng yên trong khung (kính bám sao) | Không đo được tối góc từ clip: nhẹ thì coi như không có, mạnh (mép đĩa tối đi trên 20%) thì công cụ lấy từ chỗ chênh so với bản đồ độ sáng của Mặt Trăng, đúng cỡ ±10%. Bước 6 tự bỏ phần gỡ nhòe của ống kính vì cũng không đo được. Nhìn ảnh ra xem có bên nào tối vô lý không; có thì nói thẳng và dặn lần sau chậm rãi dời Mặt Trăng qua lại trong lúc quay |

Bộ công cụ đã thử tới đâu, để biết khi nào phải cẩn thận hơn:

- **Clip thật:**
  - Điện thoại Galaxy Note 20 gí thị kính (4K & 1080p, nhiều pha); 4 clip công khai đời cũ (Canon 550D, Canon 7D đĩa tràn khung, iPhone 5s, Sony Handycam); SER đơn sắc PIPP.
  - Bộ 16 clip dữ liệu mở đa nguồn đã kiểm định ở bản `1.5.0`: camera thiên văn SER màu 16-bit (ZWO ASI662MC có pedestal 1000 ADU, ASI715MC cận cảnh), DSLR/mirrorless gốc (Olympus PEN-F MOV, Panasonic DMC-FZ1000 mosaic), video 10-bit HDR HLG 1440p60 (cả trọn đĩa lẫn đĩa tràn khung 186%), kính bám sao Alt-Az xoay trường 98° (ZWO Seestar S50), trăng lưỡi liềm mỏng 10%, trăng tròn bẹt khí quyển có quầng, và nguyệt thực sâu 55% (2018).
- **Clip giả lập có đáp án** (dựng từ ảnh Mặt Trăng đã biết, qua mô hình kính, khí quyển, máy quay rồi nén thật, xong so ảnh ra với đáp án): 77 kịch bản, cả 77 chạy tới cuối. Có đủ loại file (điện thoại từ 480p tới 8K, HDR, AV1; máy ảnh quét xen kẽ, Log, ProRes, MXF; SER và AVI thô), mọi pha từ lưỡi liềm tới trăng tròn, nguyệt thực một phần, mây, tối góc mạnh, kính bám sao, đĩa to hơn khung hoặc trôi khỏi khung, tay chạm vào máy, đồng hồ sai. Độ giống đáp án trung vị 0,997 (1 là trùng khít). Kém nhất: đĩa chỉ rộng 260 px (0,983), khí quyển rất xấu (0,986), clip quá tối hoặc kính có bóng ma (0,987). Bảng kiểm báo HỎNG đúng ở hai chỗ: máy tự làm nét rất gắt và khí quyển rất xấu. Mỗi clip giả lập chưa tới 20 giây nên mục "nhiễu" gần như lúc nào cũng báo XEM LẠI; clip thật dài hơn thì hết.
- **Chưa thử trên clip thật:** video Log thật từ máy ảnh (S-Log3/C-Log3/V-Log); macOS và Linux. Với những nguồn đó hãy chạy từng bước, xem kỹ từng ảnh kiểm tra và báo người dùng đây là lần đầu.

## Vòng tự kiểm tra

Đây là chỗ dễ làm qua loa nhất, và là chỗ quyết định ảnh đẹp hay hỏng. Với mỗi bản render định giao:

1. Mở **cả 3 ảnh**: ảnh toàn đĩa `<tên>_<style>.png`, tờ `_check100.png` và tờ `_check250.png`.
   - Trước hết, nhìn **ảnh toàn đĩa** và ô **`Toàn đĩa 360°, kéo sáng nền/rìa`** trong `_check100.png`: rà đủ 4 góc phần tư rìa (12h, 3h, 6h, 9h) xem có viền kép mờ, chỏm sọc, mảng xám bám rìa, gập góc hay vết cắt thẳng không. Nếu thấy vết cắt thẳng hoặc góc khuyết đen, **bắt buộc đối chiếu với `probe.png`/frame gốc** để xác nhận và nói rõ với người dùng đó là do cảm biến gốc không quay tới hay do lỗi xử lý.
   - Sau đó, với **từng ô crop**, viết một câu trả lời cho câu hỏi mà `render.py` in ra: thấy gì, đạt hay không. Nếu câu trả lời là "trông ổn" mà không nêu được thấy cái gì thì coi như chưa nhìn.
   - Cuối cùng nhìn lại từng ô thêm một lượt mà không theo câu hỏi, vì câu hỏi chỉ nhắc tới lỗi đã biết. Thấy thứ lạ mà không chắc là thật thì dựng thêm `--style raw` và so bằng `check.py --compare` (lệnh ở mục 2): thứ mà bản raw không có dấu vết thì nghi là do xử lý sinh ra.
2. Có dòng "XEM LẠI", "HỎNG" hoặc một câu trả lời xấu thì chọn **một** núm trong bảng dưới, chạy lại đúng bước đó với tên mới, rồi so hai bản: `python S/check.py --work W --compare A.tif B.tif --out so.png`.
3. Giữ bản tốt hơn, ghi lại đã đổi gì và vì sao. Sau 4 vòng mà vẫn chưa đạt thì dừng, giao bản tốt nhất và nói rõ còn lỗi gì.

| Triệu chứng | Núm chỉnh |
|---|---|
| Viền đen kép, lõi xám trong bóng, vạch đen sát mép bóng, vọt quá cạnh | `sharpen.py --strength 0.7 --out sharp_b`, rồi `render.py --sharp sharp_b` |
| Vệt giun, hạt ở vùng phẳng | `sharpen.py --ft` thấp hơn số ft đã in khoảng 0,1 (ví dụ 0,56 xuống 0.46: hạt giảm một phần tư, mất 5% chi tiết nhỏ nhất), chưa hết thì 0,2 (hạt còn 40%, mất 16%) |
| Vòng đồng tâm mờ quanh hố sáng nhỏ (mục "vòng quanh hố nhỏ") | Trên biển phẳng công cụ đã tự xóa; còn rõ thì `sharpen.py --ring 1.5`. Trên nền gồ ghề `--ring` không tác dụng, phải hạ `--ft` khoảng 0,1: vòng yếu đi một phần ba nhưng mất 5% chi tiết nhỏ nhất. Ở 100% không thấy vòng, nên giữ bản nét làm ảnh chính, chỉ dùng bản hạ `--ft` khi cần phóng to hoặc kéo mạnh tương phản |
| Mềm, trong khi mọi mục ringing đều đạt | Mức mặc định đã chọn cho đúng với đáp án, nên thường là do nguồn. Người dùng vẫn muốn gắt hơn thì `sharpen.py --strength 1.2`; 1,3 đã làm viền kép tăng gần gấp đôi |
| Chi tiết ở một phía của đĩa bị kéo thành sọc, điểm sáng thành vệt | Ống kính nhòe theo một hướng ở ngoài vùng nét. Đã chạy `lens.py` trước `sharpen.py` chưa? Chạy rồi mà còn sọc nhẹ thì đó là phần không lấy lại được |
| Rìa mềm hẳn so với trong đĩa | Xem mục "làm nét ở rìa" trong bảng kiểm, và vùng nét mà `lens.py` in ra. Mục này đạt mà rìa vẫn mềm, hoặc mục này ghi "rìa chỉ còn nhiễu", thì là do nguồn: `capture.py` in ra rìa được thấy nét trong bao nhiêu phần trăm thời gian. Nói thẳng với người dùng và dặn cách quay, đừng tăng `--strength` để bù |
| Vùng sáng bẹt hoặc cháy, cao nguyên trông như phấn | `render.py --exposure 0.95` |
| Bóng gần terminator bệt đen | `render.py --veil 0.3`, rồi xem lại mục "phía đêm"; `--contrast` không chữa được lỗi này |
| Ảnh gắt, bóng và sáng chênh quá mạnh | `render.py --contrast 0.8` |
| Cao nguyên cam gắt, biển xanh rực | `render.py --sat 0.8` |
| Người dùng muốn mineral đậm hơn | `render.py --style mineral --sat 2` hoặc `3`; đừng tăng bão hòa trên ảnh đã xuất, dễ cháy vùng sáng |
| Màu loang thành mảng lớn, Tycho xanh đậm hoặc biển Tĩnh Lặng nâu | Ám màu của máy chưa tách được: bỏ bản mineral, đừng chỉnh `--sat` |
| Lỗi không có trong bảng | Tra `references/bai-hoc.md` trước khi tự nghĩ cách |

## Giao kết quả

Dùng lời thường, theo thứ tự: ảnh nằm ở đâu và bản nào nên xem trước; so với mốc trong `references/moc-so-sanh.md` (hoặc đêm trước của chính họ, nếu có) thì khá hơn hay kém hơn ở điểm nào, kèm số; lỗi nào còn lại; ba góp ý cách quay đáng làm nhất từ `capture.py`, nói rõ góp ý cũ nào người dùng đã làm được. Đừng khen ảnh bằng tính từ khi không có gì để chỉ vào.

Ghi file `ghi_chep.txt` cạnh ảnh: clip dùng, tham số khác mặc định, số đo chính, tên từng tờ ảnh kiểm tra bạn đã thật sự mở, và những gì đã thử mà bỏ.

Lần đầu làm cho một người, đề nghị ghi giúp họ `references/cua-toi.md` (đồ nghề, kiểu ảnh họ thích, số đo của đêm này) để lần sau có mốc của chính họ mà so. Họ đồng ý thì mới ghi.

## Khi phải sửa công cụ

Chép cả hai thư mục `scripts` và `assets` (chúng dùng lẫn nhau) vào một thư mục con của `W` rồi sửa bản chép, đừng sửa thẳng trong skill. Đọc phần "Lỗi lập trình đã gặp" trong `references/bai-hoc.md` trước. Nếu bản sửa tốt hơn trên dữ liệu thật, đề nghị người dùng cho cập nhật skill, kèm bài học mới.

## Tài liệu kèm theo

- `references/cach-quay.md`: hướng dẫn cho người cầm máy: đồ tối thiểu và nên có, định dạng, số phút, phơi sáng, kèm căn cứ từng con số. Đọc khi người dùng hỏi cách quay hoặc khi viết phần góp ý.
- `references/bai-hoc.md`: triệu chứng, nguyên nhân, cách đã thử và hỏng. Đọc khi gặp lỗi hoặc trước khi sửa code.
- `references/moc-so-sanh.md`: số đo của các đêm mẫu. Đọc khi viết phần so sánh.
- `references/mau.md`: khi nào không được làm mineral, cách kiểm tra màu có đúng địa chất, cách chỉnh độ đậm. Đọc trước khi dựng bản mineral.
