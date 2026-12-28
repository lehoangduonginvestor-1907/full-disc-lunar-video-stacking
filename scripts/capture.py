"""Bước 9. Chấm cách quay: vùng sáng/nét của kính + điện thoại nằm đâu trong khung, Mặt Trăng ở đó bao lâu, clip nào lệch nét, rồi gợi ý cho lần sau.
  python capture.py --work W        (cần xong probe, geometry, calibrate)
Ghi capture.png: trái = độ sáng theo vị trí khung, phải = độ nét theo vị trí khung; vòng trắng = vị trí trung bình của đĩa."""
import argparse
import numpy as np, cv2
import moonlib as ml
from moonlib import blur

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--work', required=True,
    help='thư mục làm việc của đêm này (probe.py tạo ra)')
a = ap.parse_args()
sc = ml.Scene(a.work)
W = sc.work
K = np.load(W.path('keys.npz'))
z = np.load(W.path('rank.npz'))
m = z['m']
ids = [c for c in sc.ids if f'{c}|q' in K]
fw, fh, R = sc.fw, sc.fh, sc.R
tips = []
nm = np.concatenate([K[f'{c}|nm'] for c in ids])[:, m]
d = np.concatenate([K[f'{c}|d'] for c in ids])[:, m]
q = np.concatenate([K[f'{c}|q'][..., 0] for c in ids])[:, m]
cl = np.concatenate([np.full(len(K[f'{c}|t']), i) for i, c in enumerate(ids)])
ok = (np.hypot(d[..., 0], d[..., 1]) < 1) & (q > .2) & sc.inside(nm, 30)

