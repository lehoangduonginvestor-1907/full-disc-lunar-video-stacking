# Cách quay để có ảnh đẹp

Dành cho người cầm máy, đọc trước khi ra sân. Người dùng chưa quay mà hỏi "nên quay thế nào" thì trả lời từ file này, chọn vài mục hợp với đồ họ có, đừng đọc lại cả bảng. Người dùng đã quay rồi thì `probe.py` tự chấm theo cùng các ngưỡng này, còn `capture.py` chỉ ra chỗ cần sửa.

Mỗi con số có ghi căn cứ: **đo** là đã thử trên clip thật, **giả lập** là thử trên clip do máy tính dựng từ ảnh Mặt Trăng đã biết trước đáp án, **suy ra** là tính từ quang học hoặc từ cách công cụ hoạt động mà chưa thử.

## Tóm tắt

| Thứ | Tối thiểu, vẫn ra ảnh | Nên có | Căn cứ |
|---|---|---|---|
| Tổng thời gian quay | 2 phút | 8 tới 10 phút | đo |
| Số clip | 1 | 3 clip trở lên; muốn bản mineral moon thì 5 clip trở lên, mỗi clip 1 tới 3 phút | đo |
| Khung hình | 1080p | 4K (3840x2160) | đo |
| Tốc độ khung | 30 khung/giây | 30 hoặc 60 đều được | đo bằng cách bỏ bớt khung của clip 60 |
| Kiểu video | MP4 hoặc MOV, nén H.264, HEVC, MJPEG hay ProRes đều được | 8-bit, tắt HDR, chọn mức bitrate cao nhất | đo một phần |
| Cỡ Mặt Trăng trong khung | đĩa rộng 550 px | 60 tới 85% chiều cao khung 4K, tức 1300 tới 1800 px | đo tới 1350 px, phần trên là suy ra |
| Phơi sáng | không chỗ nào cháy trắng | chỗ sáng nhất ở 60 tới 90% thang sáng, khóa lại | đo |
| Ống kính | kính thiên văn hoặc ống nhòm có chân, khẩu độ từ 50 tới 70 mm | 114 tới 150 mm trở lên | suy ra |
| Gá điện thoại | giữ bằng tay, miễn là Mặt Trăng nằm trong khung | kẹp gắn vào thị kính | suy ra |
| Chân đế | không cần bám sao | có bám sao thì đỡ phải chỉnh | đo |
| Mặt Trăng cao | 30 độ trên chân trời | từ 45 độ | suy ra |
| Máy tính | 4 luồng CPU, 8 GB RAM, trống 15 GB | 8 luồng, 16 GB RAM, trống 30 GB | đo một máy, còn lại suy ra |

Chỉ nhớ được ba điều thì nhớ: **lấy nét thật kỹ trước mỗi clip, đừng để cháy sáng, gom đủ 8 phút.**

## Quay bao nhiêu phút là đủ

Đo trên một đêm có 24 phút video 4K: lấy ra từng lượng giây rải đều trên mọi clip, xử lý y như nhau rồi so.

| Lượng video | Nhiễu còn lại (thang 255) | Chi tiết nhỏ nhất còn thật | Nhìn thấy gì |
|---|---|---|---|
| 30 giây | 1,04 | 6,0 km | mềm hẳn, hố nhỏ nhòe, mục kiểm tra nhiễu không đạt |
| 1 phút | 0,61 | 5,5 km | từ đây trở lên mọi mục kiểm tra đều đạt |
| 2 phút | 0,56 | 5,2 km | được phần lớn chi tiết |
| 4 phút | 0,49 | 5,2 km | |
| 8 phút | 0,42 | 4,8 km | thêm chi tiết mảnh |
| 24 phút | 0,24 | 4,5 km | phóng 300% mới thấy hơn bản 8 phút một chút |

Vậy từ 30 giây lên 2 phút lợi nhiều nhất, tới 8 phút vẫn đáng, quá 10 phút thì lấy nét lại hoặc phóng to hơn có ích hơn là quay thêm. Quy tắc gọn: muốn nhiễu còn một nửa thì phải quay gấp bốn (đo trên ảnh chưa làm nét: 8 phút nhiễu gấp 1,8 lần 24 phút, đúng căn bậc hai).

