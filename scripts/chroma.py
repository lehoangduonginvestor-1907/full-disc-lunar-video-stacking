"""Bước 7. Bản đồ màu thật của mặt đất, tách khỏi ám màu của máy.
  python chroma.py --work W

Màu trong video 4:2:0 rất nhiễu và lẫn ba thứ không phải địa chất: ám màu theo vị trí khung hình, lệch cân bằng trắng từng clip,
và viền màu do lệch kênh (sắc sai ngang). Cách tách: cùng một điểm trên Mặt Trăng được quay ở nhiều vị trí khung khác nhau.
  1) khớp ln(R/G), ln(B/G) = bản đồ mặt đất + hàm trơn theo vị trí khung + hằng số từng clip;
  2) cộng dồn mọi keyframe trên lưới 1/2x, thành hai nửa độc lập (theo clip nếu có từ 2 clip);
  3) viền màu: hồi quy theo gradient sáng đã làm mờ. KHÔNG đo lệch kênh bằng cách căn R-G-B với nhau: ở 4:2:0 chi tiết của cả ba kênh đều lấy từ Y.
Chỉ trục đỏ-xanh dương s = 0,6 lnR - 0,8 lnB mang tín hiệu khoáng vật; trục lục-tím đi theo độ sáng nên bỏ.
Ghi chroma.npz trên lưới chuẩn 640 px (bán kính đĩa 289,66 px), để các tham số thẩm mỹ không phụ thuộc cỡ ảnh."""
import argparse, os, time
import numpy as np, cv2
import moonlib as ml
from moonlib import H, blur

GRID, RG = 640, 289.66
RIDGE = .03  # hướng nào dữ liệu gần như không tách được (Mặt Trăng ít đổi chỗ trong khung) thì kéo ám màu về 0
NK = 4  # số hồi quy viền màu: xuyên tâm r, r^3 và hằng số x, y


# gam màu rộng -> sRGB, tính trên ánh sáng tuyến tính: 9 = BT.2020 (video HDR), 12 = Display P3. Không đổi thì trục đỏ của video HDR nhạt đi gần một nửa
WIDE = {9: ((1.6605, -.5876, -.0728), (-.1246, 1.1329, -.0083), (-.0182, -.1006, 1.1187)),
    12: ((1.2249, -.2247, 0.), (-.042, 1.0419, 0.), (-.0197, -.0786, 1.0979))}


def gamut(clip):
    p = clip.get('prim', 2)
    if p == 2 and clip['space'] in (9, 10):  # file không ghi gam màu nhưng ma trận là BT.2020
        p = 9
    return np.float32(WIDE[p]) if p in WIDE else None


def yuv_coef(space, full):
    """hệ số (R<-V, G<-U, G<-V, B<-U) trên thang Y - nền đen"""
    kr, kb = {5: (.299, .114), 6: (.299, .114), 9: (.2627, .0593), 10: (.2627, .0593)}.get(space, (.2126, .0722))
    k, kg = 1. if full else 219 / 224, 1 - kr - kb
    return 2 * (1 - kr) * k, -2 * kb * (1 - kb) / kg * k, -2 * kr * (1 - kr) / kg * k, 2 * (1 - kb) * k


def basis(sc, nm):
    q = (nm - sc.g[:2]) / sc.rn
    x, y = q[..., 0], q[..., 1]
    r2 = x * x + y * y
    return np.stack([x, y, r2, x * y, x * x - y * y, x * r2, y * r2, r2 ** 2], -1), q, r2


