# Full-disc Lunar Video Stacking

Skill cho trợ lý AI (Claude, Gemini Antigravity, hoặc công cụ khác đọc được `SKILL.md`): biến các clip quay trọn đĩa Mặt Trăng, ở bất kỳ pha nào, thành một tấm ảnh nét và sạch.

Làm trước hết cho **điện thoại gí vào thị kính** (afocal). Dùng được cả video của **máy ảnh DSLR, mirrorless**, máy quay phim và **camera thiên văn** (SER, AVI), nhưng nhóm này mới thử trên vài clip thật, còn lại là clip giả lập (xem [Đã thử tới đâu](#đã-thử-tới-đâu)).

**[English below](#english)**

![Một khung hình video và ảnh sau khi xử lý](anh/truoc_sau.jpg)

Bạn chỉ cần nói với trợ lý, ví dụ:

> Xử lý đống video trăng trong thư mục D:\Moon tối nay

> Tối nay tôi quay trăng bằng điện thoại qua kính 114 mm, nên cài máy thế nào?

> Làm thêm bản mineral moon từ dữ liệu hôm trước

## Nó làm gì

- Khám từng clip, bỏ clip hỏng, chấm cách quay và nói còn thiếu gì. Clip chỉ tốt một phần (Mặt Trăng trôi khỏi khung, máy tự tăng sáng tới cháy) thì chỉ lấy những giây tốt.
- Với từng vùng của Mặt Trăng, tự tìm những giây nét nhất trong mọi clip rồi cộng lại (lucky imaging).
- Bù trường xoay, méo thị kính, tối góc, đường cong sáng của máy, mây mỏng, máy tự đổi phơi sáng, vòng sáng giả ở rìa.
- Lấy chính Mặt Trăng làm thước đo độ sáng, nên máy nào quay cũng ra tương phản như nhau; đồng hồ của máy sai thì tự phát hiện, file không ghi giờ thì tự dò pha và hướng của Mặt Trăng từ ảnh.
- Đo xem ống kính nét ở vùng nào của khung, rồi gỡ bớt phần bị kéo sọc ở ngoài vùng đó.
- Làm nét theo độ nhòe đo được, không dùng AI vẽ thêm chi tiết.
- Xuất ảnh màu tự nhiên, mineral moon hoặc đơn sắc: TIFF 16-bit không nén và PNG.
- Tự kiểm tra lỗi thường gặp (viền kép, vệt giun, cháy sáng, bóng bệt đen, đĩa méo, màu giả) rồi bắt trợ lý mở từng tờ phóng to ra nhìn.

![Hai kiểu ảnh từ cùng một dữ liệu](anh/kieu_anh.jpg)

## Quay thế nào cho đẹp

| | Tối thiểu | Nên có |
|---|---|---|
| Thời gian quay | 2 phút | 8 tới 10 phút |
| Số clip | 1 | từ 3 clip; muốn mineral moon thì từ 5 clip dài 1 tới 3 phút, để Mặt Trăng trôi ngang khung trong lúc quay |
| Video | 1080p, 30 khung/giây | 4K, 30 hoặc 60 khung/giây, tắt HDR, không zoom số |
| Mặt Trăng trong khung | rộng 550 px | 60 tới 85% chiều cao khung |
| Ống kính | 50 tới 70 mm có chân | từ 114 mm |

Quan trọng nhất: lấy nét lại trước mỗi clip, đừng để cháy sáng, và chép file gốc bằng dây cáp chứ đừng gửi qua Zalo hay Messenger. Đưa thẳng clip gốc, không cần chạy PIPP trước.

![Cùng một đêm, lấy 30 giây, 2 phút, 8 phút và 24 phút](anh/so_phut.jpg)

Bản đầy đủ, kèm căn cứ của từng con số: [references/cach-quay.md](references/cach-quay.md).

## Cần gì

- Trợ lý AI chạy được lệnh trên máy bạn và xem được ảnh.
- Python 3.9 trở lên với bốn thư viện: `pip install -r requirements.txt`. Kiểm tra máy bằng `python scripts/moonlib.py` (macOS và Linux có thể phải gõ `python3`).
- Máy từ 4 luồng CPU, 8 GB RAM, trống 15 GB. Trên máy 14 luồng, 24 phút video 4K60 chạy hết 14 phút tính cả chuỗi.

Mới chạy thật trên Windows 11 với Python 3.14, PyAV 19, OpenCV 5, NumPy 2.5, Pillow 13. Mã viết theo cú pháp Python 3.9 và có tính tới macOS, Linux, nhưng chưa chạy thử ở đó.

## Cài

Tên skill là `moon-video-stacking`, khác tên repo. Dù tải ZIP hay `git clone`, thư mục đặt vào chỗ cài phải mang đúng tên đó.

- **Claude Code** (dòng lệnh hoặc trong ứng dụng máy tính): chép cả thư mục này vào `~/.claude/skills/moon-video-stacking/` (Windows: `%USERPROFILE%\.claude\skills\moon-video-stacking\`). Đây là cách nên dùng, vì trợ lý phải đọc được video trên máy bạn.
- **Claude trên web:** mở file [`moon-video-stacking.skill`](moon-video-stacking.skill) trong repo này, bấm nút tải về, rồi đưa lên ở phần quản lý skill. Bản web không với tới video trên máy bạn, nên chỉ hợp để hỏi cách quay hoặc thử một clip ngắn.
- **Gemini Antigravity:** chép vào `~/.gemini/config/skills/moon-video-stacking/`.
- **Công cụ khác:** đưa thư mục cho trợ lý và bảo nó đọc `SKILL.md`.

Khi lên bản mới, thay cả thư mục, đừng trộn file của hai bản. Nếu bạn có file riêng `references/cua-toi.md` (ghi chú về đồ nghề và gu ảnh của bạn) thì chép nó sang; `.gitignore` đã chặn để file này không lọt lên GitHub.

## Đã thử tới đâu

| | |
|---|---|
| Chạy trọn trên clip thật của tác giả (Galaxy Note 20) | trăng tàn 24 phút, trăng đang lên 6,7 phút gồm 30 clip ngắn, gần bán nguyệt 1,8 phút (SER đơn sắc do PIPP xuất ra); video 4K và 1080p; buổi quay chỉ có 1, 2 hoặc 3 clip |
| Chạy trọn trên clip thật của máy khác, mỗi máy một clip công khai tìm trên mạng | Canon 550D; Canon 7D qua kính 2500 mm, đĩa to gần gấp đôi khung; iPhone 5s gí thị kính; máy quay Sony Handycam. Cả bốn ra ảnh sạch, đúng hướng; ảnh iPhone 5s hơi hạt vì chỉ có 20 giây dùng được. Hai clip Canon là bản đã dựng hoặc nén lại, không phải file gốc từ máy |
| Clip thật bị từ chối đúng | hai clip điện thoại quay lúc Mặt Trăng to hơn vòng nhìn của thị kính nên luôn bị cắt: công cụ nói lý do rồi dừng, không ra ảnh hỏng |
| Chạy trọn trên clip giả lập có đáp án | 77 kịch bản, mỗi kịch bản một tới vài clip ngắn. Mỗi clip dựng từ một ảnh Mặt Trăng đã biết, cho đi qua mô hình khí quyển, kính và máy quay, nén thật, rồi so ảnh ra với ảnh gốc |
| ⤷ điện thoại | từ 640x480 tới 8K, 24 tới 240 khung/giây; H.264, HEVC, AV1, VP9; HDR kiểu HLG và PQ; quay dọc; file đã gửi qua ứng dụng nhắn tin; máy tự đổi phơi sáng, cân bằng trắng, dò nét, làm nét quá tay; cháy sáng, thiếu sáng, zoom số, rung tay, tay chạm vào máy |
| ⤷ máy ảnh, máy quay phim | 8 và 10-bit, 4:2:0 tới 4:4:4, Log, quét xen kẽ, pixel không vuông; MP4, MOV, MTS, MPG, MXF, MKV, AVI, WMV; ProRes, DNxHR, MJPEG, MPEG-2, DivX, HuffYUV, FFV1 |
| ⤷ camera thiên văn | SER và AVI thô: đơn sắc, Bayer, RGB, 8 tới 16-bit |
| ⤷ kính và bầu trời | tối góc nhẹ tới rất mạnh, méo, lệch màu ở mép, bóng ma, ảnh lật gương hay ngược; có và không có mô-tơ bám; đĩa to hơn khung; mây, trời ban ngày, trăng thấp, khí quyển rất xấu, lệch nét |
| ⤷ pha và giờ quay | lưỡi liềm, bán nguyệt, trăng tròn, nguyệt thực một phần; đồng hồ của máy sai hoặc file không ghi giờ |
| Kết quả giả lập | cả 77 kịch bản chạy tới cuối. Độ giống ảnh gốc trung vị 0,997 (1 là trùng khít), sáng tối lệch trung vị 2%. Kém nhất là đĩa chỉ rộng 260 px (0,983) và khí quyển rất xấu (0,986). Clip giả lập chưa tới 20 giây nên ảnh còn nhiễu hơn ảnh từ clip thật |
| Chạy trọn trên bộ 16 clip dữ liệu mở đa nguồn (bản 1.5) | SER màu 16-bit (ZWO ASI662MC có pedestal phần cứng 1000 ADU, từ chối đúng ASI715MC cận cảnh); DSLR/mirrorless gốc (Olympus PEN-F MOV, Panasonic FZ1000 mosaic); HDR 10-bit HLG 1440p60 (trọn đĩa và đĩa tràn khung 186%); kính bám sao Alt-Az xoay trường 98° (Seestar S50); lưỡi liềm mỏng 10%; trăng tròn bẹt khí quyển có quầng; nguyệt thực sâu 55% |
| Chưa thử trên clip thật | video Log thật từ máy ảnh (S-Log3/C-Log3/V-Log); macOS và Linux |

Với điện thoại gí vào thị kính, kính không bám sao, chi tiết nhỏ nhất còn thật là khoảng 4,5 km trên Mặt Trăng (đo bằng cách so hai nửa dữ liệu độc lập, cả hai đêm đều vậy).

Nếu bạn thử với máy hoặc kính khác, hãy gửi lại phần chữ `probe.py` và `calibrate.py` in ra kèm hai tờ ảnh kiểm tra. Đó là thứ giúp ích nhất để bộ công cụ chạy tốt trên nhiều máy hơn.

## Có gì mới ở bản 1.5

- **Camera thiên văn màu 16-bit (SER):** tự đo và trừ độ lệch nền đen phần cứng (pedestal) ngay trong miền tuyến tính để giữ đúng tỷ lệ màu và chạy `chroma.py` thay vì báo giả nền trời sáng.
- **Đĩa tràn khung hình & lưỡi liềm mỏng:** sửa lỗi sập ở `calibrate.py`/`render.py` khi đĩa lớn gấp gần 2 lần khung hoặc phần sáng chỉ còn 10%; lưới mặt nạ phủ mịn `192×192` loại bỏ bậc thang và chỏm sọc sát mép khung.
- **Trăng bẹt khí quyển, có quầng, HDR HLG & kính bám sao:** mở rộng cửa sổ tìm biên `Limb._span()` theo độ bẹt khí quyển (hết viền kép rìa), chống gập góc `distort()`, giữ đúng `--utc` người dùng, tự bỏ qua `fit_lens` khi đĩa đứng yên, và tắt khuếch đại nhiễu màu trên vùng tối nguyệt thực.
- **Tự kiểm tra 360° trong `check.py`:** quét cung 15° nặng nhất ngoài rìa thật, tự cắt ô `Rìa xấu nhất` khi phát hiện viền kép/chỏm sọc cục bộ, và thêm ô `Toàn đĩa 360°, kéo sáng nền/rìa` không cắt trần vào `_check100.png`.

## Có gì mới ở bản 1.4

- **Tay chạm vào máy, gió giật** làm Mặt Trăng nhảy chỗ giữa clip: bản 1.3 căn trượt và ra ảnh nhòe hoặc méo, nay bắt được.
- **Rìa Mặt Trăng** sắc đều quanh đĩa. Bản 1.3 có thể xén mất vài px rìa ở phía đĩa nhô ra xa tâm hơn.
- **Clip chỉ tốt một phần**, đĩa to hơn khung, trời sáng dần lúc chạng vạng: chỉ lấy phần dùng được, thay vì bỏ cả clip hoặc ra ảnh hỏng.
- **Bảng kiểm** báo khi đĩa bị kéo méo, và nói rõ chỗ nào mờ là do nguồn.

Đang dùng bản 1.3 thì nên cập nhật, rồi chạy lại những buổi quay mà máy bị chạm hoặc rung.

## Thuật toán có thay được video tốt không?

Không. Bộ công cụ chọn những giây nét nhất cho từng vùng và lấy lại một phần độ nét bị ống kính làm nhòe, nhưng chỉ trong giới hạn những gì video có ghi. Hai đêm quay bằng cùng một điện thoại: đêm gá máy tốt, vùng nét của ống kính trùm cả Mặt Trăng nên ảnh nét đều tới rìa; đêm kia vùng nét chỉ rộng bằng hai phần ba đĩa, nên đỉnh và đáy vẫn mềm dù đã gỡ nhòe. Điện thoại còn tự khử nhiễu và nén video, nên chi tiết rất mờ trong các biển đã mất trước khi tới đây. Vì vậy phần cách quay ở trên quan trọng không kém phần xử lý.

## Riêng tư

Mọi phép tính chạy trên máy bạn; bộ công cụ không gửi gì ra mạng. Trợ lý AI thì có nhìn các tờ ảnh kiểm tra nhỏ và các dòng chữ công cụ in ra.

## Tác giả và giấy phép

Tác giả: **Lê Hoàng Dương + Claude Opus 5.6**.

Giấy phép [MIT](LICENSE): dùng, sửa, chia sẻ, kể cả thương mại đều được, chỉ cần giữ lại dòng bản quyền và giấy phép.

## Ghi công

Ảnh mẫu dùng để tìm hướng bắc và bản đồ độ sáng của Mặt Trăng đều dựng từ video tự quay, không lấy từ nguồn ngoài. Công thức tính pha và bình động theo Jean Meeus, *Astronomical Algorithms*. Thư viện: PyAV (FFmpeg), OpenCV, NumPy, Pillow.

---

## English

**Full-disc Lunar Video Stacking** is a skill for AI agents that turns whole-disc Moon videos, at any phase, into one sharp, clean picture. It is built first for smartphones held to a telescope eyepiece (afocal); it also handles DSLR, mirrorless and camcorder video and SER/AVI from astronomy cameras, tested on a few real clips and many simulated ones. If only part of a clip is usable, it keeps just the good seconds. For every region of the disc it finds the sharpest seconds across all clips, aligns and stacks them on a 2x drizzle grid, measures the blur and sharpens accordingly, removes part of the directional smear outside the lens's sharp zone, uses the Moon's own brightness map to calibrate any camera's tone curve, separates real surface colour from lens tint, and checks the result for common artefacts. No generative AI is used to add detail. Output: natural, mineral or monochrome, 16-bit TIFF and PNG.

**Filming, in short:** 4K SDR video (30 or 60 fps), no digital zoom, disc filling 60-85% of the frame height, no clipped highlights, refocus before every clip, 8-10 minutes in total (2 minutes is the minimum). For a mineral Moon, shoot five or more clips of 1-3 minutes and let the Moon drift across the frame while recording.

**Needs:** Python 3.9+ with `av opencv-python numpy pillow`, 8 GB RAM, 15 GB free disk, and an agent that can run commands on your computer and look at images. Tested on Windows 11 with the author's own footage (Galaxy Note 20, one mono SER file), one public clip each from a Canon 550D, a Canon 7D at 2500 mm, an iPhone 5s and a Sony Handycam, plus 77 simulated setups with known truth (phones, cameras, astronomy cameras, common and odd formats, bad skies). Untouched files straight from DSLR/mirrorless cameras, real HDR or Log footage, colour astronomy cameras, tracking mounts, macOS and Linux are untested: reports are welcome.

**New in 1.5:** hardware pedestal subtraction for 16-bit colour SER cameras, crash fixes for oversized-disc mosaics and thin 10% crescents, fine-grid frame-border coverage masking, adaptive limb-flattening tracking and anti-foldback distortion for HLG/low-altitude Moon, safer lunar-eclipse colour handling, and 360° worst-arc limb inspection in `check.py`.

**New in 1.4:** a bump that shifts the Moon mid-clip no longer ruins the picture, the bright limb is no longer trimmed or softened on one side, partly usable clips and discs larger than the frame are handled, and the final check reports a distorted disc. If you used 1.3, update and rerun sessions where the phone was touched.

**Install:** put this folder in your agent's skills directory under the name `moon-video-stacking` (for Claude Code: `~/.claude/skills/moon-video-stacking/`). `moon-video-stacking.skill` is the same skill as a single file, for apps that import skills by upload.

Documentation and tool messages are in Vietnamese; the agent will answer in your language.

**Authors:** Lê Hoàng Dương + Claude Opus 5.6. **License:** [MIT](LICENSE).