Thử như buổi quay ngắn thật, chỉ đưa vào vài clip liền nhau của đêm đó:

| Có gì trong tay | Mục kiểm tra | So với bản 14 clip, 24 phút |
|---|---|---|
| 1 clip, 3 phút | đạt hết | chi tiết mảnh còn 70 tới 90%; đầu bắc tối hơn, chỗ nặng nhất lệch 30 trên thang 255 |
| 2 clip, 2,8 phút | đạt hết | chi tiết mảnh nhạt hơn khoảng một phần ba; sáng tối lệch tới 15 |
| 3 clip, 8 phút | đạt hết | chi tiết mảnh kém 3 tới 8%, ở 100% gần như không phân biệt được; sáng tối lệch tới 9 |

Ít clip thì khó tách "góc khung bị tối" khỏi "mặt đất tối", nên mới có chỗ lệch sáng tối đó. Vì vậy nên quay **từ 3 clip**, mỗi clip cho Mặt Trăng đi qua chỗ khác trong khung, cả trên dưới lẫn trái phải.

Gói cả buổi trong khoảng 1 tiếng rưỡi. Mặt Trời trên Mặt Trăng dịch khoảng nửa độ mỗi giờ, nên bóng ở ranh giới sáng tối đổi dần; cách nhau vài tiếng thì làm hai ảnh riêng. Trường xoay và Mặt Trăng trôi trong khung thì không sao, công cụ tự bù.

## Máy và ứng dụng quay

1. **4K, SDR, 8-bit, bitrate cao nhất.** 30 hay 60 khung/giây không quan trọng. Đã đo trên cùng 2 phút video 60 khung/giây: lấy hết 60, lấy 30, hay chỉ lấy 15 khung mỗi giây thì chi tiết nhỏ nhất là 5,2 / 5,2 / 5,5 km; lấy hết 60 chỉ bớt được khoảng 15% nhiễu ở chi tiết mịn nhất. Các khung sát nhau dùng chung dữ liệu nén và cùng một luồng khí nên thêm được ít thứ mới. Công cụ lấy khoảng 30 khung mỗi giây; thứ đáng tăng là **số giây quay**. (Clip quay thẳng ở 30 khung/giây thì chưa có để thử.)
2. **Tắt HDR.** iPhone bật sẵn ở Cài đặt > Camera > Quay video > Video HDR. Quên tắt vẫn cứu được: công cụ tự nhận ra HDR kiểu HLG và PQ, thử bằng clip thật đổi sang hai kiểu đó thì sáng tối và màu khớp bản thường. Nhưng cùng mức nén thì kiểu PQ (HDR10, HDR10+) mất chi tiết mịn nhiều hơn hẳn (đo), và chưa có clip HDR quay thẳng từ điện thoại để kiểm.
3. **Tắt mọi thứ "làm đẹp":** tối ưu cảnh bằng AI, siêu ổn định, bộ lọc, chế độ đêm. Ở ảnh chụp, máy Samsung nhận ra Mặt Trăng và tự thêm chi tiết từ zoom 25 lần trở lên khi bật "Trình tối ưu hóa cảnh"; chưa tìm được tài liệu nào nói video có bị vậy không, nên cứ tắt.
4. **Không zoom số.** Zoom số chỉ phóng to pixel. Phóng to bằng thị kính, Barlow, hoặc ống tele quang học của máy.
5. **Dùng chế độ quay chuyên nghiệp nếu có** để khóa ba thứ: phơi sáng, nét, cân bằng trắng. Không có thì nhấn giữ vào Mặt Trăng tới khi hiện khóa AE/AF rồi kéo giảm sáng. Quên khóa phơi sáng thì công cụ đo và bù được cho từng khung hình (giả lập: máy tự đổi sáng ±25% liên tục, ảnh ra chỉ còn lệch 2-3%), nhưng máy tăng sáng tới cháy trắng thì những giây đó mất hẳn: một clip iPhone 5s thật dài 102 giây chỉ còn dùng được 20 giây vì vậy (đo). Quên khóa nét thì không cứu được những giây máy đang dò nét.
6. **Phơi sáng:** ISO thấp nhất, giảm tới khi chỗ sáng nhất (thường là Tycho, Aristarchus hoặc cao nguyên phía rìa có nắng) còn thấy vân, chưa trắng bệt. Thà hơi tối còn hơn cháy: cháy thì mất hẳn, còn tối thì cộng nhiều frame sẽ kéo lên được. Tốc độ màn trập nên từ 1/100 giây trở nhanh (suy ra).
7. **Đừng quay kiểu Log** (S-Log, C-Log, V-Log, N-Log, F-Log, Apple Log) nếu không thật cần: Mặt Trăng không có chênh sáng tới mức cần Log, mà Log dành ít mức hơn cho từng vùng sáng nên hạt hơn. Lỡ quay rồi thì thêm `--log` ở bước `probe.py`, ảnh ra không màu (giả lập).
8. **Đồng hồ của máy phải đúng.** Công cụ đọc giờ quay trong file để tính pha và hướng của Mặt Trăng. Sai nhiều ngày hoặc file không ghi giờ thì công cụ đo lại từ ảnh, hướng bắc thường lệch dưới 3 độ (đo trên ba buổi thật bị giấu giờ), nhưng clip mờ hoặc quá ngắn thì có thể không chắc. Đêm nguyệt thực thì giờ bắt buộc phải đúng.