class Warp:
    """đưa Y, U, V của một keyframe về lưới 1/2x của canvas rồi đổi sang R, G, B thang chuẩn (nội suy trên số thực, không lượng tử hóa thêm)"""

    def __init__(s, sc):
        s.sc, s.n = sc, sc.S // 2
        s.coef = {c: yuv_coef(5 if v.get('raw') else v['space'], sc.black == 0) for c, v in sc.clip.items()}
        s.wide = {c: gamut(v) for c, v in sc.clip.items()}

    def up(s, a):
        return cv2.resize(a.astype(np.float32), (s.n, s.n), interpolation=cv2.INTER_LINEAR)

    def lut(s, x):
        return cv2.remap(s.sc.CANON[None], np.clip(x + s.sc.black, 0, 255), np.zeros(x.shape, np.float32),
            cv2.INTER_LINEAR)

    def __call__(s, clip, nm, Y, U, V):
        y = cv2.resize(Y, (U.shape[1], U.shape[0]), interpolation=cv2.INTER_AREA)
        hm = (nm + .5) / 2 - .5
        r, n2 = s.sc.roi(y, hm)
        x0, y0 = np.rint((hm - n2)[0, 0]).astype(int)
        h, w = r.shape
        if min(h, w) < 32:
            return None
        m = s.up(n2)
        g = lambda X, b: cv2.remap(X[y0:y0 + h, x0:x0 + w].astype(np.float32) - b, m, None, cv2.INTER_LINEAR,
            borderMode=ml.CONST, borderValue=0)
        yy, u, v = g(y, s.sc.black), g(U, 128), g(V, 128)
        a, b, c, d = s.coef[clip]
        o = [s.lut(yy + a * v), s.lut(yy + b * u + c * v), s.lut(yy + d * u)]
        if s.wide[clip] is not None:
            o = cv2.split(np.maximum(cv2.transform(cv2.merge(o) ** 2.2, s.wide[clip]), 0) ** (1 / 2.2))
        return o[0], o[1], o[2], yy


def keyframes(sc, K, clip, i0, i1, every=1, qmin=.35):
    """yield (chỉ số, nm, Y, U, V) của các keyframe dùng được trong [i0, i1)"""
    t, NM, D, Q = [K[f'{clip}|{k}'] for k in ('t', 'nm', 'd', 'q')]
    for tt, Y, U, V in ml.frames(sc.clip[clip]['path'], t[i0] - .01, t[i1 - 1] + .01, key=True):
        i = int(np.argmin(abs(t - tt)))
        if i % every or not i0 <= i < i1 or sc.frame_q(Q[i], NM[i], sc.m) < qmin:
            continue
        d = np.where((np.hypot(D[i][..., 0], D[i][..., 1]) < 1.5)[..., None], D[i], 0)
        yield i, ml.compose(NM[i].astype(float), d), Y, U, V


def setup():
    sc = ml.scene()
    if not hasattr(sc, 'm'):
        ref = sc.ref('ref.npy')
        sc.m = sc.mask_nodes(ref)
        sc.K = dict(np.load(sc.work.path('keys.npz')))
        sc.wp = Warp(sc)
        n = sc.S // 2
        lg = 2.2 * np.log(np.maximum(blur(cv2.resize(ref.R, (n, n), interpolation=cv2.INTER_AREA), 1.), 4))
        # d lnG / px video
        sc.lx, sc.ly = [cv2.Sobel(lg, cv2.CV_32F, a, 1 - a, ksize=3, scale=1 / 16) for a in (1, 0)]
    return sc


def job_nodes(a):
    """màu trung bình quanh mỗi nút, để khớp ám màu"""
    clip, i0, i1, every = a
    sc = setup()
    g = sc.grid
    o = []
    for i, nm, Y, U, V in keyframes(sc, sc.K, clip, i0, i1, every, .45):
        w = sc.wp(clip, nm, Y, U, V)
        if w is None:
            continue
        low = np.stack([g.local(x) for x in w[:3]], -1)
        ok = sc.m & (low.min(-1) > 12) & sc.inside(nm, 60 * sc.rn / 1000)
        o.append((nm[ok], low[ok], np.nonzero(ok.ravel())[0]))
    return clip, o


