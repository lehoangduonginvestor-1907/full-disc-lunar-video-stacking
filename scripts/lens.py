"""Bước 5b. Bản đồ nhòe của ống kính: thị kính chỉ nét ở một vùng của khung, càng xa vùng đó ảnh càng bị kéo thành sọc hướng ra ngoài.
  python lens.py --work W [--in merged] [--out lens]
Cùng một điểm trên Mặt Trăng, lúc nằm ở chỗ khác nhau trong khung thì nét khác nhau. So từng keyframe với ảnh trộn theo 6 hướng rồi tách ra:
1) hoa văn nhòe cố định trong khung (chỗ nét nhất của mỗi hướng coi như không nhòe),
2) độ nhòe theo từng hướng còn lại trong mỗi vùng của ảnh trộn. sharpen.py dùng phần này để làm nét đúng hướng bị nhòe.
Cần Mặt Trăng nằm ở nhiều chỗ khác nhau trong khung; nếu luôn đứng một chỗ thì không tách được và bước này tự bỏ qua.
Ghi lens.npz và lens.png (vạch đỏ càng dài = càng nhòe theo hướng đó, chấm trắng = chỗ nét)."""
import argparse, os, time
from concurrent.futures import ProcessPoolExecutor
for k in ('OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'):  # phải đặt trước khi nạp numpy
    os.environ.setdefault(k, '2')  # hệ phương trình ở đây nhỏ; để mặc định thì vài bước chạy cùng lúc giành nhau CPU, chậm đi 10 lần
import numpy as np, cv2
import moonlib as ml
from moonlib import blur

N, HOP, ND = 96, 48, 6  # ô đo (px video), 6 hướng sóng
EDGE = np.array([.035, .06, .085, .11, .135, .16, .19, .23, .28, .33])
NB = len(EDGE) - 1


def flat(im, on):
    """tương phản cục bộ, chỉ trong đĩa"""
    return (im / np.maximum(blur(im * on, 12) / np.maximum(blur(on, 12), .05), 6) - 1) * on


def target(W, inp):
    sc = ml.Scene(W)
    z = np.load(sc.work.path(inp + '.npz'))
    half = lambda a: cv2.resize(a, (sc.S, sc.S), interpolation=cv2.INTER_AREA)
    on = np.clip((-half(sc.limb().dist(z['e'])) / 2 - 3) / 6, 0, 1).astype(np.float32)
    M = flat(half(ml.to_c(np.maximum((z['A'] + z['B']) / 2, 0))), on)
    g = range(0, sc.S - N + 1, HOP)
    return sc, M, on, [(y, x) for y in g for x in g if on[y:y + N, x:x + N].mean() > .8 and M[y:y + N, x:x + N].std() > .003]


def job(a):
    """một clip -> cho mỗi (keyframe, ô): chỗ trong khung, phổ chéo với ảnh trộn và phổ của ảnh trộn theo (dải, hướng)"""
    W, inp, c, pick = a
    cv2.setNumThreads(1)
    sc, M, on, P = target(W, inp)
    K = np.load(sc.work.path('keys.npz'))
    t, NM, DD = K[f'{c}|t'], K[f'{c}|nm'], K[f'{c}|d']
    h = np.hanning(N + 1)[:-1]
    win = np.outer(h, h).astype(np.float32)
    fy, fx = np.meshgrid(np.fft.fftfreq(N), np.fft.rfftfreq(N), indexing='ij')
    b = np.digitize(np.hypot(fx, fy), EDGE) - 1
    ok = (b >= 0) & (b < NB)
    FM = [np.fft.rfft2(M[y:y + N, x:x + N] * win) for y, x in P]
    o, m, n1 = [], sc.grid.N // 2, sc.grid.N - 1
    for tt, Y, _, _ in ml.frames(sc.clip[c]['path'], t[pick[0]] - .01, t[pick[-1]] + .01, key=True):
        i = int(np.argmin(abs(t - tt)))
        if i not in pick or abs(t[i] - tt) > .02:
            continue
        nm = ml.compose(NM[i].astype(float), DD[i])
        im = flat(sc.canon(Y, nm), on)
        J = np.stack([nm[m, -1] - nm[m, 0], nm[-1, m] - nm[0, m]], -1) / (n1 * ml.H)
        g = np.linalg.inv(J).T  # hướng sóng trên ảnh -> hướng sóng trong khung
        d = (np.arctan2(g[1, 0] * fx + g[1, 1] * fy, g[0, 0] * fx + g[0, 1] * fy) % np.pi / np.pi * ND).astype(int) % ND
        lab = (b * ND + d)[ok]
        turn = np.arctan2(g[1, 0], g[0, 0])
        for k, (y, x) in enumerate(P):
            q = nm[min(int((y + N / 2) / ml.H), n1), min(int((x + N / 2) / ml.H), n1)]
            if not sc.inside(q, 60 * sc.rn / 1000):
                continue
            F = np.fft.rfft2(im[y:y + N, x:x + N] * win)
            o.append(np.r_[k, q, turn, np.bincount(lab, (F * FM[k].conj()).real[ok], NB * ND), np.bincount(lab, (abs(FM[k]) ** 2)[ok],
                NB * ND)].astype(np.float32))
    return np.array(o, np.float32).reshape(-1, 4 + 2 * NB * ND)


