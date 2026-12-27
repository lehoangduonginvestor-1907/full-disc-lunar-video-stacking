"""Bước 5. Trộn các nhóm chất lượng theo từng tần số và khử vòng sáng giả ở rìa.
  python merge.py --work W [--in stack] [--out merged]

- Trọng số mỗi nhóm b ở tần số f: c_b = (T_b/N_b) / tổng(T^2/N), T_b = độ nét so với nhóm nét nhất, N_b = nhiễu đo từ hiệu A-B.
  Đây là nghiệm nhiễu thấp nhất mà vẫn giữ nguyên độ nét của nhóm nét nhất; không làm nét thêm ở bước này.
- T_b được đo riêng theo từng hướng: phần đĩa nằm xa điểm nét của ống kính thì khung kém chỉ nhòe theo một hướng, thường là từ tâm ra rìa.
- Rìa: điện thoại tự làm nét nên có một vòng sáng giả ôm rìa. Đo nó theo từng góc rồi chia bỏ, xong phản chiếu mặt đĩa ra ngoài
  để các bộ lọc sau không gặp bậc nhảy (nguồn gốc của ringing).
Ghi merged.npz: A, B (hai nửa độc lập, ánh sáng tuyến tính), e (biên thật), raw (ảnh thô để dựng mặt nạ rìa)."""
import argparse, time
import numpy as np, cv2
import moonlib as ml
from freq import Tiles, Sectors, COARSE

LREF = 147.  # ánh sáng tuyến tính của 0,5% điểm sáng nhất
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--work', required=True,
    help='thư mục làm việc của đêm này (probe.py tạo ra)')
ap.add_argument('--in', dest='inp', default='stack',
    help='tên bộ stack cần trộn')
ap.add_argument('--out', default='merged',
    help='tên file kết quả')
a = ap.parse_args()
T0 = time.time()
sc = ml.Scene(a.work)
W = sc.work
lb = sc.limb()
tl = Tiles(sc.S, sc.R, 128)  # ô nhỏ hơn ở bước sharpen: gần rìa độ nhòe đổi rất nhanh theo khoảng cách
Z = [np.load(W.path(f'{a.inp}_{h}.npy'), mmap_mode='r') for h in 'AB']
nb = Z[0].shape[0]
g = lambda x: ml.blur(np.ascontiguousarray(x), .45)
disk = (lb.r < lb.R0 + 6) & (sc.sun_alt() > 0)  # chỉ tính phần có nắng

tot = sum(np.array(z[b]) for z in Z for b in range(nb))
Lall = g(tot.real) / np.maximum(g(tot.imag), 1e-3)
top = sum(np.array(z[b]) for z in Z for b in range(min(2, nb)))
top = (g(top.real) + .5 * Lall) / (g(top.imag) + .5)
e = lb.contour(top)
D = lb.dist(e)
lit = lb.AW > .9
print('Biên thật lệch %.2f..%.2f px (lưới 2x) so với đường tròn khớp' % (e[lit].min(), e[lit].max()))
X, raw = [], np.zeros(tot.shape, np.complex64)
thin = []
for b in range(nb):
    h = [np.array(z[b]) for z in Z]
    hole = np.mean((np.minimum(h[0].imag, h[1].imag) < 1)[disk])
    thin.append(hole)
    # +0,5: chỗ thiếu dữ liệu lấy ảnh chung lấp vào
    im = [(g(q.real) + .5 * Lall) / (g(q.imag) + .5) for q in (h[0], h[1], h[0] + h[1])]
    if b < 3:
        raw += h[0] + h[1]
    E, d1 = lb.params(im[2], e)
    X.append([lb.apply(q, D, E, d1) for q in im[:2]])
    print('nhóm %d: %.0f lượt frame mỗi điểm, thiếu dữ liệu %.3f%% đĩa, vòng sáng giả ở rìa cao gấp %.2f lần (góc nặng nhất %.2f)' % (b,
        np.median((h[0].imag + h[1].imag)[disk]) * 4, 100 * hole, np.median(E[lit].max(1)), E[lit].max()))
if max(thin) > .01:
    print('XEM LẠI: có nhóm thiếu dữ liệu trên hơn 1% đĩa, tức là clip chưa phủ đều mọi vùng.')

# Đo phổ từng ô theo tần số và theo hướng. Nếu coi nhóm kém là nhòe đều mọi hướng thì rìa hỏng hai kiểu một lúc: hướng thật sự nhòe bị nhóm
# kém kéo mờ thêm, còn hướng kia bị cộng dư thành sọc.
bd, sec = tl.coarse, Sectors(tl.FR, tl.AN, COARSE)
f, fs = bd.f, sec.f
K, nd = fs.shape
n = len(tl.T)
ids = np.nonzero(tl.act)[0]
hp = [[tl.pad(q - ml.blur(q, 30)) for q in x] for x in X]
num, den, Nn = np.zeros((n, nb, K, nd)), np.zeros((n, K, nd)), np.zeros((n, nb, K))
for i in ids:
    p = tl.at(i)
    F = [[np.fft.rfft2(q[p] * tl.WE) for q in x] for x in hp]
    den[i] = sec((F[0][0] * F[0][1].conj()).real)
    for b in range(nb):
        num[i, b] = sec((F[b][0] * F[0][1].conj() + F[b][1] * F[0][0].conj()).real) / 2
        Nn[i, b] = bd(abs(F[b][0] - F[b][1]) ** 2) / 4