## Kính, thị kính và cỡ Mặt Trăng trong khung

**Phóng to là chỗ còn lời nhiều nhất với phần lớn mọi người.** Video điện thoại chỉ giữ được chi tiết tới khoảng 0,6 chu kỳ mỗi pixel (đo), nên với kính từ 70 mm trở lên, thứ giới hạn ảnh thường là đĩa quá nhỏ trong khung chứ không phải kính. Hai đêm thật cùng một điện thoại: đĩa 1324 px với 6,7 phút video cho chi tiết 4,5 km, ngang với đĩa 1162 px quay tận 24 phút.

| Đĩa rộng | Chi tiết nhỏ nhất video giữ nổi (suy ra) |
|---|---|
| 600 px | khoảng 9 km |
| 1160 px | khoảng 5 km |
| 1700 px | khoảng 3,5 km |

Với camera chính (1x) của điện thoại, độ phóng đại của kính khoảng 45 tới 65 lần cho đĩa cao 60 tới 85% khung (suy ra). Đĩa lớn hơn khung vẫn ghép được nếu các clip gộp lại phủ kín cả đĩa, nhưng mỗi vùng được ít giây hơn. Độ phóng đại bằng tiêu cự kính chia tiêu cự thị kính: kính 700 mm với thị kính 12 mm là 58 lần. Dùng camera 2x hoặc 3x của máy thì chia con số đó cho 2 hoặc 3. Đừng để đĩa chạm mép khung: phần không clip nào quay tới sẽ để đen. Quay nhiều clip, mỗi clip một phần đĩa rồi ghép lại thì được (giả lập: đĩa 1600 px trong khung 1080p, ba clip, hướng và cỡ đĩa đúng, sáng tối lệch 1%).

**Cả Mặt Trăng phải nằm gọn trong vòng nhìn của thị kính.** Thấy mép tròn đen của thị kính cắt vào Mặt Trăng thì đổi thị kính tiêu cự dài hơn. Hai clip điện thoại thật tải trên mạng bị công cụ từ chối đúng vì lỗi này: chỗ bị cắt đổi liên tục theo tay cầm nên không đo nổi cỡ đĩa (đo).

Khẩu độ quyết định trần chi tiết khi trời đẹp (suy ra, theo giới hạn Dawes): 50 mm khoảng 4 km, 70 mm khoảng 3 km, 114 mm khoảng 2 km, 150 mm khoảng 1,5 km, 200 mm khoảng 1 km. Nhiễu động không khí thường chặn ở 2 tới 4 km dù kính to đến đâu.

**Chỉ có điện thoại, không có kính:** ống tele 5x của máy có khẩu độ chừng 5 mm, giới hạn quang học khoảng 40 km. Cộng bao nhiêu phút cũng chỉ ra các biển và vài hố lớn nhất, và zoom 30 hay 100 lần không thêm được gì. Nên mượn một ống nhòm có chân.

## Lúc quay