def solve(y, w, tile, nt, q, shape, lam=.02):
    """y[mẫu, hướng] = hoa văn(chỗ trong khung) - độ nhòe riêng của ô(tile). Hoa văn: lưới nút nội suy song tuyến, ép trơn"""
    ny, nx = shape
    n = nx * ny
    i = q.astype(int)
    f = q - i
    k0 = i[:, 1] * nx + i[:, 0]
    idx = np.stack([k0, k0 + 1, k0 + nx, k0 + nx + 1, n + tile], 1)
    co = np.stack([(1 - f[:, 0]) * (1 - f[:, 1]), f[:, 0] * (1 - f[:, 1]), (1 - f[:, 0]) * f[:, 1], f[:, 0] * f[:, 1], -np.ones(len(q))], 1)
    A, b = np.zeros((n + nt, n + nt)), np.zeros((n + nt, y.shape[1]))
    for a in range(5):
        for c in range(5):
            np.add.at(A, (idx[:, a], idx[:, c]), w * co[:, a] * co[:, c])
        np.add.at(b, idx[:, a], (w * co[:, a])[:, None] * y)
    r = np.arange(n).reshape(ny, nx)
    T = np.concatenate([np.stack([r[:, :-2], r[:, 1:-1], r[:, 2:]], -1).reshape(-1, 3), np.stack([r[:-2], r[1:-1], r[2:]],
        -1).reshape(-1, 3)])
    s, v = lam * w.sum() / n, np.array([1., -2., 1.])
    for a in range(3):
        for c in range(3):
            np.add.at(A, (T[:, a], T[:, c]), s * v[a] * v[c])
    A[np.arange(n + nt), np.arange(n + nt)] += 1e-5 * w.sum() / n
    cover = np.zeros(n)
    for a in range(4):
        np.add.at(cover, idx[:, a], w * co[:, a])
    x = np.linalg.solve(A, b)
    return x[:n], x[n:], cover


