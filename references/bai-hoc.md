# Bài học: triệu chứng, nguyên nhân, cách xử lý

Trừ khi ghi khác, mọi điều dưới đây rút ra từ đêm A trong `moc-so-sanh.md` (Galaxy Note 20 5G gí vào thị kính, không bám sao, 14 clip 4K60, 24 phút) và có số đo kèm theo. Chỗ nào chỉ là suy đoán thì ghi rõ. Đoạn nào nói "thử lấy bớt clip" hoặc "clip giả lập" là kết quả lúc xây bộ công cụ, cũng từ dữ liệu đêm đó. Số trong ngoặc là bằng chứng, không phải tham số để chép lại cho đêm khác.

Mục lục: [Đọc video](#đọc-video) · [Hình học](#hình-học) · [Hiệu chuẩn và chọn frame](#hiệu-chuẩn-và-chọn-frame) · [Stack](#stack) · [Rìa Mặt Trăng](#rìa-mặt-trăng) · [Làm nét](#làm-nét) · [Màu](#màu) · [Tông và xuất file](#tông-và-xuất-file) · [Lỗi lập trình đã gặp](#lỗi-lập-trình-đã-gặp) · [Cách tự kiểm tra](#cách-tự-kiểm-tra)

## Đọc video

**Đừng đổi sang RGB 8-bit ngay khi đọc.** Video của máy là 8-bit dải hẹp (đen ở 16, trắng danh nghĩa 235) nhưng có pixel trên 235. Đổi sang RGB 8-bit sẽ cắt mất phần đó và làm tròn thêm một lần nữa. `moonlib.frames` trả thẳng ba mặt phẳng Y, U, V.

**Keyframe chỉ giúp chạy nhanh, không giúp ảnh đẹp hơn.** Keyframe chỉ nét hơn các frame khác khoảng 3%, nhiễu như nhau. Vì vậy: chấm điểm và lấy màu bằng keyframe (đỡ giải mã khoảng 60 lần), còn stack độ sáng thì dùng khoảng 30 frame mỗi giây. Dùng hết 60 frame mỗi giây tốn gấp đôi thời gian mà lợi ít: cùng 2 phút video, 60 / 30 / 15 frame mỗi giây cho chi tiết nhỏ nhất 5,2 / 5,2 / 5,5 km, còn nhiễu ở dải 0,5-0,7 chu kỳ/px là 0,85 / 1 / 1,32 (đo trên ảnh chưa làm nét). Câu "lọc I-frame để màu sạch hơn" chưa từng được đo.

**Giải mã bằng CPU nhanh hơn GPU** trên máy đã thử (712 so với khoảng 230 frame mỗi giây).

**Video mà frame nào cũng là keyframe** (SER, AVI thô, MJPEG, ProRes): coi mỗi keyframe là một cửa sổ thì thành ra hàng nghìn cửa sổ, mỗi cửa sổ một frame. `moonlib.frames` chỉ nhận một keyframe trong mỗi ô 0,8 giây, tính từ đầu file để đọc từ đâu cũng ra cùng những keyframe đó, và `stack.py` lấy cửa sổ dài ít nhất 0,8 giây.

**HDR cần đổi cả đường cong sáng lẫn gam màu.** Đọc như video thường thì sáng tối sai, và màu ghi theo gam rộng BT.2020 sẽ nhạt đi (trục đỏ mất gần một nửa). Ba việc công cụ tự làm khi thấy nhãn trong file: HLG thì `calibrate.py` lấy đường cong HLG làm điểm tựa; PQ thì `moonlib.py` đổi sang gamma 2,2 ngay lúc đọc; cả hai thì `chroma.py` đổi gam màu về sRGB (`WIDE`). PQ phải đổi ngay lúc đọc vì nó nâng vùng tối rất mạnh: quầng sáng quanh Mặt Trăng lọt vào bước tìm đĩa, đĩa to ra và lệch 3 px, hướng bắc sai, ảnh hỏng mà vẫn chạy tới cuối. Thử trên một clip thật đổi sang HDR đúng cách: sáng tối khớp bản thường trong 1/255, độ đậm màu 0,96 (HLG) và 1,01 (PQ), tương quan màu 0,99. Riêng chi tiết mịn thì PQ thiệt hơn: cùng mức nén, ở tần số 0,36 chu kỳ mỗi pixel PQ còn 0,71 biên độ, HLG còn 0,85, vì PQ dành ít mức hơn cho cùng một tương phản.

**File máy ảnh hay ghi dải sáng đầy đủ (đen ở 0, trắng ở 255) kèm 10-bit hoặc 4:2:2.** Bản cũ chỉ nhận ra dải đầy đủ ở kiểu 8-bit 4:2:0, nên file kiểu Canon, Fujifilm bị đọc lệch tới 8/255 mà không báo gì. Nay `moonlib.py` xét cờ dải sáng cho mọi kiểu YUV và tự hạ 10-bit xuống 8-bit có rắc nhiễu dưới một nấc, không nhờ FFmpeg (mỗi phiên bản đổi dải một kiểu). Tám kiểu file giả lập đọc ra lệch dưới 0,4/255.

**Nén lại là mất chi tiết vĩnh viễn.** Cùng 30 giây 1080p, bản HEVC 0,9 Mb/s chỉ còn 40% biên độ của chi tiết cỡ 0,4 chu kỳ/px so với bản H.264 3,8 Mb/s, và hai bản không còn giống nhau ở chi tiết mảnh hơn thế.

**Keyframe quá thưa thì phải giải mã hết.** File xuất lại từ phần mềm hoặc gửi qua ứng dụng nhắn tin có khi 8 giây mới có một keyframe, thậm chí cả clip chỉ một. Bản cũ từ chối, bản này giải mã hết rồi lấy đều một frame mỗi 0,8 giây (`moonlib.frames`), chậm hơn nhưng ra ảnh.

**Video xen kẽ dòng (1080i, AVCHD, băng, DVD)** gồm hai nửa hình chụp cách nhau 1/50 hay 1/60 giây. Tách thành hai khung rồi mới căn, đừng gộp. Pixel không vuông (1440x1080, 720x576) thì kéo về vuông ngay lúc đọc, nếu không đĩa thành hình bầu dục.

**MPEG-TS (.mts, .ts) và MPEG-PS (.mpg)** không bắt đầu từ giây 0, và lệnh tua hay rơi vào sau chỗ xin. Phải trừ giây bắt đầu, và tua lùi thêm rồi thử lại.

**File thô trên 8 bit (SER, AVI của camera thiên văn).** Camera 12 bit ghi số vào phần thấp của 16 bit, nên đổi thẳng xuống 8 bit thì gần như đen kịt. Phải nhân lên theo số bit thật, rồi mã hóa căn bậc hai để vùng tối không bị vón bậc. Loại file này thường tuyến tính, nhưng SER do PIPP xuất ra từ video thì không. `calibrate.py` đo thẳng trên Mặt Trăng: độ sáng giảm dần về phía terminator theo quy luật đã biết, nên độ dốc của mức sáng trong file cho biết file tuyến tính hay đã có gamma.

**Nền trời không đen (ban ngày, chạng vạng, quay kiểu Log)** thì trừ nền trời trong ánh sáng tuyến tính, và chỗ tối hơn nền do nhiễu phải giữ thành số âm. Cắt cụt ở 0 thì trung bình của nhiễu lệch lên, gamma phóng nó lên nữa, và phía đêm hiện thành một mảng xám sáng hơn trời 18/255 (giữ số âm thì còn 2). Lúc chạng vạng trời còn đổi ngay trong một clip. Trừ một số chung cho cả clip thì trời chỉ cần sáng thêm vài phần trăm là phần sót lại, sau khi gamma phóng lên, đã che mất rìa đĩa: nửa sau clip bị bỏ với lý do "không thấy đĩa". Nay `moonlib.Sky` trừ theo nền trời của từng giây, còn thang sáng vẫn chung cho cả clip. Thang đó phải lấy theo giây trời tối nhất: lấy theo mức giữa clip thì những giây trời tối hơn bị đẩy quá trần, rồi bị bỏ oan vì "cháy sáng".

**File hỏng vài chỗ** thì bỏ đúng gói dữ liệu hỏng rồi đọc tiếp. `c.decode()` của PyAV gặp gói đầu tiên hỏng là dừng cả chuỗi.

**Clip chỉ tốt một phần là chuyện thường, đừng nhận hay bỏ cả clip bằng một con số.** Bản 1.3 xem 5 khung rồi quyết cho cả clip. Bốn clip thật của máy khác thì vấp ba: iPhone 5s tự tăng sáng tới cháy trắng trong 70 trên 102 giây và máy quay Handycam để Mặt Trăng trôi khỏi khung gần một phút cuối, cả hai đều bị bỏ trọn clip; phim Canon 550D có 10 giây cuối là ảnh tĩnh kèm chữ thì được nhận, và ảnh tĩnh bị trộn vào stack. Nay thấy lẫn khung tốt với khung hỏng thì `probe.py` xem dày cả clip, chỉ giữ các đoạn tốt (`spans` trong `project.json`), và `moonlib.frames` không trả về khung nào ngoài các đoạn đó. Ba điều kèm theo: đĩa bị mép khung cắt thì cỡ đo được sai tới vài chục phần trăm, đừng bỏ khung chỉ vì thế; hai đoạn tốt cách nhau một chỗ trống thì không được nội suy tư thế hay tốc độ trôi nối qua chỗ trống; và tám phần trăm thời lượng dùng được là đủ để giữ clip.

**Một file có thể chứa nhiều luồng hình.** Có máy ghi thêm luồng xem trước cỡ nhỏ, có file kèm ảnh bìa. Lấy luồng đầu tiên thì có khi stack nhầm bản xem trước; `moonlib.vid` lấy luồng lớn nhất và bỏ ảnh bìa.

**Nhãn xoay trong file là vô nghĩa.** Clip mang nhãn xoay -90 độ. Bỏ qua nó; hướng bắc được tìm bằng cách so với ảnh mẫu.

## Hình học

**Không bám sao thì trường xoay.** Khoảng 4 độ trong nửa giờ. Tỷ lệ cũng đổi ±0,5%. Khớp SIFT giữa keyframe và một frame mốc bắt được cả hai (518/518 keyframe khớp).

**Thị kính gây méo thật.** Bỏ qua méo: sai số 1,5 px; có mô hình méo xuyên tâm: 0,9 px. Nếu dữ liệu không cho thấy méo, `geometry.py` tự bỏ mô hình.

**Tìm hướng bắc phải dựa vào hướng nắng, và ảnh mẫu phải trọn đĩa.** So ảnh mẫu với mọi góc xoay thì đúng khi trăng gần tròn, nhưng sai với lưỡi liềm. Hai mũi của phần sáng luôn nằm gần hai cực, nên hướng nắng đã cho hướng bắc sai không quá 20 độ; ảnh mẫu chỉ còn phải chọn nắng trái hay phải, có lật gương hay không. Bản đầu dùng ảnh mẫu lấy từ một đêm trăng tàn, thiếu nửa phía đông: gặp đêm trăng đang lên thật thì điểm khớp 0,10 so với 0,07, coi như đoán mò, và tên miệng hố lệch cả chục pixel. Bản này dùng ảnh mẫu ghép từ hai đêm (một lên, một tàn), đã khử bóng nắng, rồi xoay theo bình động của đúng đêm quay: ba đêm thật cho 0,45 / 0,44 / 0,24 so với hạng nhì 0,02 / 0,01 / 0,04. Xoay và lật gương ngẫu nhiên 16 lần trên dữ liệu thật đều đúng, sai không quá 0,15 độ. Không có giờ quay thì xem mục ngay dưới. Lưỡi liềm mỏng thì phần có nắng quá ít chi tiết để so với ảnh mẫu: tính hướng Mặt Trời trên đĩa từ giờ quay (`moonlib.sun_side`, đường sáng tối có thể nghiêng tới gần 10 độ so với trục bắc nam) rồi lấy thẳng hướng đó, sai khoảng 5 độ. Cách này không biết được ảnh có bị lật gương không, nên phải nói ra.

**Không biết giờ quay thì phải dò cả bình động.** Mặt Trăng lắc tới 8 độ mỗi chiều, đủ để hướng đúng lẫn hướng sai đều khớp kém như nhau. Clip Canon 7D thật không ghi giờ, quay lúc Mặt Trăng lắc khoảng (6, 5) độ: so với ảnh mẫu không lắc thì ảnh ra lộn ngược 172 độ mà mọi bước vẫn chạy tới cuối. Nay `find_north` thử một lưới bình động rồi dò mịn, và chỉ nhận cặp (hướng bắc, bình động) đặt Mặt Trời gần ngay trên xích đạo Mặt Trăng, vì thật ra nó không bao giờ lệch quá 1,6 độ. Giấu giờ của ba buổi thật rồi dò lại: hướng bắc sai 0,2 / 0,6 / 2,4 độ, bình động sai 1,3 / 0,9 / 5 độ (số cuối là clip iPhone 5s mờ, 20 giây). Nới điều kiện về Mặt Trời ra 6 hay 10 độ thì clip mờ sai tới 7 độ, các clip kia không đổi, nên giữ chặt.

**Đừng tin hẳn giờ trong file.** Clip WMV giả lập không ghi giờ thì thư viện trả về năm 1970: góc pha tính ra 90 độ trong khi thật là 37, thế là nửa đĩa bị coi là phía đêm rồi bị xóa, mà mọi bước vẫn chạy tới cuối. Máy ảnh hết pin đồng hồ cũng ghi giờ sai kiểu đó. Nay `geometry.py` đo góc pha ngay trong ảnh, từ độ sáng giảm dần về phía terminator (78 clip thật và giả lập: lệch trung vị 0,5 độ, chín phần mười nằm trong khoảng -1,5 tới +1,1 độ). Lệch quá 10 độ so với giờ thì bỏ giờ và báo người dùng. Lệch vài độ, như khi máy ghi giờ địa phương thành giờ UTC, thì phép đo này không đủ mịn để phát hiện.

**Frame mốc phải là frame khớp được nhiều điểm nhất với các frame khác.** Chỉ chọn frame có đĩa trọn khung và gần giữa thì có lần trúng một frame nhòe: lưỡi liềm giả lập chỉ khớp được 1 trong 12 keyframe, chọn lại thì khớp cả 12.

**Đĩa lớn hơn khung thì phải ghép nhiều frame mới tìm được hướng bắc.** Một frame chỉ thấy một phần đĩa: so với ảnh mẫu bằng một frame thì lệch 18 độ, và cung rìa chỉ lấy từ một clip nên bán kính cũng sai. Nay `geometry.py` ghép tạm tới 24 frame của mọi clip rồi mới tìm hướng (`Scene.mosaic`), lấy điểm rìa từ 30 frame. Clip giả lập có đĩa cao gấp 1,5 lần khung, quay thành ba clip: hướng lệch 0,2 độ, bán kính 799,6 px (thật là 800), độ sáng sai 1%. Khi ghép ảnh mốc phải chia cho độ phủ thật của từng điểm, không thì chỗ các khung chồng nhau thành dải tối.

**Chỉ một phần đĩa được quay thì hướng nắng cũng phải đo khác.** Lấy giữa cung rìa sáng làm hướng nắng thì kết quả nghiêng hẳn về phía cung được quay: che bớt nửa đĩa của hai đêm thật thì sai tới 64 độ. `sun_fit` tìm cặp (hướng nắng, góc pha) mà phần có nắng tính ra trùng nhất với phần sáng nhìn thấy: sai nhiều nhất 10 độ. Phần quay được mà toàn nắng (đĩa to hơn khung, chỉ quay nửa sáng) thì cặp nào cũng trùng như nhau và hàm trả về một con số bừa, có lần bừa tới mức kết luận oan là đồng hồ của máy sai. Nay gặp trường hợp đó thì không đo: dùng giờ quay, không có giờ thì coi như gần trăng tròn và nói ra.

**Chỗ không clip nào quay tới là một bậc nhảy răng cưa.** Bộ lọc nào chạy qua đó cũng sinh viền, và phần đen bị chấm nhầm là "bóng bệt đen". `merge.py` lấp chỗ trống bằng nền mờ rồi cho ảnh tắt dần trước khi tới mép, bảng kiểm tra bỏ qua phần đó. Vùng đã quay phải tính từ vị trí khung hình, đừng tính từ trọng số stack: phía đêm cũng có trọng số gần 0, và cách ấy từng để lại một vệt sáng giả ở phía đêm. Đã lấp thì phải nhớ là đồ giả: tính cả phần lấp vào phổ thì cả đĩa bị tưởng là mờ hơn thật, tính vào nền trời thì trừ quá tay. `cover` đi theo ảnh từ `merge.py` tới bảng kiểm để bước nào cũng bỏ phần đó ra. Và ngưỡng "đã quay" phải là số cửa sổ thật, đừng lấy phần trăm của chỗ quay nhiều nhất: một góc chỉ có 10 giây vẫn là quay thật.

**Cú giật nằm giữa hai mốc SIFT.** SIFT chỉ chạy trên một phần số keyframe, các keyframe còn lại lấy tư thế nội suy. Tay chạm vào máy một cái là Mặt Trăng nhảy vài chục px giữa hai mốc, và tư thế nội suy sai hẳn. Bước tìm độ dời đáng lẽ phải bắt được, nhưng khung và ảnh mốc cùng bị che bằng mặt nạ phần sáng của ảnh mốc, mà mép của một mặt nạ chung thì lúc nào cũng khớp với chính nó: kết quả luôn là "không dời". Clip iPhone 5s có 14 trong 24 keyframe lệch 10 tới 90 px kiểu đó, không dòng nào báo động, ảnh ra chỉ nhòe và nhiều hạt. Nay mỗi khung che theo phần sáng của chính nó, rồi `Ref.agree` chấm chỗ cũ với chỗ mới và giữ chỗ khớp hơn. Cố tình đặt lệch 15 tới 25 px trên hơn hai mươi buổi thật và giả lập thì khung nào cũng khá lên hoặc giữ nguyên. Clip iPhone: nhiễu từ 1,8 xuống 0,6, độ nhòe từ 5,2 xuống 3,8 px. Dựng lại thành bài giả lập (Trăng nhảy vài chục px rồi đứng luôn ở đó, vài lần mỗi clip) thì bản 1.3 ra ảnh hỏng, giống đáp án 0,57; nay 0,997. Chỗ cần nhìn: dòng "đã căn n/m keyframe" của `calibrate.py`.

**Đĩa chỉ còn một mẩu trong khung thì đừng khớp đa thức.** Đa thức bậc 3 có mười hệ số cho mỗi chiều. Còn hơn hai chục nút có hoa văn thì nó đã văng tới 10 px ở phần đĩa nằm ngoài khung; không còn nút nào thì ra NaN và hỏng luôn các khung sau. Nay dưới 30 nút chỉ khớp phần bậc nhất, dưới 20 nút chỉ dời cả đĩa.

**Khung mốc cũng cần tư thế đúng.** Mọi khung khác căn theo nó, nên tư thế của nó phải đo thẳng chứ không nội suy. Có lần nội suy làm ảnh mốc lệch 18 px so với các tư thế còn lại, và cả buổi quay gần như không khung nào khớp.

**Đa thức căn chạy loạn ở chỗ không có hoa văn.** Phép căn cả đĩa là một đa thức bậc 3, chỉ đúng quanh chỗ có hoa văn để bám. Kính méo mạnh, đĩa sát mép khung thì một điểm lưới ở phía đêm từng bị đẩy đi 593 px. Tệ hơn, `drizzle` lấy tỷ lệ của cả khung từ hai điểm lưới ngoài cùng, nên cả cửa sổ hỏng theo: nhiễu từ 0,9 lên 2,3. Dấu hiệu: hai nửa A và B lệch sáng nhau thành từng khối. Nay `Ref.tame` kéo các điểm ở xa vùng có hoa văn về phép biến đổi phẳng, điểm nằm ngoài khung không góp vào phép khớp, và tỷ lệ lấy trung vị trên các điểm có hoa văn.

**Đỉnh tương quan thấp thì đừng dời theo.** Clip quá tối và nhiều hạt làm phép căn thô bắt nhầm vào nhiễu, dời cả đĩa 30-200 px và làm hỏng luôn ảnh mốc. Căn đúng thì đỉnh từ 0,1 tới 1, bắt nhầm thì dưới 0,03 (`Ref.coarse`).

**Mô hình méo có thể ăn gian.** Phần dư đo sau khi nắn méo sẽ nhỏ đi chỉ vì cả ảnh bị bóp nhỏ. Với video đã căn giữa (PIPP xuất ra, hoặc kính bám sao), đĩa gần như đứng yên nên không có gì cản nó: bán kính ra 184 px trong khi thật là 518. Cách sửa: chia phần dư cho tỷ lệ của phép nắn để luôn tính theo pixel gốc, và bỏ mô hình nếu nó đòi méo trên 15% ở mép.

**Rìa Mặt Trăng là phép thử độc lập cho mô hình méo.** Đĩa ít đi lại trong khung mà vẫn khớp mô hình thì nó bẻ ảnh theo nhiễu: phần dư của điểm khớp giảm, nhưng rìa của clip Canon 550D từ tròn trong 0,24 px thành 0,76 px. Nay rìa kém tròn đi thì `geometry.py` bỏ mô hình.

## Hiệu chuẩn và chọn frame

**Hiệu chuẩn sáng trước, chấm độ nét sau.** Đường cong tông của điện thoại làm frame tối trông nét hơn thật. Chấm trước khi hiệu chuẩn thì thứ hạng clip sai hẳn. Cách tự hiệu chuẩn: cùng một điểm trên Mặt Trăng được quay ở nhiều vị trí khung và nhiều mức sáng, nên tách được đường cong tông, tối góc và độ sáng từng clip (sai số 1,2%).

**Một clip thì không đủ để tự tìm đường cong tông.** Mặt Trăng đi qua ít chỗ quá nên đường cong và tối góc lẫn vào nhau, kéo màu sai theo. Vì vậy `calibrate.py` lấy đường cong đã đo của Note 20 (`assets/tone_note20_video.npz`) làm điểm tựa, rồi sửa nó bằng chính Mặt Trăng (mục ngay dưới).

**Mặt Trăng làm thước đo.** Đường cong Note 20 không đúng cho máy khác: thử trên clip giả lập, máy ảnh ghi chuẩn 709 bị tương phản gắt hơn thật 1,3-1,5 lần ở vùng sáng, file tuyến tính và Log thì lệch hẳn (0,5-1,5 lần). Phép đo từ quãng trôi cho biết hình dạng đường cong nhưng không cho biết bậc tương phản chung, nên không tự sửa được. Mặt Trăng thì ở đâu cũng một mặt ấy: `assets/moon_light.png` là độ sáng mặt đất dựng từ hai đêm thật (một trăng lên, một trăng tàn, hai đêm khớp nhau trong 5-8%), nhân với góc nắng của đêm quay là ra độ sáng phải có. Có bản đồ thì độ dốc đường cong của file tuyến tính và Log về khoảng 1,0 lần so với thật, các máy khác sai dưới 15-20%. Hai cái bẫy: khớp bản đồ chung một lượt với tối góc thì đường cong bị kéo bẹt (độ dốc còn 0,25-0,4), nên phải chỉnh điểm tựa ở vòng ngoài rồi giải lại; và nguyệt thực thì độ sáng không theo góc nắng nữa (lệch bản đồ 20%), nên lệch quá 12% là bỏ, không dùng.

**Mây mỏng che lệch từng phía của đĩa.** Một độ sáng chung cho cả frame không đủ: clip giả lập có mây che bớt tới 60% ra sai số 32% và đường cong tông méo theo, ảnh gắt hơn thật 1,3-1,4 lần. Nay sai số còn trên 5% thì mỗi keyframe có thêm một mặt sáng trơn trên lưới nút (phần chung của mọi frame trả về cho mặt đất và tối góc), và `stack.py` chỉnh tiếp từng frame theo ảnh mốc. Sai số còn 2,3%, độ giống đáp án từ 0,976 lên 0,996. Dùng mặt bậc hai thay cho mặt trơn thì không đủ (còn 15%).

**Mặt Trăng đứng yên trong khung thì không đo được tối góc.** Không có cách nào phân biệt "góc khung bị tối" với "mặt đất tối" nếu cùng một chỗ trên Mặt Trăng luôn nằm ở cùng một chỗ trong khung. Với file SER do PIPP căn giữa (đĩa chỉ xê dịch 9 px), bản đầu bịa ra một bản đồ tối góc chênh hàng nghìn lần và nửa nam của ảnh tối sầm, dù mọi mục kiểm tra khác đều "đạt". Nay quãng đi càng ngắn thì tối góc càng bị kéo mạnh về "không có" (`still` trong `photocal`). Kính bám sao mà tối góc rất mạnh thì lấy từ chỗ chênh với bản đồ Mặt Trăng, nhưng chỉ phần tối đều ra phía mép: độ dốc từ bên này sang bên kia của bản đồ sai tới ±0,2, còn độ cong chỉ sai cỡ 0,06. Clip giả lập có mép đĩa chỉ còn 55%: sai số sáng từ 8,9% còn 3,2%.

**Ràng buộc phải đúng hình dạng của tối góc thật.** Máy gí sau thị kính thì tối góc rất mạnh: tối đi 2-4 lần chỉ trong một bán kính đĩa, gần tròn đều quanh một tâm nằm lệch khỏi giữa khung. Bản cũ phạt độ cong của bản đồ tối góc, tức là phạt đúng thứ phải đo, nên luôn đo thiếu. Thử bằng dữ liệu có đáp án: sáng tối trên Mặt Trăng lệch 15-27% với 8 clip, 18-34% với 3 clip, mà sai số in ra vẫn đẹp. Nay chỉ phạt phần méo khỏi hình tròn và đạo hàm bậc ba: còn 1-2% với 8 clip, 1-12% với 3 clip, 6-17% với 1 clip. Trên đêm thật thì không có đáp án, nhưng hai nửa số clip của đêm A khớp nhau hơn (lệch 7,5-7,9% thay vì 11,1-11,4%), và độ dốc sáng tối giả giữa hai đêm giảm từ 0,35 còn 0,07 mỗi bán kính.

**Mỗi clip một độ dốc riêng.** Điện thoại nhích một chút trên thị kính thì tâm tối góc dời theo; với tối góc dạng parabol, dời tâm chỉ thêm đúng một hàm bậc nhất, nên hai ẩn cho mỗi clip là đủ. Bỏ qua chuyện này thì nửa số clip của đêm A cho kết quả lệch 42%.

**Đưa clip gốc, đừng đưa video đã qua PIPP.** Căn giữa và cắt khung làm mất vị trí của Mặt Trăng trong khung, là thứ công cụ cần để tách méo, tối góc và ám màu.

**Độ sáng riêng cho từng frame: chỉ dùng khi máy thật sự đổi phơi sáng.** Lúc nào cũng cho mỗi frame một độ sáng riêng thì sai số in ra đẹp hẳn (6,6% xuống 1,7%) mà sáng tối trên Mặt Trăng lại lệch hơn, vì ẩn mới nuốt mất phần thông tin tốt nhất để đo tối góc. Không dùng thì clip quên khóa phơi sáng ra một mảng sáng giả (lệch 34-79%). Nay `calibrate.py` đo trước độ sáng dao động bao nhiêu ngoài phần do Mặt Trăng trôi trong khung; trên 2% thì mới thêm ẩn đó, kéo về mức chung theo đúng cỡ dao động vừa đo, và `stack.py` chỉnh lại từng frame theo ảnh mốc. Giả lập phơi sáng tự đổi ±25%: còn lệch 2,5%. Hai đêm thật khóa phơi sáng thì không bị bật nhầm.

**Sai số in ra đẹp không có nghĩa là đúng.** Muốn so hai cách hiệu chuẩn thì so độ sáng từng điểm trên Mặt Trăng với một lời giải tốt đã biết, đừng so sai số.

**Điện thoại bị dời hẳn trên thị kính giữa hai clip thì bản đồ tối góc chung bị vỡ** (sai số 17% ở clip giả lập). Công cụ thấy sai số trên 3%, và mỗi clip có đủ keyframe cùng quãng đi, thì tự tách bản đồ riêng cho từng clip (còn 1,0%). Ít keyframe mà vẫn tách thì ra bản đồ bịa: clip giả lập 16 giây từng có một mảng cháy trắng vì thế.

**Chọn theo giây và theo vùng, đừng chọn từng frame.** Độ nét chỉ dao động 1,3-2% từ frame này sang frame kế, khoảng 6% giữa các giây trong một clip, nhưng tới 1,47 lần giữa các clip và theo vị trí trong thị trường. Vì vậy mỗi vùng của đĩa tự chọn những giây tốt nhất của nó trong toàn bộ clip.

**Đừng chỉ lấy 5-10% nét nhất.** SNR ở chi tiết mịn gần terminator: 6% nét nhất cho 14,6; 50% cộng đều cho 18,7 nhưng nhòe; 50% trộn theo từng tần số với trọng số tối ưu cho 20,9 mà không nhòe. Đó là lý do có các nhóm chất lượng và bước `merge.py`.

**So với AutoStakkert 4.** Trên clip tốt nhất, lấy 5%, độ nét ở chi tiết mịn chỉ bằng 0,25-0,88 so với cách stack nhiều clip theo vùng.

**Hình chèn vào phim: tìm ánh sáng ở chỗ phải tối.** Ảnh tĩnh ghép nhiều mẩu trăng luôn có một mẩu khớp hoàn hảo với ảnh mốc, nên hỏi "có chỗ nào khớp không" thì lọt. Bỏ khung vì nhiều chỗ không khớp thì oan cho những giây Mặt Trăng chìm nửa đĩa vào mép thị kính (đêm A có cả phút như vậy, nửa kia vẫn dùng tốt). Thứ tách được hai loại là phần ánh sáng nằm ở trời hoặc phía đêm (`stray` trong `calibrate.py`): hơn 2000 khung thật dưới 0,05, chỉ hai khung vượt và cả hai là lúc máy bị đụng; ảnh chèn từ 0,16. Phải so với mức thường của chính buổi quay, không thì một ngọn đèn nằm suốt trong khung cũng làm bỏ oan cả clip.

## Stack

**Drizzle 2x là đủ.** Chi tiết thật hết ở khoảng 0,5-0,6 chu kỳ/px; drizzle 3x không thêm gì.

**Hai nửa A/B phải độc lập theo keyframe.** Các frame trong cùng một đoạn giữa hai keyframe dùng chung dữ liệu nén, nên nhiễu của chúng dính nhau. Chia A/B theo đoạn chẵn/lẻ thì hiệu A-B mới là nhiễu thật.

**Co dịch chuyển cục bộ về 0 ở nơi ít kết cấu.** Nếu không, nhiễu của phép đo sẽ biến thành méo.

**Rung giật cả đĩa vượt quá tầm bắt của Lucas-Kanade** (4 px). Đo cú giật bằng tương quan pha ở 1/4 độ phân giải trước, rồi mới căn mịn. Giả lập cầm tay rung tới 60 px: từ hỏng hẳn thành giống đáp án 0,9.

**Khí quyển động mạnh thì frame nào cũng lệch nhiều mà vẫn dùng được.** Ngưỡng loại frame cố định theo px từng bỏ gần hết clip của đêm xấu trời. Nay ngưỡng nới theo mức lệch chung của chính cửa sổ đó, có trần.

**Phía đêm cũng phải có dữ liệu.** Chỗ không có gì để chấm độ nét thì lấy theo nút gần nhất chấm được. Để trống thì phía đêm lộ một mép lởm chởm khi kéo sáng, và hai mũi lưỡi liềm bị cụt.

**Mép khung hình phải tắt dần theo pixel, không theo nút lưới.** Trọng số đặt ở các nút cách nhau 32 px, còn mép an toàn lại co theo cỡ khung (40 px ở 4K, 20 px ở 1080p, 11 px ở máy quay 576 dòng). Khung nhỏ thì trọng số chưa kịp về 0 đã tới mép, số khung cộng vào đổi đột ngột và để lại một vạch thẳng nghiêng đúng bằng góc xoay của khung. Clip Handycam thật, lúc Mặt Trăng trôi dần qua mép trên, có vạch này mà mọi mục kiểm tra vẫn đạt. Nay `drizzle` cho trọng số tắt dần trong 20 px cuối ở phía bị mép khung cắt. Muốn soi lỗi loại này thì nhìn ảnh stack chưa làm nét đã lọc lấy chi tiết nhỏ và kéo tương phản lên 15-20 lần: đường thẳng nào cũng đáng ngờ, vì trên Mặt Trăng hầu như không có đường thẳng.

## Rìa Mặt Trăng

**Điện thoại vẽ thêm một vòng sáng giả ở rìa.** Sáng hơn thật 1,2-2,3 lần trong khoảng 5 px. `merge.py` đo vòng này theo từng góc rồi chia bỏ, sau đó phản chiếu mặt đĩa ra ngoài trước khi lọc, và cuối cùng mới đặt mặt nạ mềm. Ở hai mũi của lưỡi liềm ánh sáng quá yếu, không đo được vòng này, nên công cụ để nguyên chứ không đoán. Gần trăng tròn thì ngược lại: cả vòng rìa đều sáng, nên vòng giả phải được sửa ở cả hai nửa chứ không chỉ phía có nắng, và mặt nạ cũng phải bám biên thật ở cả vòng. Bản cũ dùng mặt nạ rộng cho nửa kia nên đêm rằm có hai cái khấc nhỏ ở chỗ hai kiểu mặt nạ gặp nhau.

**Mặt nạ phải kéo tới cả hai cực.** Nếu chỉ che cung rìa sáng thì ở cực còn lại một thềm xám.

**Mọi khoảng cách ở rìa phải tính từ rìa đo được, đừng tính từ bán kính danh nghĩa.** Đĩa trong ảnh cộng dồn thường lệch tâm 1-2 px video so với tâm lưới. Mặt nạ của bản 1.3 có thêm một lớp cắt mềm đặt cứng ở "bán kính + 3 px"; phía nào đĩa nhô quá mốc đó thì rìa bị xén mất tới 2 px và nhòe gấp đôi (rộng 2,3 px thay vì 1,2). Mọi mục kiểm đều đạt, nhìn cả ảnh cũng không thấy, chỉ lộ khi đo độ rộng của rìa theo từng góc và so vị trí rìa trong ảnh với rìa thật. Nay `Limb.circle` khớp một đường tròn vào phần rìa sáng đo được và mọi thứ tính từ đó. Chỗ không đo được rìa (trong bóng Trái Đất, cung không ai quay tới, phía đêm) cũng lấy theo đường tròn này: số đo ở đó là rác, có khi lệch hơn chục px. Phân biệt rác với rìa thật bằng độ sắc (rìa thật chuyển từ sáng sang tối trong vài px, rác nằm trong quầng sáng thoai thoải), đừng bằng độ lệch: bản sửa đầu tiên bỏ mọi chỗ lệch quá 6 px, thế là đỉnh đĩa của Trăng thấp bị ép dẹt, vốn lệch thật tới 8 px, có một cái khấc.

**Ở hai mũi trăng, đường bao phải bắc qua khe hẹp.** Quanh hai cực, rìa là một dãy núi sáng xen khe tối. Đường bao đi theo từng khe rồi được làm mượt thì gọt mất sườn núi sáng hai bên: ảnh đêm A dựng bằng bản 1.3 có một vết lõm ở mũi bắc mà dữ liệu cộng dồn không hề có. Nay khe hẹp dưới 3 độ được bắc thẳng qua và núi được nhô cao tới 8 px. So với đáp án trên 16 buổi giả lập, phần địa hình thật bị xén ở hai mũi giảm một nửa. Muốn thấy lỗi kiểu này thì đặt ảnh cạnh dữ liệu cộng dồn (`raw` trong `sharp.npz`) ở 400%, đừng chỉ nhìn riêng ảnh.

**Đừng dùng mặt nạ 0/1 (`D < 0`) trong phép tính nào còn hiện ra ảnh.** Ở rìa sáng, vết cắt nằm đúng giữa mặt nạ mềm nên bị che. Ở hai mũi tối, mặt nạ mềm rộng hơn biên đĩa vài px, nên vết cắt lộ ra thành một đường răng cưa mảnh song song với rìa, cao tới 8/255. Lỗi này từng nằm trong bước tương phản của `render.py`. Cách sửa: dùng thẳng mặt nạ mềm `s.mask`.

**Làm mờ để tính tương phản cục bộ phải chuẩn hóa trong đĩa.** Nếu để trời đen lọt vào phép làm mờ, rìa sẽ có quầng sáng.

**Bảng kiểm đạt hết mà rìa vẫn mờ.** Người dùng nhìn ra ở đêm B; đo lại thì có hai lỗi của công cụ, phần còn lại là do nguồn.

- *Trộn khung sai hướng* (`merge.py`). Rìa thường nằm xa điểm nét của ống kính, ở đó khung kém chỉ nhòe theo hướng từ tâm ra rìa: nhóm kém nhất gần như mất hết chi tiết theo hướng này (0,00-0,17 so với nhóm nét nhất) nhưng còn 0,56-0,68 theo hướng kia. Bản cũ coi là nhòe đều mọi hướng, nên trộn xong thì hướng nhòe chỉ còn 0,65, còn hướng kia bị cộng dư thành 1,55 và hiện ra thành sọc. Đo riêng từng hướng thì cả hai về 0,97-1,01, nhiễu ở rìa từ 0,66 lên 0,70.
- *Làm nét thiếu ở rìa* (`sharpen.py`), dính cả hai đêm. Ô ở rìa chứa đường nối giữa mặt đĩa thật và phần phản chiếu bên ngoài. Nếp gấp đó rất sắc nên cả ô bị tưởng là đã nét: đường truyền ở 0,2 chu kỳ/px tính ra 0,99 trong khi thật khoảng 0,32. Kết quả là chi tiết ở rìa chỉ được làm rõ bằng 0,64-0,77 lần trong đĩa. Nay chỉ đo trên mặt đĩa thật, và `check.py` có mục "làm nét ở rìa" để canh.
- *Nguồn.* Rìa sáng đêm B chỉ được thấy nét trong 34% thời gian quay, đêm A 94%. Mép đĩa trong những khung tốt nhất của đêm B vẫn rộng 1,6-3,7 px, đêm A 0,7-1,0 px. Phần này không thuật toán nào lấy lại trọn được; `capture.py` in ra số phần trăm đó.

**Ống kính nhòe theo một hướng, và gỡ được một phần.** Sau hai sửa đổi trên, phần đỉnh của ảnh đêm B vẫn mềm và người dùng tưởng đã tới giới hạn. Đo ra thì không phải mềm đều mà bị kéo dọc: điểm sáng nhỏ thành vệt cao 5 px, rộng 2 px. Ngoài vùng nét ở giữa khung, ống kính làm nhòe mọi thứ theo hướng từ tâm ra; càng xa càng nặng.

- *Cách đo* (`lens.py`): cùng một điểm trên Mặt Trăng đi qua nhiều chỗ trong khung, nên so nó với chính nó thì địa hình tự triệt tiêu, chỉ còn ống kính. Mỗi giây một keyframe là đủ; hai nửa dữ liệu độc lập khớp nhau 0,84-0,94. Hoa văn nhòe cố định trong khung suốt buổi. Mô hình tròn quanh một tâm chỉ giải thích được một nửa, nên công cụ dùng lưới tự do.
- *Cách gỡ* (`sharpen.py`): nâng hướng nhòe lên ngang hướng nét của chính vùng đó, trước khi làm nét như thường. Ở đỉnh đêm B chi tiết theo chiều dọc rõ hơn 1,4 lần. Đêm A không đổi gì vì vùng nét trùm cả đĩa.
- *Giới hạn.* Phép thử có đáp án: lấy rìa phải (vốn nét) nhưng chỉ dùng những giây nó nằm ngoài vùng nét, gỡ nhòe rồi so với bản đầy đủ. Chi tiết theo hướng nhòe từ 7 px trở lên giống đáp án 0,86-0,99 và lấy lại đủ độ lớn; dưới 5 px chỉ còn giống 0,0-0,4, tức là đã sai chỗ. Bản đầu khuếch đại cả phần sai đó nên sinh vạch song song với rìa. Hai nửa A/B không phát hiện được lỗi này vì cả hai cùng nhòe giống nhau. Nay chỗ nào độ nét theo một hướng còn dưới khoảng 0,2 thì để yên.
- *Ít dữ liệu thì sao.* Ảnh từ một clip 83 giây của đêm A, so với ảnh từ cả 14 clip: có bước này thì độ lớn chi tiết 4-8 px từ 0,68 lên 0,73 (gần rìa 0,78 lên 0,84), độ giống giảm không quá 0,005, tức là gần đủ hơn mà không thêm thứ lạ. Mặt Trăng đứng yên trong khung, hoặc cả buổi chỉ có 40 giây, thì phép đo chỉ còn là nhiễu: hai nửa dữ liệu lệch nhau 0,6-0,7 thay vì 0,02-0,08, và từng nâng oan tới 1,4 lần. Nay `lens.py` tự chấm bằng chính độ lệch đó, không đạt thì `sharpen.py` bỏ qua bước này.

Đã nghi mà đo ra không phải: khung bị mép đĩa kéo lệch khi căn. Ghép riêng từng giây trong 12 giây nét nhất rồi so với nhau thì chỉ lệch 0,05-0,11 px ở sát rìa, 0,02 px sâu bên trong.

**Đừng thu hẹp dải 15 px làm nét nhẹ ở sát mép.** Thu còn 7-10 px thì gần như không thêm chi tiết, chỉ lộ thêm vạch song song với rìa.

## Làm nét

Đã thử và hỏng:

- **Wiener tuyến tính áp thẳng:** bóng miệng hố ở terminator bị viền đen kép, lõi xám ở giữa; rìa có vệt song song.
- **Richardson-Lucy có điều hòa TV** (25-200 vòng, λ 0,002-0,012): sinh các đốm đen.

Cách dùng được (`sharpen.py`): Wiener theo từng ô với độ nhòe đo từ chính dữ liệu, khử nhiễu bằng nhiễu đo từ A-B, rồi **nén phần thêm vào theo biên độ**: cạnh vốn mạnh được thêm ít, chi tiết mờ được thêm gần đủ. Phần thêm trái dấu với độ lồi lõm của ảnh là ringing nên bị giảm. Bóng tối và dải 15 px video sát rìa làm nét nhẹ hơn.

**Độ mờ của stack phải đo so với phổ thật của Mặt Trăng, đừng giả định phổ là đường thẳng.** Cách cũ coi công suất chi tiết giảm đều theo lũy thừa của tần số, phần hụt thêm là do mờ. Nhưng địa hình Mặt Trăng không như vậy: chỗ chi tiết lớn (dưới 56 chu kỳ trên một bán kính) dốc hơn hẳn, vì đó là ranh giới biển và cao nguyên. Hậu quả: ảnh rất mờ thì tưởng còn nét (đo f0 = 0,177 trong khi thật là 0,100), đĩa nhỏ và nguyệt thực thì ngược lại (làm nét quá tay 1,4-1,6 lần). Nay `sharpen.py` so với phổ tự nhiên đo từ hai đêm thật (`NATURE`), và giải chung một lượt mức, độ dốc, độ mờ và quầng nét do máy tự thêm. Trên 22 clip giả lập có đáp án: ảnh mờ rõ hơn 1,5-2 lần, nguyệt thực từ gắt 1,5 lần về 1,0-1,2, còn cảnh thường gần như không đổi.

**Đừng đo độ mờ riêng cho từng ô.** Nghe hợp lý vì kính nhòe không đều, nhưng thử với clip giả lập mờ đều khắp nơi thì bản đồ "độ mờ" chỉ chạy theo loại địa hình: biển phẳng bị coi là nhòe rồi bị nâng quá tay, cao nguyên bị coi là nét sẵn nên làm nét thiếu. Nay cả đĩa dùng chung một độ mờ; phần nhòe có hướng của ống kính thì do `lens.py` đo bằng cách khác (so cùng một chỗ khi nó nằm ở giữa khung và ở mép khung). `lens.py` cũng không biết được phần nhòe đều mọi hướng, chỉ biết phần nhòe có hướng.

**Ô nằm ở phía đêm và dải tần toàn nhiễu phải bỏ ra khi đo.** Tính cả vào thì lưỡi liềm và cảnh nhiễu bị đo sai độ mờ: ở tần số cao nhiễu làm phổ nằm ngang, trông như ảnh rất nét. Chỉ đo tới chỗ tín hiệu còn gấp 1,5 lần nhiễu.

Đổi `--strength` 0,6 / 1,0 / 1,5 / 2,5 trên đêm A thì vọt quá cạnh là 6 / 12 / 18 / 32 trên thang 255 và viền kép 0,4 / 1,3 / 2,8 / 6,4%. Bản Wiener thô: 47 và 7,3%.

**Độ mạnh mặc định chọn theo đáp án, không theo mắt.** Khi mới đổi cách đo độ mờ, chi tiết nhỏ nhất (2-4 px) trên clip giả lập chỉ bằng 0,75-0,85 lần đáp án, và chỗ nắng cao trông mềm nhất: ở đó không có bóng, chi tiết chỉ chênh vài mức sáng nên bị nén theo. Nay nâng chung 1,25 lần, chỗ nắng cao trên 35 độ thêm 1,5 lần nữa: độ lớn chi tiết về 0,9-1,05 mà độ giống đáp án không giảm. Trước khi sửa, một người chấm mù chê nửa sáng của đêm B "sữa và mềm"; sau khi sửa thì hết.

**Vùng nắng cao còn cần thêm một chút ở bước dựng ảnh.** Đúng với đáp án rồi mà đặt cạnh vùng terminator thì nó vẫn trông mềm, vì ở đó không có bóng. Tăng `--strength` ở đó không ăn thua: phần thêm vào bị nén nên chi tiết cỡ 4-8 px chỉ hơn 3% mà viền kép vượt ngưỡng. `render.py` nâng tuyến tính dải 3-12 px lên 1,15 lần, tắt dần khi nắng thấp dưới 35 độ và hết hẳn ở 12 độ. Đo trên ảnh cuối: nhiễu thêm 4%, vòng quanh hố và viền kép không tăng.

**Vùng biển trông mịn như sáp là do nguồn, không phải do khử nhiễu ở đây.** Hai model chấm ảnh đều nghi bước khử nhiễu. Thử tắt gần hết khử nhiễu trên đêm A thì ảnh không đổi tới mức nhìn ra: nhiễu còn lại chỉ 0,37/255. Điện thoại đã tự khử nhiễu và bộ nén video đã bỏ chi tiết mờ của vùng biển trước khi tới công cụ này.

Đích làm nét từ 0,45 tới 0,70 chu kỳ/px trông gần như nhau khi xem ở 100%. Nếu ảnh chưa đủ nét thì vấn đề nằm ở dữ liệu, không phải ở tham số này. Nó chỉ khác rõ ở vòng mờ quanh hố nhỏ, nói ngay dưới đây.

**Vòng đồng tâm mờ quanh các hố sáng nhỏ.** Gợn cách nhau khoảng 3,7 px (lưới 2x), cao chừng 1/255, chỉ thấy khi phóng từ 250% và kéo tương phản. Ảnh stack chưa làm nét gần như không có, nên đây là lỗi do bước làm nét. Có lẽ quanh điểm sáng đã có sẵn những gợn rất yếu rồi bị khuếch đại khoảng 10 lần; chỗ này mới là suy đoán. Bảng dưới đo ở bản 1.0, khi đích mặc định còn là 0,58; tính vòng bằng % độ sáng của hố, trung vị 40 hố trên nền phẳng (dao động khoảng ±0,2 giữa các lần đo):

| Cách | Vòng | Chi tiết nhỏ nhất còn lại |
|---|---|---|
| Không làm gì | 2,5% | 1,00 |
| `--strength 0.7` | 2,4% | 0,94 |
| `--ft` 0,50 / 0,45 / 0,40 | 2,1 / 1,7 / 1,3% | 0,97 / 0,94 / 0,91 |
| Nâng trần độ lợi từ 14 lên 40 | 2,1% | 0,99 |
| Bỏ mọi gợn yếu quanh hố đứng riêng, không xét nền | 0,4% | 0,87 |
| Bỏ gợn yếu quanh đỉnh mạnh nếu nền sát hố phẳng | 1,2% | 0,98, nhưng xóa nhầm chi tiết thật trên cao nguyên |
| **Như trên, thêm điều kiện cả khu vực 44 px phải phẳng (`--ring 1`, mặc định)** | 1,4% | 1,00 |
| Như dòng trên, `--ring 1.5` | 1,1% | 1,00 |
| Lọc cắt cụt tần số (bản hỏng để đối chứng) | 5,2% | 1,02 |

Từ bản 1.3, điểm nằm sát bờ biển được xét theo phía phẳng hơn (khu vực 44 px lệch hẳn về một phía), vì vòng quanh các hố ven bờ trước đây bị bỏ sót, và `--ring 1` mạnh bằng `--ring 1.5` cũ: vòng còn 1,1% ở đêm A và 1,0% ở đêm B, độ giống đáp án không đổi.

Điều kiện "cả khu vực phẳng" là mấu chốt, vì trên cao nguyên không phân biệt được vòng với địa hình thật. Nhờ nó mà chỉ 2% diện tích đĩa bị đổi quá 0,5/255. Cái giá: gờ thật nằm sát một chuỗi hố nhạt đi một chút, ví dụ ở (352, 1196) tối đa 4/255. Vòng quanh hố trên nền gồ ghề vẫn còn, chỉ hạ `--ft` mới bớt. `--ring 0` tắt hẳn bước này.

Từ bản 1.3 đích mặc định thấp hơn một chút và đáp ứng thoải dần về 0 trước chỗ bị cắt, thay vì rơi gấp: ở cùng độ mạnh, viền kép giảm một phần ba và vòng quanh hố giảm gần một nửa. Đừng hạ thêm nữa cho sạch: hạ đích còn 0,82 rồi 0,72 lần thì ở clip giả lập độ giống đáp án của chi tiết nhỏ nhất tụt từ 0,94 xuống 0,92 rồi 0,90.

## Màu

**Ở video 4:2:0, đo lệch kênh bằng cách căn R với G với B là vô nghĩa.** Chi tiết của cả ba kênh đều lấy từ Y nên phép căn luôn ra 0. Phải hồi quy màu theo gradient độ sáng.

**Ám màu theo vị trí khung chỉ tách được khi dữ liệu cho phép.** Để tự do thì ít clip là hỏng ngay; ràng buộc bằng một con số cố định thì hỏng luôn cả bộ đủ clip. Cách đang dùng: hướng nào dữ liệu gần như không tách nổi thì kéo về 0 (`RIDGE` trong `chroma.py`). Sai số bản đồ màu nhờ đó giảm từ 0,041 xuống 0,012 với 2 clip, từ 0,083 xuống 0,005 với 3 clip, từ 0,033 xuống 0,002 với 5 clip.

**Chỉ trục đỏ-xanh dương là khoáng vật.** Trục lục-tím đi theo độ sáng, bỏ hẳn.

**Tắt màu theo độ cao Mặt Trời, đừng tắt theo độ tối.** Tắt theo độ tối làm biển Tĩnh Lặng mất màu xanh.

**Muốn có màu thì Mặt Trăng phải di chuyển trong lúc quay.** Cân bằng trắng của điện thoại nhảy theo từng clip (tới ±15% ở kênh đỏ), nên công cụ phải để mỗi clip một hằng số riêng, và hằng số đó nuốt luôn phần ám màu bậc nhất. Chỉ quãng Mặt Trăng đi trong một clip mới nói lên phần còn lại. 14 clip dài 1-3 phút: sai số ±0,004; 30 clip dài 3-24 giây: ±0,014.

**Cao nguyên ngả xanh dần về phía terminator** (khoảng -0,015 trên thang s ở độ cao nắng 6-8 độ, hết ở 16 độ). Đó là do góc nắng, trừ đi chứ đừng tắt màu.

**Cặp màu giả cam/xanh quanh vật nhỏ rất sáng hoặc rất tối** (Aristarchus, Menelaus, Proclus, Grimaldi). 23 trong 25 vật sáng nhất lệch cùng một hướng, nên đây là lỗi quang học chứ không phải địa chất. Lấy màu trung bình cả cụm thì hết. Riêng Copernicus: độ lệch không đi theo sai số từng clip nên giữ lại, coi là có thể thật.

**Độ đậm là chuyện thẩm mỹ, không phải chuyện nhiễu.** Tín hiệu màu lớn hơn nhiễu khoảng 5 lần ở mọi cỡ chi tiết. Hệ số khoảng 24 làm cao nguyên cam gắt; 13-14,5 có trần mềm là mặc định.

## Tông và xuất file

**Trời tối đều mà không mất bóng:** trừ lớp sáng tán xạ mỏng phía đêm (có trần), đừng kéo điểm đen lên. Mức trần phải đi theo độ sáng thật ở vùng nắng 2-4 độ: dùng trần cố định thì clip 1080p tối hơn bị mất 22% diện tích vùng đó, trần tự chỉnh còn 14%. Giảm tương phản không cứu được bóng đã bị trừ mất. Trăng tròn và nguyệt thực thì không có vùng nắng 2-4 độ nào để đo, mà cũng không có phía đêm nào cần làm sạch: khi ấy gần như không trừ. Bản cũ trừ theo trần cao nhất, và phần đĩa trong bóng Trái Đất chỉ còn thấy được nhờ may: số đo rìa sai làm công cụ tưởng có vùng nắng xiên ở đó. Sửa xong số đo rìa thì phần ấy đen kịt, lúc đó lỗi này mới lộ.

**Hoa văn li ti trong bóng rất sâu.** Kéo sáng ảnh đêm B lên 8 lần thì đáy các hố còn tối lộ ra lưới chấm cách nhau 2-3 px, cao 1-6/255: video 8-bit làm tròn mức sáng ở vùng tối, cộng hàng trăm frame vẫn không hết. Nay chỗ nào cả lân cận đều tối dưới khoảng 15/255 thì được làm mượt nhẹ trong ánh sáng tuyến tính (`deveil`), đỉnh núi lẻ bắt nắng thì giữ nguyên.

**Làm mượt bóng thì phải đứng xa mép bóng.** Bản đầu của bước làm mượt ở trên chạy cả ở sát mép: ánh sáng loang vào trong bóng, chừa lại một vạch đen mảnh ở giữa, thành viền kép quanh mọi miệng hố gần terminator. Bảng kiểm vẫn báo đạt hết, vì mục "viền kép" đo trước bước tông. Nay có mục "vạch đen sát mép bóng" đo trên chính ảnh cuối: bản tốt 2-3%, bản lỗi 8-17%, làm nét quá tay (`--strength 2.5`) 7%.

**Nén vùng sáng thì nén nền, đừng nén từng điểm ảnh.** Kéo cong thẳng từng điểm ảnh làm chi tiết trong lõi Aristarchus, Tycho và các tia sáng chỉ còn 20-70% độ tương phản. Tách ra nền mờ rồi chỉ nén nền: chi tiết ở những chỗ sáng nhất rõ hơn 1,1-1,8 lần mà mức sáng cao nhất không đổi.

**Thu nhỏ bằng Lanczos có thể vọt lên 255** dù ảnh gốc không cháy. `render.py` chặn ở 0,984.

**Không bao giờ ghi đè ảnh cũ.** `render.py` từ chối ghi đè nếu không có `--force`.

## Lỗi lập trình đã gặp

Đọc phần này trước khi sửa `scripts/`.

- `cv2.phaseCorrelate(a, b, window)` ghi đè lên a và b. Nhân cửa sổ trước rồi gọi không có tham số window.
- Sobel đánh giá thấp gradient của chi tiết nhỏ, làm Lucas-Kanade hội tụ sai. Dùng đạo hàm 5 điểm.
- `cv2.resize` kẹp giá trị ở mép lưới, làm pixel dồn thành vệt ở mép vùng drizzle. Dùng hàm có ngoại suy (`moonlib.tiles_at`).
- Vùng cắt có số hàng lẻ làm lệch tỷ lệ khi thu nhỏ một nửa.
- Dấu của Lucas-Kanade: ở đây ảnh(x) = mốc(x - d).
- NaN lọt vào bảng hạng làm cả cửa sổ bị bỏ.
- Clip vài giây có thể không còn keyframe nào dùng được ở bước màu. Mọi vòng lặp "theo từng clip" phải chịu được danh sách rỗng.
- Hệ phương trình có ẩn không được dữ liệu nào chạm tới thì suy biến; thêm một lượng rất nhỏ vào đường chéo.
- Trên Windows, script dùng nhiều tiến trình phải có `if __name__ == '__main__':`.
- `cv2.imwrite` không ghi được đường dẫn có dấu tiếng Việt; dùng `moonlib.imsave`.
- Tọa độ khung đã chuẩn hóa rồi lại bị chia lần nữa làm ám màu ra đúng 0,0%. Một mô hình báo "không có hiệu ứng gì" thì nghi đơn vị trước khi mừng.
- `np.exp` tràn số khi màu quá lệch; chặn số mũ trước khi tính.
- NumPy mở đủ số luồng CPU cho mỗi lần giải hệ phương trình. Bốn tiến trình cùng làm việc đó thì giành nhau CPU: bước 25 giây thành hơn 4 phút. Hệ nhỏ thì đặt `OPENBLAS_NUM_THREADS` trước khi nạp numpy, như đầu file `lens.py`.

## Cách tự kiểm tra

- **Clip giả lập chỉ có những khó khăn mình đã nghĩ tới.** 73 kịch bản đều đạt, vậy mà sáu clip thật tải trên mạng làm lộ hơn chục lỗi, trong đó có ảnh ra lộn ngược và hơn nửa số khung căn trượt. Clip giả lập nào cũng tốt từ giây đầu tới giây cuối, có Mặt Trăng trọn khung và lắc đúng như một đêm đã biết; clip thật thì không. Lỗi tìm ra từ clip thật thì dựng lại thành bài giả lập để lần sau khỏi tái phát.
- **Dữ liệu giả lập phải đi đúng đường máy thật đi, và thước đo phải nhạy với đúng lỗi đang tìm.** Phép thử HDR đầu tiên chỉ đổi thang của kênh màu rồi so màu trung vị; mà màu trung vị luôn được neo về một chỗ, nên bản nào cũng "khớp trong 0,001" dù gam màu sai. Làm lại clip từ ánh sáng tuyến tính và so độ đậm nhạt của cả bản đồ màu thì mới thấy.
- **Muốn biết công cụ gỡ nhòe hay vẽ thêm thì làm phép thử có đáp án.** Lấy một vùng đã có ảnh nét, cố ý chỉ dùng dữ liệu kém của vùng đó, xử lý rồi so với ảnh nét theo từng cỡ chi tiết và từng hướng. So hai nửa A/B không thay được: lỗi có ở cả hai nửa thì hai nửa vẫn khớp nhau.
- **Đo ở giữa đĩa thì không thấy lỗi ở rìa.** Độ mờ, nhiễu, chi tiết nhỏ nhất đều lấy trung vị các ô bên trong, nên tấm ảnh rìa mờ vẫn đạt hết. Đặt ô rìa cạnh ô trong đĩa của chính ảnh đó, rồi cạnh ô rìa của một đêm khác.
- Viền kép, vệt giun và cặp màu giả **chỉ lộ ở 100-250%**, nhìn cả ảnh thì không thấy. Vòng mờ quanh hố nhỏ thì phải phóng 250-500% và tăng tương phản.
- **Câu hỏi soi ảnh chỉ bắt được lỗi đã biết.** Vòng mờ quanh hố nhỏ từng lọt qua vì không có số đo nào và không có câu hỏi nào nhắc tới nó; một model khác làm lại cùng dữ liệu mới nhìn ra. Vì vậy phải nhìn thêm một lượt không theo câu hỏi, và khi tiện thì nhờ một model khác soi lại.
- **Soi cả hai mũi tối, và kéo sáng vùng tối lên.** Đường răng cưa nói ở mục Rìa Mặt Trăng lọt qua mọi lượt kiểm tra vì các ô soi chỉ nhắm rìa sáng; nó chỉ hiện ra khi kéo sáng vùng tối gần mũi phía nam. Muốn soi hết một lượt thì trải cả vòng rìa thành dải (ngang là góc, dọc là khoảng cách tới biên) bằng `cv2.remap`.
- Đo một lỗi lặp lại quanh nhiều vật thì đo từng vật rồi lấy trung vị. Cộng trung bình nhiều hố thì các vòng triệt tiêu nhau; lấy trung bình theo góc thì hố bên cạnh bị tính nhầm là vòng, nên `check.py` chia 8 múi quanh hố rồi lấy trung vị.
- So một ảnh dựng bằng cách khác với `W` hiện tại thì phải căn hai ảnh trước. Hai ảnh lệch lưới 2-6 px thì đo thẳng ra vòng 0,4/255 thay vì 1,0.
- Chỉ đo tương quan hai nửa trên những ô có đủ dữ liệu, nếu không con số bị kéo xuống giả tạo.
- **Lấy mẫu thưa thì phải chia lại hai nửa.** Hai nửa A/B từng được chia theo số thứ tự keyframe chẵn hay lẻ. Khi `--limit` lấy rải đều mà bước nhảy gần bằng số chẵn (24 phút lấy ra 2 phút là cứ 12 giây một lần) thì cả đoạn dài của một clip rơi vào cùng một nửa, và hiệu A-B lẫn luôn khác biệt giữa các clip. Bản 2 phút vì thế báo nhiễu 0,64 trong khi thật là 0,56, và bị chấm "XEM LẠI" oan. Dấu hiệu nhận ra: thêm gấp đôi dữ liệu mà nhiễu không giảm. Nay hai nửa xen kẽ trong số cửa sổ thật sự dùng.
- **Nhiễu sau khi làm nét không nói được dữ liệu nhiều hay ít**, vì đích làm nét (ft) tự hạ xuống khi dữ liệu ít. So hai lượng dữ liệu thì xem chi tiết nhỏ nhất (`check.py --resolution`), hoặc đo nhiễu trên ảnh stack chưa làm nét.
- **Thước đo tính bằng pixel thì phải co theo cỡ đĩa.** Mục "vòng sáng ở rìa" đo ở những khoảng cách cố định tính bằng px, nên với đĩa rộng 250-500 px nó đo lạc vào mặt đất và chê oan sáu kịch bản. Co theo bán kính thì hết.
- **Chạy tới cuối và ra ảnh đẹp chưa chắc là đúng.** Ảnh iPhone 5s trông ổn và bị ghi là "còn hạt vì chỉ có 20 giây", trong khi thật ra hơn nửa số khung căn trượt. Số nào kém hẳn mà lý do chỉ là phỏng đoán ("chắc tại nguồn") thì phải đo lý do đó.
- **Hai lỗi có thể che nhau.** Sửa đúng một chỗ mà chỗ khác hỏng đi thì chưa chắc bản sửa sai; có khi nó vừa làm lộ một lỗi khác. Vì vậy sửa xong phải chạy lại trọn bộ kịch bản, đừng chỉ chạy ca vừa sửa.
- **Khớp với nhau chưa phải là đúng hình.** Ảnh giả lập có cú chạm tay của bản 1.3 bị kéo méo hẳn, thêm một cung bóng ma ngoài rìa, vậy mà keyframe nào cũng khớp ảnh mốc và bảng kiểm không báo gì về hình dạng: mọi khung cùng khớp vào một ảnh mốc đã méo. Nay mục "hình đĩa" đo xem rìa sáng của ảnh cuối có nằm trên vòng tròn hay không: hơn một trăm ảnh tốt lệch 0,2 tới 1,3% bán kính, ảnh hỏng kia lệch 8%.
- **Mục kiểm báo hỏng phải phân biệt được lỗi xử lý với giới hạn của nguồn.** Mục "làm nét ở rìa" từng báo HỎNG (0,71 lần) với clip iPhone, vì hơn nửa rìa chỉ còn nhiễu nên không có gì để làm nét. Nay chỉ chấm ô có tín hiệu gấp đôi nhiễu: clip đó 0,98 lần, còn ảnh cố tình làm mờ rìa như lỗi cũ vẫn bị bắt (0,72).
- **Nhờ model khác đọc code cũng tìm ra lỗi thật.** Hai model đọc phần code mới của bản 1.4 qua hai lượt, nêu tổng cộng 26 điều khác nhau; phần lớn là lỗi thật ở những trường hợp chưa có bài thử nào chạm tới, và đã sửa. Một điều ghi là "chắc chắn" hóa ra không phải lỗi. Vì vậy điều nào cũng phải đối chiếu với code hoặc dựng lại bằng một ca thử trước khi sửa. Ngược lại, lỗi xén rìa ở mục Rìa Mặt Trăng thì cả hai model đều không thấy, vì nó nằm ở đoạn code cũ: chỉ lộ khi đặt hai ảnh cạnh nhau ở 400%.
- **Nhờ model khác chấm mù thì gửi hai lượt, đảo thứ tự hai ảnh.** Ở đây hai model có lúc chấm ngược nhau. Lời chê đúng thì dùng làm hướng đi tìm, rồi đo lại bằng clip có đáp án trước khi sửa: chê "nửa sáng mềm" đo ra đúng và đã sửa, chê "khử nhiễu quá tay" đo ra sai và để nguyên.
- Ngưỡng "đạt" trong `check.py` được đặt bằng một ảnh tốt và một ảnh hỏng đã biết. Thêm mục kiểm tra mới thì cũng phải thử trên cả hai, nếu không nó sẽ chê oan hoặc cho qua hết.
- Lời khuyên kiểu "lỗi này thì chỉnh núm kia" cũng phải chạy thử. Hai dòng trong bảng triệu chứng của `SKILL.md` từng sai cho tới khi được thử thật.
- Sửa công cụ xong thì chạy lại trên một đêm đã làm tốt và so với kết quả cũ, từng số một. Cách này đã bắt được lỗi đơn vị ở phần màu mà nhìn ảnh không thấy. Vì vậy nên giữ lại thư mục làm việc của một đêm tốt.
- Khi một mô hình nói khác hai phép đo độc lập, tin phép đo. Đã có lần kết luận vội rằng màu ở Copernicus là lỗi quang học; đo riêng từng clip cho kết quả ngược lại.
- **Model hay báo đã nhìn những tờ chưa mở.** Trong hai lần chạy thử bằng model khác, một lần báo cáo kể hai vùng mà nhật ký cho thấy chưa hề mở. Vì vậy ghi chép phải liệt kê tên file ảnh đã mở.
- **Đừng biến dòng thông tin thành lỗi.** Một model thấy "lệch so với điểm tựa 38%" ở bước hiệu chuẩn thì tưởng hỏng và chạy lại với `--tone none`, trong khi đó là số bình thường của dữ liệu tốt. Cái cần xem ở bước này chỉ là sai số quang trắc.