1. Đem kính ra trước 30 phút cho nguội bằng không khí ngoài trời. Tránh nhìn qua mái nhà, sân bê tông còn nóng, hoặc cửa sổ kính (suy ra).
2. Chỉnh điện thoại thẳng tâm thị kính, sao cho vùng sáng và nét nhất nằm giữa khung **và rộng hơn đĩa Mặt Trăng**. Ngoài vùng nét, ống kính kéo mọi chi tiết thành sọc hướng ra ngoài. Hai đêm cùng một điện thoại: đêm gá tốt vùng nét rộng ít nhất 1822 px, trùm cả đĩa 1162 px; đêm kia chỉ 867 px trong khi đĩa rộng 1324 px, nên đỉnh và đáy đĩa bị mềm (đo, `lens.py`). Cách làm (suy ra): trước khi quay thật, đưa Mặt Trăng ra từng phía của khung, nhìn xem các hố nhỏ bắt đầu kéo sọc từ đâu, rồi nhích máy gần hoặc xa thị kính, chỉnh cho thẳng, tới khi vùng nét rộng nhất. Lấy nét ở khoảng giữa tâm và rìa đĩa thường đều hơn là lấy nét ngay giữa.
3. **Từng phía của đĩa phải lần lượt đi qua chỗ nét nhất của khung**, nhất là rìa có nắng: dành khoảng một phần ba số clip cho nó. Hai đêm cùng một điện thoại: đêm rìa được ở vùng nét 94% thời gian thì rìa nét đều; đêm chỉ 34% thì rìa mềm hơn hẳn dù giữa đĩa vẫn nét (đo). Công cụ chọn được giây nét nhất, không tạo ra được giây nét khi video không có.
4. **Lấy nét lại trước mỗi clip**, nhìn vào hố nhỏ sát ranh giới sáng tối. Khác biệt giữa các clip lên tới 1,5 lần, còn giữa các giây trong một clip chỉ khoảng 6% (đo).
5. Bấm máy rồi bỏ tay ra, hoặc dùng hẹn giờ, tai nghe, đồng hồ.
6. Không có bám sao thì cứ để Mặt Trăng trôi, khoảng một phút chỉnh lại một lần. Vài giây rung lúc chỉnh không sao, công cụ tự bỏ.
7. **Muốn bản mineral moon thì để Mặt Trăng trôi ngang khung trong lúc đang quay**, và đừng tháo điện thoại ra giữa các clip. Cùng một chỗ trên Mặt Trăng phải đi qua nhiều chỗ trong khung thì mới tách được ám màu của ống kính khỏi màu thật của mặt đất. Đổi chỗ giữa các clip không thay được, vì cân bằng trắng của máy cũng nhảy theo từng clip. Đo trên hai đêm: 14 clip dài 1-3 phút cho màu đủ tin (sai số ±0,004), còn 30 clip dài 3-24 giây thì không (±0,014), dù cùng một điện thoại. Kính có bám sao thì trong lúc quay hãy chậm rãi dời Mặt Trăng qua lại; Mặt Trăng đứng yên một chỗ thì cả tối góc của kính cũng không đo được.
8. Chép file gốc bằng dây cáp hoặc thẻ nhớ. **Đừng gửi qua Zalo, Messenger, WhatsApp**: chúng nén lại và xóa giờ quay. Đừng cắt ghép, chỉnh màu, hay chạy PIPP trước: công cụ cần biết Mặt Trăng nằm ở đâu trong khung gốc.

## Quay bằng máy ảnh DSLR hoặc mirrorless

Lời khuyên trong mục này phần lớn là **suy ra**. Cả chuỗi xử lý đã chạy trên hai clip thật tìm trên mạng (Canon 550D, và Canon 7D qua kính 2500 mm; cả hai đã dựng hoặc nén lại, không phải file gốc từ máy) và trên nhiều clip giả lập có đáp án: H.264, HEVC, AV1, VP9, MJPEG, MPEG-2, ProRes; 8 hay 10-bit; 4:2:0, 4:2:2, 4:4:4; dải sáng hẹp hay đầy đủ; quét liên tục hay xen kẽ; pixel vuông hay không vuông; từ 480p tới 8K.

- **Cỡ đĩa trên cảm biến bằng tiêu cự chia 110.** Tiêu cự là của ống tele, hoặc của kính thiên văn khi gắn thẳng thân máy vào kính.