num, den, Nn = tl.smooth(num), tl.smooth(den), np.maximum(tl.smooth(Nn), 1e-9)
basis = np.stack([fs, 10 * fs ** 2, 10 * fs ** 2 * sec.c, 10 * fs ** 2 * sec.s], -1).reshape(-1, 4)
use = ((fs > .05) & (fs < .62)).ravel()
PRI = np.diag([.04, .04, .04, .04])  # chỉ để ô thiếu dữ liệu không khớp bậy; mức nhòe thật ở rìa cần h tới 8
expo = lambda h, B: np.clip(h @ B.T, -.14, 12)


def fit(t, w):
    """độ nét tương đối T = exp(-(h0 f + 10 f^2 (h1 + h2 cos2a + h3 sin2a))) cho mọi ô một lúc. Khớp thẳng trên T, không lấy log, nên hướng đã
    mất hết nét (T = 0) vẫn khớp đúng"""
    h = np.zeros((len(t), 4))
    h[:, 0] = 1.
    cost = lambda h: (w * (np.exp(-expo(h, basis)) - t) ** 2).sum(1) + ((h @ PRI) * h).sum(1)
    mu, c0 = np.full(len(t), 1e-2), cost(h)
    for _ in range(25):
        T = np.exp(-expo(h, basis))
        J = -basis[None] * T[..., None]
        JW = J * w[..., None]
        A = np.einsum('nki,nkj->nij', JW, J) + PRI
        g = np.einsum('nki,nk->ni', JW, T - t) + h @ PRI
        dg = np.einsum('nii->ni', A)
        d = np.linalg.solve(A + (mu[:, None] * dg)[..., None] * np.eye(4), -g[..., None])[..., 0]
        h1 = h + np.clip(d, -3, 3)
        c1 = cost(h1)
        ok = c1 < c0
        h, c0, mu = np.where(ok[:, None], h1, h), np.where(ok, c1, c0), np.where(ok, mu * .3, mu * 6)
    return h


HH = np.zeros((n, nb, 4))
w = np.clip(den / Nn[:, 0][..., None], 0, 50).reshape(n, -1) * use
for b in range(1, nb):
    HH[ids, b] = fit(np.clip(num[:, b] / np.maximum(den, 1e-9), -.5, 1.5).reshape(n, -1)[ids], w[ids])
tone = lambda h, fr, c, s_: np.exp(-np.clip(h[..., 0] * fr + 10 * fr ** 2 * (h[..., 1] + h[..., 2] * c + h[..., 3] * s_), -.14, 12))
FR, C2, S2 = [v.astype(np.float32) for v in (tl.FR, np.cos(2 * tl.AN), np.sin(2 * tl.AN))]


def mix(i, F):
    T = [np.ones_like(FR)] + [tone(HH[i, b], FR, C2, S2) for b in range(1, nb)]
    N = [np.interp(FR, f, Nn[i, b]).astype(np.float32) for b in range(nb)]
    q = sum(t * t / m for t, m in zip(T, N))
    c = [(t / m / q).astype(np.float32) for t, m in zip(T, N)]
    return [sum(c[b] * F[2 * b + h] for b in range(nb)) for h in (0, 1)]


k = [int(np.argmin(abs(f - v))) for v in (.1, .2, .3, .4, .5, .6)]
lit_ = [i for i in ids if tl.rc[i] < tl.R2 and den[i][3:6].min() > 0]
print('\ntần số (chu kỳ/px)      ', f[k])
for b in range(1, nb):  # hướng tệ nhất và hướng tốt nhất của mỗi ô
    u = HH[lit_, b][:, None]
    lo, hi = [np.exp(-np.clip(u[..., 0] * f[k] + 10 * f[k] ** 2 * (u[..., 1] + v * np.hypot(u[..., 2], u[..., 3])), -.14, 12)) for v in (1, -1)]
    print('nhóm %d: độ nét so nhóm 0, hướng nhòe nhất' % b, np.median(lo, 0), '| hướng nét nhất', np.median(hi, 0))
YA, YB = tl.apply([q for x in X for q in x], mix)
raw = raw.real / np.maximum(raw.imag, 1e-3)
# đưa về cùng mức sáng để mọi ngưỡng ở bước sau dùng chung
day = (sc.sun_alt() > 3) & (D < -20)
level = float(np.percentile(((YA + YB) / 2)[day], 99.5))
k = LREF / level
YA, YB, raw = YA * k, YB * k, raw * k
# Trộn theo tần số để lại gợn cỡ 0,4% quanh cạnh rất sáng. Trong nền gần như đen, gamma phóng gợn đó thành một đường viền thứ hai chạy
# song song với sườn núi ở mũi trăng. Ảnh cộng thẳng không có gợn, nên ở chỗ tối tới mức ấy không cho ảnh trộn sáng hơn nó.
plain = ml.blur(np.maximum(raw, 0).astype(np.float32), 1.)
dark = (1 - ml.smooth(ml.to_c(plain), 8, 20)) * (1 - lb.tab(lb.AW) * ml.smooth(D, -12, -4))
cut = (dark * np.minimum(plain - (YA + YB) / 2, 0)).astype(np.float32)
YA, YB = YA + cut, YB + cut
np.savez(W.path(a.out + '.npz'), A=YA, B=YB, e=e, raw=raw.astype(np.float32))
print('Mức sáng vùng sáng nhất %.0f, nhân %.2f để về mức chuẩn | đã ghi %s.npz | %.0f giây' % (level, k, a.out,
    time.time() - T0))