# cỡ đĩa và phơi sáng
D = 2 * R
utc = sc.clip[ids[len(ids) // 2]]['utc']
as_ = ml.moon_diameter(utc) if utc else 1865.
print('Cỡ đĩa: %.0f px = %.0f%% chiều cao khung, %.2f giây cung mỗi px' % (D, 100 * D / fh, as_ / D))
if D / fh < .7:
    tips.append('Phóng to thêm khoảng %.1f lần (Barlow, thị kính ngắn hơn hoặc zoom quang của máy): đĩa sẽ chiếm 80%% khung, điện thoại tự làm nét và nén sẽ ăn vào chi tiết ít hơn. Không dùng zoom số.' % (.8 * fh / D))
C = [sc.clip[c] for c in ids]
hot, lev = max(c['hot'] for c in C), np.median([c['level'] for c in C])
top = 219 if sc.black else 255
print('Phơi sáng: điểm sáng nhất ở %.0f%% thang đo, cháy sáng nhiều nhất %.3f%% đĩa' % (100 * lev / top, hot))
if hot > .1:
    tips.append('Giảm sáng (EV hoặc ISO): đang có vùng cháy sáng, phần này không cứu được.')
elif lev < .6 * top:
    tips.append('Tăng sáng thêm khoảng %.1f EV: thang đo còn thừa nhiều, ảnh sẽ ít nhiễu hơn.' % np.log2((.85 * top / lev) ** 2.2))

# vùng sáng
V = np.exp(sc.VG - sc.VG.max())
n = 8
Vb = cv2.resize(V, None, fx=n, fy=n, interpolation=cv2.INTER_CUBIC)
step = sc.gs / n
yy, xx = [(v + .5) * step - sc.gs / 2 for v in np.mgrid[:Vb.shape[0], :Vb.shape[1]]]
cnt = np.histogram2d(nm[..., 1][ok], nm[..., 0][ok], bins=(27, 48), range=((0, fh), (0, fw)))[0]
cov = cv2.remap(cnt.astype(np.float32), (xx / fw * 48 - .5).astype(np.float32), (yy / fh * 27 - .5).astype(np.float32),
    cv2.INTER_NEAREST) > min(20, .3 * cnt.max())
Vm = np.where(cov, Vb, 0)
pk = np.percentile(Vm[cov], 99.5)
hz = Vm > .5 * pk
bx, by = xx[hz].mean(), yy[hz].mean()
br = np.sqrt(hz.sum() * step ** 2 / np.pi)
off = np.hypot(bx - fw / 2, by - fh / 2)
# Máy ảnh gắn thẳng vào kính thường không tối góc. Khi đó "vùng sáng" chỉ là chỗ Mặt Trăng đã đi qua, lệch tâm không nói lên điều gì
vig = float((Vm[cov] < .6 * pk).mean()) > .05
if vig:
    print('Vùng sáng trên 50%%: tâm (%.0f, %.0f), bán kính %.0f px; tâm khung (%.0f, %.0f), lệch %.0f px' % (bx, by, br, fw / 2, fh / 2, off))
else:
    print('Chỗ Mặt Trăng đã đi qua sáng khá đều, chưa thấy mép tối của kính')
if vig and off > .08 * fw:
    tips.append('Dịch điện thoại trên thị kính để vùng sáng về giữa khung: đang lệch %.0f px sang %s và %s.' % (off,
        'phải' if bx > fw / 2 else 'trái', 'xuống dưới' if by > fh / 2 else 'lên trên'))

# vùng nét: độ nét sau khi khử mức riêng của từng điểm trên Mặt Trăng và từng clip
lq = np.where(ok, np.log(np.maximum(q, .05)), np.nan)
with np.errstate(all='ignore'):
    import warnings
    warnings.simplefilter('ignore')
    for _ in range(2):
        lq = lq - np.nan_to_num(np.nanmedian(lq, 0))
        for i in range(len(ids)):
            lq[cl == i] -= np.nan_to_num(np.nanmedian(lq[cl == i]))
g = ok & np.isfinite(lq)
h = lambda w: np.histogram2d(nm[..., 1][g], nm[..., 0][g], bins=(27, 48), range=((0, fh), (0, fw)), weights=w)[0]
N = blur(h(np.ones(g.sum())), 1.2)
Q = np.exp(blur(h(lq[g]), 1.2) / np.maximum(N, 1e-3))
seen = N > 40
if seen.sum() < 30:  # Mặt Trăng mới đi qua vài chỗ trong khung, chưa nói được chỗ nào nét hơn
    seen = N > .1 * N.max()
    qk, sx, sy, sr = 1., bx, by, br
    print('Vùng nét: video quá ngắn nên chưa biết chỗ nào trong khung nét nhất')
else:
    qk = np.percentile(Q[seen], 98)
    sh = seen & (Q > .8 * qk)
    core = seen & (Q > .92 * qk)
    by_, bx_ = np.nonzero(core)
    sx, sy = (bx_.mean() + .5) * fw / 48, (by_.mean() + .5) * fh / 27
    sr = np.sqrt(sh.sum() * fw / 48 * fh / 27 / np.pi)
    print('Vùng nét: nét nhất quanh (%.0f, %.0f); vùng còn từ 80%% mức đó rộng tương đương bán kính %.0f px' % (sx, sy,
        sr))
    hh = sc.sun_alt(sc.N, R / ml.H)[m]
    T = (hh > 0) & (hh < 25)
    val = ok.mean(1) > .3
    at = lambda a: cv2.remap(a.astype(np.float32), (nm[..., 0] / fw * 48 - .5).astype(np.float32), (nm[...,
        1] / fh * 27 - .5).astype(np.float32), cv2.INTER_LINEAR)
    ws = at(seen * 1.)
    rel = np.where(ok & (ws > .5), at(np.where(seen, Q, 0) / qk) / np.maximum(ws, .5), np.nan)[val]
    al, tm = np.nanmean(rel), np.nanmean(rel[:, T]) if T.any() else 1.
    print('Độ nét trung bình theo chỗ Mặt Trăng đi qua (1,00 = luôn ở điểm nét nhất): cả đĩa %.2f, phần terminator %.2f' % (al,
        tm))
    if tm < .92:
        tips.append('Cho terminator (ranh giới sáng tối) đi qua điểm nét nhất của khung, quanh (%.0f, %.0f): hiện trung bình chỉ đạt %.0f%% độ nét của điểm đó.' % (sx,
            sy, 100 * tm))
I = np.hypot(nm[..., 0] - sx, nm[..., 1] - sy) < 800 * sc.rn / 1000

# mỗi chỗ được thấy ở độ nét trên nửa mức tốt nhất của chính nó trong bao nhiêu phần thời gian. Rìa hay bị thiệt vì nằm xa giữa thị trường
c0 = (sc.S - 1) / 2
gx, gy = sc.grid.GX - c0, sc.grid.GY - c0
rr, on = np.hypot(gx, gy), z['on'].astype(bool)
top_ = np.percentile(np.maximum(z['Q'], 0), 97, axis=0)
share = lambda k: 100 * float((z['Q'][:, k] > .5 * top_[k]).mean()) if k.sum() > 3 else np.nan
side = abs((np.degrees(np.arctan2(gy, gx)) - sc.J['sun_dir'] + 180) % 360 - 180)
inn = share(on & (rr < .7 * R) & (sc.sun_alt(sc.N, R / ml.H) > 15))
rim = share(on & (rr > R - .16 * R) & (rr < R - 25) & (side < 75))
if rim == rim and inn == inn:
    print('Thời gian được thấy nét (trên nửa mức tốt nhất của chính chỗ đó): trong đĩa %.0f%%, rìa sáng %.0f%%' % (inn, rim))
    if rim < 50 and rim < .7 * inn:
        tips.append('Cho rìa sáng đi qua điểm nét nhất của khung, quanh (%.0f, %.0f), trong khoảng một phần ba số clip: hiện rìa chỉ nét trong %.0f%% thời gian (trong đĩa %.0f%%), nên rìa sẽ mờ hơn phần còn lại dù làm nét thế nào.' % (sx,
            sy, rim, inn))

# trôi và lệch nét
far = lambda c: max(ml.spans(sc.clip[c]), key=lambda q: q[1] - q[0])  # đoạn dùng được dài nhất
v = [np.hypot(*np.polyfit(p[:, 0], p[:, 3:], 1)[0]) for c in ids for t0, t1 in [far(c)] for p in [sc.poses[c]]
    for p in [p[(p[:, 0] > t0 - .002) & (p[:, 0] < t1 + .002)]] if len(p) > 3]
v = float(np.median(v)) if v else 0.
print('Trôi: %.1f px/s%s' % (v, '' if v < .5 or not vig else ', đi hết nửa vùng sáng trong %.0f giây' % (br / v)))
if v > .5 and not vig:
    tips.append('Mặt Trăng trôi %.0f px mỗi phút: chỉnh lại kính trước khi nó chạm mép khung.' % (60 * v))
elif v > .5:
    tips.append('Chỉnh lại vị trí khoảng %.0f giây một lần để Mặt Trăng luôn nằm trong vùng sáng và nét.' % np.clip(.75 * min(br,
        sr) / v, 15, 120))
s = {c: float(np.nanmedian(np.where(I[cl == i] & g[cl == i], (np.log(np.maximum(q,
    .05)) - np.nanmedian(np.log(np.maximum(q, .05)), 0))[cl == i], np.nan))) for i, c in enumerate(ids)}
s = {c: np.exp(x - max(s.values())) for c, x in s.items()}
print('Độ nét từng clip, chỉ tính vùng giữa thị trường (1,00 = clip tốt nhất):')
print('  ' + '  '.join('%s %.2f' % (ml.short(c), x) for c, x in s.items()))
w = [c for c, x in s.items() if x < .85]
if w:
    tips.append('Lấy nét lại trước mỗi clip: %d/%d clip kém clip tốt nhất từ 15%% trở lên (%s). Khác biệt giữa các clip lớn hơn nhiều so với giữa các frame trong một clip.' % (len(w),
        len(ids), ', '.join(ml.short(c) for c in w[:6])))
sec, long = sum(ml.secs(c) for c in C), sum(ml.secs(c) >= 40 for c in C)
print('Tổng thời lượng dùng được: %.0f giây, %d/%d clip dài từ 40 giây' % (sec, long, len(C)))
if sec < 480:
    tips.append('Quay thêm: mới có %.1f phút dùng được, nên gom ít nhất 8 phút.' % (sec / 60))
if long < 4:
    tips.append('Nếu muốn bản mineral moon: quay từ 5 clip dài 1-3 phút và để Mặt Trăng trôi ngang khung trong lúc quay, đừng quay nhiều clip vài giây.')
print('\nGỢI Ý CHO LẦN SAU (theo số đo trên; giải thích từng mục: references/cach-quay.md)')
[print('  %d. %s' % (i + 1, t)) for i, t in enumerate(tips or ['Không thấy gì cần sửa.'])]
im = [cv2.applyColorMap(np.clip(x * 255, 0, 255).astype(np.uint8),
    cv2.COLORMAP_VIRIDIS) for x in (cv2.resize((Vb / Vb.max()).astype(np.float32), (960, int(960 * fh / fw))),
    cv2.resize(np.where(seen, np.clip((Q / qk - .6) / .4, 0, 1), 0).astype(np.float32), (960, int(960 * fh / fw))))]
k = 960 / fw
p = np.median(nm.mean(1), 0)
for x in im:
    cv2.circle(x, (int(p[0] * k), int(p[1] * k)), int(R * k), (255, 255, 255), 2, cv2.LINE_AA)
    cv2.drawMarker(x, (480, int(480 * fh / fw)), (255, 255, 255), cv2.MARKER_CROSS, 24, 2)
ml.imsave(W.path('capture.png'), np.hstack(im))
print('Bản đồ:', W.path('capture.png'))