| Tiêu cự | Đĩa rộng, cảm biến APS-C, video 4K | Đĩa rộng, cảm biến full-frame, video 4K |
|---|---|---|
| 400 mm | 590 px | 390 px: quá nhỏ |
| 600 mm | 890 px | 580 px |
| 900 mm | 1340 px | 870 px |
| 1200 mm | 1780 px | 1160 px |

  Quay Full HD thì chia đôi. Máy có chế độ cắt khung (crop, Super 35, lấy pixel 1:1) thì bật lên: đĩa to hơn mà không phải zoom số.
- Kiểu ảnh Standard hoặc Neutral; làm nét và khử nhiễu trong máy để thấp nhất; tắt Log, HDR và các chức năng tự cân sáng tối từng vùng.
- Chỉnh tay hết: ISO thấp, tốc độ từ 1/100 giây trở nhanh, cân bằng trắng cố định, lấy nét tay ở màn hình phóng to 5-10 lần. Tắt chống rung khi đã đặt lên chân.
- Đĩa to hơn khung thì quay vài clip, mỗi clip một phần, cho chồng lên nhau và phủ kín đĩa. Clip Canon 7D thật có đĩa cao gần gấp đôi khung, một clip 41 giây chỉ phủ được 84% phần có nắng, phần còn lại phải để đen (đo).
- Chọn quay "p", đừng chọn "i" (1080i). Lỡ quay 1080i thì vẫn đọc được (công cụ tách hai nửa hình), nhưng mỗi nửa chỉ có nửa số dòng nên thiệt chi tiết. Video RAW (BRAW, CRM, N-RAW, ProRes RAW) chưa hỗ trợ: xuất ra ProRes 422 hoặc H.264 10-bit, giữ nguyên khung, không chỉnh gì.
- Gắn thẳng vào kính hoặc dùng ống tele tốt thì vùng nét thường rộng hơn hẳn kiểu gí máy vào thị kính.

## Quay bằng camera thiên văn (SER, AVI)

Cũng là **suy ra** và **giả lập**, mới có một file SER đơn sắc thật.

- Ghi SER, đơn sắc hoặc Bayer, 8 hay 12-16 bit đều đọc được. Đừng để phần mềm quay tự kéo gamma hay cân sáng.
- Phơi sáng sao cho chỗ sáng nhất ở 60-80% thang. File tuyến tính nên vùng tối gần terminator trông rất tối, vậy là đúng.
- Đưa file gốc vào, đừng căn giữa hay cắt khung bằng PIPP trước.
- Kính bám sao làm Mặt Trăng đứng yên một chỗ trong khung: chậm rãi dời qua lại trong lúc quay để đo được tối góc và ám màu.
- Camera có trường nhìn nhỏ hơn đĩa thì chỉ ra được phần đĩa đã quay.

## Chọn đêm

- Muốn thấy địa hình nổi: từ khoảng 4 ngày trước tới 4 ngày sau bán nguyệt, lúc bóng dài.
- Muốn bản mineral moon: gần trăng tròn, vì phải có nắng cao trên khoảng 15 độ thì màu mới tin được.
- Mặt Trăng càng cao càng tốt; sao nhấp nháy mạnh là không khí xáo động, quay cũng khó nét.
- Ban ngày hoặc chạng vạng vẫn quay được: công cụ đo và trừ nền trời, ảnh ra không màu (giả lập). Vùng gần terminator kém hơn ban đêm vì chìm trong ánh sáng trời.
- Mây mỏng trôi qua thì vẫn dùng được: công cụ bù riêng từng vùng của từng khung (giả lập: mây che bớt tới 60%, chỗ dày chỗ mỏng, sáng tối chỉ còn lệch 2%), nhưng ảnh hạt hơn. Mây dày che hẳn thì bỏ clip đó.

## Điều chưa biết

Các con số đo ở trên phần lớn đến từ một điện thoại (Galaxy Note 20) và vài đêm. Máy khác mới có mỗi máy một clip thật: iPhone 5s, Canon 550D, Canon 7D, máy quay Sony Handycam. File gốc chép thẳng từ DSLR hay mirrorless, HDR, Log, camera thiên văn màu, kính bám sao thì mới thử bằng clip giả lập, chưa có dữ liệu thật. Người dùng có dữ liệu loại đó thì cứ chạy, xem kỹ từng ảnh kiểm tra, và ghi lại kết quả để bổ sung vào đây.