def measure(R, nt, step, sel=None):
    """-> hoa văn[dải, nút, hướng], độ nhòe riêng[dải, ô, hướng] (ln, 0 = nét như chỗ tốt nhất trong khung), nút có đủ dữ liệu, gốc lưới, cỡ lưới"""
    lo = np.percentile(R[:, 1:3], .1, axis=0) - step / 2
    nx, ny = (np.ceil((np.percentile(R[:, 1:3], 99.9, axis=0) + step / 2 - lo) / step).astype(int) + 1).clip(3)
    if sel is not None:
        R = R[sel]
    c = (R[:, 1:3] // step).astype(np.int64)
    key = (R[:, 0].astype(np.int64) * 256 + c[:, 1]) * 256 + c[:, 0]
    o = np.argsort(key, kind='stable')
    _, i0, n = np.unique(key[o], return_index=True, return_counts=True)
    ad = lambda a: np.add.reduceat(a[o].astype(float), i0, axis=0)
    tile = R[o, 0][i0].astype(int)
    q = np.clip((ad(R[:, 1:3]) / n[:, None] - lo) / step, 0, [nx - 1.001, ny - 1.001])
    num, den = [ad(a).reshape(-1, NB, ND) for a in (R[:, 4:4 + NB * ND], R[:, 4 + NB * ND:])]
    KN, OFF, ok = [], [], None
    for b in range(NB):
        T = num[:, b] / np.maximum(den[:, b], 1e-9)
        w = np.where(T.min(1) > .05, np.minimum(n, 30), 0.)
        if (w > 0).sum() < 30:  # dải này không còn tín hiệu: coi như không đo được
            KN.append(np.zeros((nx * ny, ND)))
            OFF.append(np.zeros((nt, ND)))
            continue
        kn, off, cover = solve(np.log(np.where(w[:, None] > 0, T, 1)), w, tile, nt, q, (ny, nx))
        ok = cover > np.median(cover[cover > 0]) * .15 if ok is None else ok
        top = np.percentile(kn[ok], 97, axis=0)
        KN.append(kn - top)
        OFF.append(off - top)
    return np.array(KN), np.array(OFF), ok if ok is not None else np.zeros(nx * ny, bool), lo, (ny, nx)


def rotate(v, turn, mirror=1):
    """giá trị theo ND hướng đo trong hệ khung hình -> theo ND hướng của ảnh trộn (hướng khung = turn + mirror * hướng ảnh)"""
    m = np.arange(ND // 2 + 1)
    c = (np.arange(ND) + .5) / ND * np.pi
    F = np.fft.rfft(v, axis=-1) / ND * np.where((m == 0) | (m == ND // 2), 1, 2)
    x = 2 * m * (turn + mirror * c[:, None] - c[0])  # (hướng ảnh, m)
    return (F[..., None, :] * np.exp(1j * x)).real.sum(-1)


def zone(good, ok, shape):
    """-> phần viền của vùng nét giáp với chỗ Mặt Trăng chưa đi tới; nhiều thì vùng nét thật còn rộng hơn số đo được"""
    g, o = (np.pad(v.reshape(shape), 1) for v in (good, ok))
    n = m = 0
    for ax, s in ((0, 1), (0, -1), (1, 1), (1, -1)):
        edge = g & ~np.roll(g, s, ax)
        n += edge.sum()
        m += (edge & ~np.roll(o, s, ax)).sum()
    return m / max(n, 1)


def picture(kn, ok, lo, shape, step, sc):
    """bản đồ nhòe trong khung hình, dải 0,10-0,16"""
    q = 960 / sc.fw
    im = np.full((round(sc.fh * q), 960, 3), 24, np.uint8)
    a = (np.arange(ND) + .5) / ND * np.pi
    for j in np.nonzero(ok)[0]:
        v = kn[j]
        c, s = (v * np.cos(2 * a)).sum() * 2 / ND, (v * np.sin(2 * a)).sum() * 2 / ND
        x, y = (lo + step * np.array([j % shape[1], j // shape[1]])) * q
        L, h = 24 * np.hypot(c, s), .5 * np.arctan2(-s, -c)
        g = int(255 * np.clip(np.exp(v.mean()), .15, 1))
        cv2.line(im, (int(x - L * np.cos(h)), int(y - L * np.sin(h))), (int(x + L * np.cos(h)), int(y + L * np.sin(h))), (g // 2, g // 2, 255), 1,
            cv2.LINE_AA)
        cv2.circle(im, (int(x), int(y)), 2, (g, g, g), -1, cv2.LINE_AA)
    return im


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--work', required=True,
        help='thư mục làm việc của đêm này (probe.py tạo ra)')
    ap.add_argument('--in', dest='inp', default='merged',
        help='tên file kết quả của bước merge')
    ap.add_argument('--out', default='lens',
        help='tên file kết quả')
    ap.add_argument('--keys', type=int, default=450,
        help='số keyframe tối đa đem đo; nhiều hơn thì chắc hơn và lâu hơn')
    ap.add_argument('--procs', type=int, default=0,
        help='số tiến trình; 0 = tự chọn theo CPU')
    a = ap.parse_args()
    T0 = time.time()
    sc, _, _, P = target(a.work, a.inp)
    K = np.load(sc.work.path('keys.npz'))
    ids = [c for c in sc.ids if f'{c}|q' in K]
    n = [len(K[f'{c}|t']) for c in ids]
    e = max(1, int(np.ceil(sum(n) / a.keys)))
    J = [(a.work, a.inp, c, set_) for c, m in zip(ids, n) for set_ in [list(range((e - 1) // 2, m, e)) or [0]]]
    # clip dài chia nhỏ cho các tiến trình làm đều việc
    J = [(w, i, c, s[k:k + 24]) for w, i, c, s in J for k in range(0, len(s), 24)]
    with ProcessPoolExecutor(a.procs or ml.workers(.5), mp_context=ml.CTX) as ex:
        L = list(ex.map(job, J))
    R = np.concatenate(L)
    if len(R) < 500:
        if os.path.exists(sc.work.path(a.out + '.npz')):
            os.remove(sc.work.path(a.out + '.npz'))
        print('Quá ít keyframe để đo ống kính. Bỏ qua bước này, sharpen.py vẫn chạy như thường.')
        raise SystemExit
    half = np.concatenate([np.full(len(q), i % 2) for i, q in enumerate(L)])
    step = 120 * sc.fw / 3840
    kn, off, ok, lo, shape = measure(R, len(P), step)
    span = np.median([np.hypot(*np.ptp(R[R[:, 0] == k, 1:3], axis=0)) for k in np.unique(R[:, 0])]) / sc.fw
    print('%d keyframe, %d ô; mỗi điểm trên Mặt Trăng đi qua một khoảng %.0f%% chiều ngang khung' % (sum(len(j[3]) for j in J), len(P), 100 * span))
    d = np.array([measure(R, len(P), step, half == h)[1] for h in (0, 1)])
    an = lambda o: o - o.mean(-1, keepdims=True)
    err = np.median(abs(an(d[0]) - an(d[1])), (1, 2)) / 2 * 1.48
    print('Sai số của độ nhòe theo hướng (hai nửa dữ liệu độc lập), từng dải tần:', np.round(err, 3))
    turn = float(np.angle(np.exp(2j * R[:, 3]).mean()) / 2)
    # đủ tin để đem gỡ nhòe: hai nửa dữ liệu phải khớp nhau. Đêm đủ dữ liệu 0,02-0,08; buổi quay 40 giây hoặc kính bám sao 0,6-0,7
    use = bool(span >= .04 and err[3] < .25)
    np.savez(sc.work.path(a.out + '.npz'), use=use, off=rotate(off, turn, sc.canvas.get('mirror', 1)), err=err, pos=np.array(P) + N / 2, edge=EDGE,
        span=span, kn=kn, ok=ok, lo=lo, shape=shape, step=step, src=a.inp)
    cv2.imencode('.png', picture(kn[3], ok, lo, shape, step, sc))[1].tofile(sc.work.path(a.out + '.png'))
    t = np.exp(off[3])
    lo_, hi_ = t.min(1), t.max(1)
    c = np.array(P) + N / 2 - sc.S / 2
    r, az = np.hypot(*c.T) / sc.R, np.degrees(np.arctan2(-c[:, 0], c[:, 1]))
    if not use:
        print('CHƯA ĐO ĐƯỢC độ nhòe của ống kính, vì %s. sharpen.py sẽ bỏ qua bước gỡ nhòe; đừng đọc gì từ %s.png.' % (
            'Mặt Trăng gần như đứng yên trong khung' if span < .04 else 'hai nửa dữ liệu cho kết quả lệch nhau (sai số %.2f, cần dưới 0,25): '
            'có quá ít keyframe (%d), hoặc đĩa nhỏ, ít chi tiết' % (err[3], sum(len(j[3]) for j in J)), a.out))
        print('Đã ghi %s.npz, %s.png | %.0f giây' % (a.out, a.out, time.time() - T0))
        raise SystemExit
    print('Độ nét còn trong ảnh trộn so với chỗ nét nhất của khung, chi tiết cỡ 8 px (hướng kém nhất / hướng tốt nhất):')
    for nm, m in (('giữa đĩa', r < .4), ('rìa trên', (r > .75) & (abs(az - 90) < 30)), ('rìa phải', (r > .75) & (abs(az) < 30)),
            ('rìa dưới', (r > .75) & (abs(az + 90) < 30)), ('rìa trái', (r > .75) & (abs(az) > 150))):
        if m.sum() > 2:
            print('  %-9s %.2f / %.2f' % (nm, np.median(lo_[m]), np.median(hi_[m])))
    good = ok & (np.exp(kn[3].min(-1)) > .5)
    if good.any():
        more = zone(good, ok, shape) > .25
        d = 2 * step * np.sqrt(good.sum() / np.pi)
        x, y = lo + step * np.array([(np.nonzero(good)[0] % shape[1]).mean(), (np.nonzero(good)[0] // shape[1]).mean()])
        print('Vùng nét của ống kính trong khung: rộng khoảng %.0f px%s quanh (%.0f, %.0f); đĩa Mặt Trăng rộng %.0f px' % (d,
            ' trở lên' if more else '', x, y, 2 * sc.R))
        if d < 2 * sc.R and not more:
            print('  -> vùng nét nhỏ hơn đĩa: phần nào của Mặt Trăng chưa lần nào đi qua đó thì sẽ mềm. Lần sau dời Mặt Trăng để từng phía của đĩa lần lượt '
                'nằm trong vùng này, và chỉnh khoảng cách, độ thẳng của điện thoại với thị kính cho vùng nét rộng ra.')
    print('Đã ghi %s.npz, %s.png | %.0f giây' % (a.out, a.out, time.time() - T0))