def job_stack(a):
    clip, i0, i1, half, fit = a
    sc = setup()
    F = np.load(sc.work.path(fit))
    n = sc.S // 2
    up = sc.wp.up
    k = list(F['clips']).index(clip)
    A = np.zeros((2, 3 + NK, n, n), np.float32)
    cnt = 0
    for i, nm, Y, U, V in keyframes(sc, sc.K, clip, i0, i1):
        w = sc.wp(clip, nm, Y, U, V)
        if w is None:
            continue
        R, G, B, yy = w
        b, q, r2 = basis(sc, nm)
        wt = np.clip((G - 8) / 22, 0, 1) * np.clip(G / 100, 0, 1) * (up(sc.inside(nm,
            24) * 1.) > .999) * (yy < .967 * (219 if sc.black else 255))
        mr = 2.2 * np.log(np.maximum(R, 1) / np.maximum(G, 1)) - up(b @ F['pR'][k] + F['eR'][k])
        mb = 2.2 * np.log(np.maximum(B, 1) / np.maximum(G, 1)) - up(b @ F['pB'][k] + F['eB'][k])
        Jx, Jy = np.gradient(nm, H, axis=1), np.gradient(nm, H, axis=0)
        det = Jx[..., 0] * Jy[..., 1] - Jx[..., 1] * Jy[..., 0]
        one, zero = np.ones_like(r2), np.zeros_like(r2)
        reg = []
        # lệch kênh trong khung -> trên canvas
        for ex, ey in ((q[..., 0], q[..., 1]), (q[..., 0] * r2, q[..., 1] * r2), (one, zero), (zero, one)):
            reg.append(up((Jy[..., 1] * ex - Jy[..., 0] * ey) / det) * sc.lx + up((-Jx[..., 1] * ex + Jx[...,
                0] * ey) / det) * sc.ly)
        h = i % 2 if half < 0 else half
        for j, v in enumerate([one[0, 0], mr, mb] + reg):
            A[h, j] += wt * v
        cnt += 1
    return A, cnt


def fit_shade(sc, O, fit):
    """y = bản đồ mặt đất tại nút + đa thức theo vị trí khung + hằng số clip"""
    ids = [c for c in sc.ids if O.get(c)]  # clip vài giây có thể không còn keyframe nào dùng được
    if not ids:
        print('Không keyframe nào đủ nét và đủ sáng để đo màu. Bỏ qua bước này; render.py vẫn chạy, ảnh ra không màu.')
        raise SystemExit(0)
    X, L, J, C = [], [], [], []
    for k, c in enumerate(ids):
        for nm, low, j in O[c]:
            X.append(nm)
            L.append(low)
            J.append(j)
            C.append(np.full(len(j), k))
    X, L, J, C = map(np.concatenate, (X, L, J, C))
    J = np.unique(J, return_inverse=True)[1]
    bs = basis(sc, X)[0]
    nb, nc = bs.shape[1], len(ids)
    out = {}
    B = np.concatenate([bs, np.eye(nc)[C]], 1)
    own = np.concatenate([bs, np.ones((len(X), 1))], 1)
    for name, k in (('R', 0), ('B', 2)):
        y = 2.2 * np.log(L[:, k] / L[:, 1])
        c, m, s = ml.shared_fit(y, J, 0 * C, B, RIDGE)
        p, e = np.repeat(c[:, :nb], nc, 0), c[0, nb:]
        txt = 'chung'
        if nc > 1:
            c2, m2, s2 = ml.shared_fit(y, J, C, own, RIDGE)
            # điện thoại bị dịch giữa các clip
            if s2 < .6 * s:
                p, e, m, s, txt = c2[:, :nb], c2[:, nb], m2, s2, 'RIÊNG từng clip'
        e = e - e.mean()
        out['p' + name], out['e' + name] = p, e
        print('  %s/G: tỷ số trung vị %.3f | ám màu theo vị trí khung ±%.1f%% (%s) | lệch giữa các clip ±%.1f%% | nhiễu mỗi phép đo %.2f%%' % (name,
            np.exp(np.median(m)), 100 * np.std((bs * p[C]).sum(1)), txt, 100 * np.std(e), 100 * s))
    np.savez(sc.work.path(fit), clips=np.array(ids), **out)
    # quãng Mặt Trăng đi trong khung ở mỗi clip; clip có dưới 3 keyframe thì không nói lên điều gì
    mv = [np.var([nm.mean(0) for nm, _, _ in O[c]], 0) for c in ids if len(O[c]) > 2] or [np.zeros(2)]
    sp = np.sqrt(np.mean(mv, 0)) / sc.R
    # công thức khớp từ 27 phép thử với 1-8 clip của một đêm, tản 1,6 lần
    return .0023 / max(sp.min(), .01) / np.sqrt(nc), sp, nc


class Fringe:
    """khử viền màu: hồi quy phần tần số cao của màu theo gradient sáng làm mờ ở cỡ khớp nhất"""

    def __init__(s, tot, R2):
        s.w = np.maximum(tot[0], 1e-6)
        s.ok = tot[0] > .2 * np.median(tot[0][tot[0] > 1])
        n = tot.shape[1]
        r = np.hypot(*(np.mgrid[0:n, 0:n] - (n - 1) / 2))
        s.inner = s.ok & (r < R2 - 8)
        s.h = [s.solve(tot, c) for c in (0, 1)]

    def nb(s, a, q, w):
        z = np.where(s.ok, w, 0)
        return blur(a * z, q) / np.maximum(blur(z, q), 1e-6)

    def solve(s, t, c):
        w = s.w
        hp = lambda a: (s.nb(a, .8, w) - s.nb(a, 8., w))[s.inner]
        y = hp(t[1 + c] / w)
        W = w[s.inner]
        best = (9,)
        for q in (1, 1.5, 2, 2.5, 3, 4, 5):
            X = np.stack([hp(s.nb(t[3 + k] / w, q, w)) for k in range(NK)], 1)
            ww = W
            for _ in range(5):
                Xw = X * ww[:, None]
                h = np.linalg.solve(Xw.T @ X + 1e-9 * np.trace(Xw.T @ X) * np.eye(NK), Xw.T @ y)
                e = y - X @ h
                ww = W / (1 + (e / (2.5 * max(1.48 * float(np.median(abs(e))), 1e-6))) ** 2)
            best = min(best, (float(np.average(e ** 2, weights=W) / np.average(y ** 2, weights=W)), q, h),
                key=lambda v: v[0])
        print('  viền màu kênh %s: gradient mờ %.1f px giải thích %.0f%% phần chi tiết màu, lệch kênh (%.2f, %.2f) px' % ('RB'[c],
            best[1], 100 * (1 - best[0]), best[2][2], best[2][3]))
        return best[1:]

    def __call__(s, t):
        w = np.maximum(t[0], 1e-6)
        return [t[1 + c] / w - sum(s.h[c][1][k] * s.nb(t[3 + k] / w, s.h[c][0], w) for k in range(NK)) for c in (0,
            1)]


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--work', required=True,
        help='thư mục làm việc của đêm này (probe.py tạo ra)')
    ap.add_argument('--clips', default='', help='chỉ dùng các clip này')
    ap.add_argument('--out', default='chroma',
        help='tên file kết quả')
    a = ap.parse_args()
    T = time.time()
    sc = ml.Scene(a.work)
    W = sc.work
    sc.ids = [c for c in sc.ids if not a.clips or c in a.clips.split(',')]
    fit = a.out + '_fit.npz'
    if os.path.exists(W.path(a.out + '.npz')):
        os.remove(W.path(a.out + '.npz'))
    if any(c.get('sky') for c in sc.clip.values()):
        print('Clip có nền trời sáng hoặc quay kiểu Log: tỷ lệ các kênh màu không còn đúng sau khi trừ nền trời, bỏ qua bước màu. render.py vẫn chạy, ảnh ra không màu.')
        raise SystemExit(0)
    if sc.J.get('eclipse'):
        print('Đêm nguyệt thực: kênh xanh trong vùng bóng tối rất yếu nên cân bằng trắng dễ làm loang màu; bỏ qua bước màu. render.py vẫn chạy, ảnh ra trung tính.')
        raise SystemExit(0)
    K = np.load(W.path('keys.npz'))
    n = {c: len(K[f'{c}|t']) for c in sc.ids if f'{c}|t' in K}
    parts = lambda c, m: [(int(v[0]), int(v[-1]) + 1) for v in np.array_split(np.arange(n[c]), max(1,
        round(n[c] / m)))]
    every = max(1, sum(n.values()) // 450)
    nw = ml.workers(1.)
    O = {}
    with ml.pool(a.work, nw) as ex:
        for c, o in ex.map(job_nodes, [(c, i, j, every) for c in n for i, j in parts(c, 30)]):
            O.setdefault(c, []).extend(o)
        ptps = [float(np.ptp(low, -1).max()) for v in O.values() for _, low, _ in v if len(low)]
        if ptps and max(ptps) < .5:
            print('Video đơn sắc: không có màu để đo, bỏ qua bước này. Dựng ảnh bằng --style mono.')
            raise SystemExit(0)
        print('Ám màu của máy (%d keyframe):' % sum(len(v) for v in O.values()))
        err, sp, nc = fit_shade(sc, O, fit)
        print('  Sai số màu cỡ lớn ước chừng ±%.4f, tín hiệu khoáng vật cỡ ±0,021 (trong mỗi clip đĩa đi ±%.2f x ±%.2f bán kính, %d clip) -> %s' % (err,
            *sp, nc, 'đủ để làm bản mineral' if err < .006 else 'mineral phải xem kỹ' if err < .011 else 'KHÔNG đủ tin để làm mineral, chỉ nên xuất natural hoặc mono'))
        n = {c: n[c] for c in map(str, np.load(W.path(fit))['clips'])}
        for one in ([True] if len(n) < 2 else [False, True]):  # hai nửa theo clip; clip nào gần như không góp gì thì chia theo cửa sổ
            A = np.zeros((2, 3 + NK, sc.S // 2, sc.S // 2))
            cnt = 0
            for x, k in ex.map(job_stack, [(c, i, j, -1 if one else ic % 2, fit) for ic, c in enumerate(n) for i,
                j in parts(c, 30)]):
                A += x
                cnt += k
            tot = A.sum(0)
            wa, wb, w = A[0, 0], A[1, 0], tot[0]
            I = np.zeros(w.shape, bool)
            if (w > 1).any():
                fr = Fringe(tot, sc.R / 2)
                I = fr.inner & (wa > .15 * np.median(wa[fr.inner])) & (wb > .15 * np.median(wb[fr.inner])) & (np.minimum(wa, wb) > 0)
            if I.sum() > .3 * np.pi * (sc.R / 2) ** 2 * (1 + np.cos(np.radians(sc.J['phase']))) / 2:
                break
        else:
            print('KHÔNG ĐỦ dữ liệu màu: quá ít keyframe nét và đủ sáng. Bỏ qua bước này; render.py vẫn chạy, ảnh ra không màu.')
            raise SystemExit(0)
    (R0, B0), (Ra, Ba), (Rb, Bb) = fr(tot), fr(A[0]), fr(A[1])
    med = lambda v: v - np.median(v[I])
    s, sa, sb = [med(.6 * r - .8 * b) for r, b in ((R0, B0), (Ra, Ba), (Rb, Bb))]
    gm = med(.8 * R0 + .6 * B0)
    wI = I * 1.
    bl = lambda v, q: blur(np.where(I, v, 0), q) / np.maximum(blur(wI, q), 1e-3) if q else v
    print('Đã cộng %d keyframe, hai nửa theo %s. Vùng đo được màu: %.0f%% đĩa' % (cnt,
        'cửa sổ chẵn/lẻ' if one else 'clip', 100 * I.sum() / max(fr.inner.sum(), 1)))
    print('  cỡ chi tiết (px lưới 1/2x): tín hiệu / nhiễu của trục đỏ-xanh')
    for p, q in ((1, 2), (2, 4), (4, 8), (8, 16), (16, 32)):
        f = lambda v: (bl(v, p) - bl(v, q))[I].std()
        N = f((sa - sb) / 2)
        S = np.sqrt(max(f((sa + sb) / 2) ** 2 - N ** 2, 0))
        print('    %2d-%2d: %.4f / %.4f = %.1f lần' % (p, q, S, N, S / N))
    k = RG / (sc.R / 2)
    c1, c2 = (GRID - 1) / 2, (sc.S // 2 - 1) / 2
    M = np.float32([[k, 0, c1 - k * c2], [0, k, c1 - k * c2]])
    to = lambda v, b=0.: cv2.warpAffine(np.asarray(v, np.float32), M, (GRID, GRID),
        flags=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR, borderValue=b)
    np.savez(W.path(a.out + '.npz'), err=err, s=to(s), sa=to(sa), sb=to(sb), gm=to(gm), w=to(w), I=to(wI) > .5,
        lnR=float(np.median(R0[I])), lnB=float(np.median(B0[I])))
    vis = lambda v, q: np.clip((np.where(I, v, -9) + q) / (2 * q) * 255, 0, 255).astype(np.uint8)
    ml.imsave(W.path(a.out + '.png'), np.hstack([vis(bl(s, 1.5), .09), vis(bl((sa - sb) / 2, 1.5), .09), vis(bl(gm,
        1.5), .05)]))
    print(a.out + '.png: trái = trục đỏ-xanh (sáng = nâu, tối = xanh), giữa = sai lệch giữa hai nửa (phải gần như phẳng), phải = trục lục-tím (đã bỏ) | %.0f giây' % (time.time() - T))
