"""Bước 2. Hình học: xoay trường, tỷ lệ, méo ống kính, tâm và bán kính đĩa, hướng bắc, hướng Mặt Trời.
  python geometry.py --work W [--north ĐỘ] [--mirror -1] [--phase ĐỘ]
Khớp SIFT giữa keyframe của mọi clip với một frame mốc. Hướng bắc: hướng nắng cho biết gần đúng, rồi so với assets/moon_template.png.
Ghi poses.npz, geom + canvas + phase + sun_dir vào project.json, và geometry.png để kiểm tra bằng mắt."""
import argparse, os, time
import numpy as np, cv2, moonlib as ml

RT = .4526 * 512  # bán kính đĩa trong ảnh mẫu, px
_ref = None

def feats(Y):
    k = .5 if Y.shape[1] > 2000 else 1.
    s = cv2.resize(Y, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else Y
    kp, d = cv2.SIFT_create(4000, contrastThreshold=.02).detectAndCompute(cv2.createCLAHE(3., (16, 9)).apply(s), None)
    return np.array([(np.array(a.pt) + .5) / k - .5 for a in kp]), d

def grab(path, t):
    for t1, Y, U, V in ml.frames(path, t, t + 12, key=True):
        return t1, np.array(Y)

def job(a):
    global _ref
    cv2.setNumThreads(1)
    cid, path, t, rp, rt, blk, sky, rsky = a
    if _ref is None:
        r = grab(rp, rt)[1]
        _ref = *feats(r), ml.find_disc(r, blk, rsky)
    g = grab(path, t)
    if g is None:
        return None
    k, d = feats(g[1])
    rk, rd, d0 = _ref
    if d is None or len(k) < 30:
        return cid, g[0], None
    m = [x for x, y in cv2.BFMatcher(cv2.NORM_L2).knnMatch(rd, d, k=2) if x.distance < .78 * y.distance]
    if len(m) < 14:
        return cid, g[0], None
    P, Q = np.float32([rk[x.queryIdx] for x in m]), np.float32([k[x.trainIdx] for x in m])
    M, i = cv2.estimateAffinePartial2D(P, Q, method=cv2.RANSAC, ransacReprojThreshold=14 * g[1].shape[1] / 3840,
        maxIters=5000)
    d1 = ml.find_disc(g[1], blk, sky)
    # trăng lưỡi liềm, đĩa nhỏ: ít điểm khớp nhưng vẫn đúng, miễn là tâm và cỡ đĩa suy ra trùng với đĩa đo riêng trong khung đó
    ok = M is not None and d0 and d1 and d0['edge'] >= .6 and d1['edge'] >= .6 and np.hypot(*(M @ [d0['cx'], d0['cy'], 1] - [d1['cx'], d1['cy']])) < .03 * d1['R'] and abs(
        np.hypot(M[0, 0], M[1, 0]) * d0['R'] / d1['R'] - 1) < .02
    if M is None or i.sum() < (12 if ok else 40):
        return cid, g[0], None
    i = i.ravel().astype(bool)
    return cid, g[0], (P[i].astype(float), Q[i].astype(float), d1)

def sim(X, U, w):
    w = w / w.sum()
    mx, mu = w @ X, w @ U
    A, B = (X - mx) @ [1, 1j], (U - mu) @ [1, 1j]
    z = (w * A.conj() * B).sum() / (w * abs(A) ** 2).sum()
    R = np.array([[z.real, -z.imag], [z.imag, z.real]])
    return R, mu - R @ mx

def pose(X, U, it=3):
    w = np.ones(len(X))
    for _ in range(it):
        R, t = sim(X, U, w)
        e = U - (X @ R.T + t)
        w = 1 / (1 + (np.hypot(*e.T) / 1.5) ** 2)
    return R, t, e

def zoom(sc, q, g):
    """tỷ lệ của phép nắn méo tại điểm q (1 = không đổi cỡ)"""
    r = ((q - g[:2]) ** 2).sum(-1) / sc.rn ** 2
    return 1 + g[2] * r + g[3] * r ** 2 + g[4] * r ** 3

def lens_err(sc, P, Q, g, it=3):
    """phần dư theo pixel gốc. Phải chia cho tỷ lệ: nếu không, mô hình chỉ cần bóp nhỏ cả ảnh là sai số giảm giả tạo,
    nhất là khi đĩa gần như đứng yên trong khung (video đã căn giữa, kính có bám sao)"""
    return pose(sc.und(P, g), sc.und(Q, g), it)[2] / np.maximum(zoom(sc, Q, g), .05)[:, None]

def fit_lens(sc, D):
    """Gauss-Newton số, có chuỗi phạt về 'không méo' để không bịa ra méo khi dữ liệu không đủ"""
    c0 = np.array([sc.fw / 2, sc.fh / 2])
    un = np.array([100 * sc.rn / 1000] * 2 + [.01] * 3)

    def res(p):
        g = np.r_[c0 + p[:2] * un[:2], p[2:] * un[2:]]
        o = [lens_err(sc, P, Q, g, 2).ravel() for P, Q in D]
        e = np.concatenate(o)
        s = sc.rn / 1000
        return np.r_[e / s / np.sqrt(1 + (e / s) ** 2 / 4), np.r_[p[:2] / 4, p[2:] / 8] * 3]

    p = np.zeros(5)
    r = res(p)
    lam = 1e-3
    for _ in range(14):
        J = np.stack([(res(p + h) - r) / .05 for h in np.eye(5) * .05], 1)
        A, b = J.T @ J, -J.T @ r
        dp = np.linalg.solve(A + lam * np.diag(np.diag(A)), b)
        q = p + dp
        rq = res(q)
        if rq @ rq < r @ r:
            done = (r @ r - rq @ rq) < 1e-5 * (r @ r)
            p, r, lam = q, rq, lam / 5
        else:
            lam *= 10
            done = lam > 1e6
        if done:
            break
    return np.r_[c0 + p[:2] * un[:2], p[2:] * un[2:]]

def flatten(c, m, q):
    """log sáng, trừ nền mờ q px trong mặt nạ m, chuẩn hóa: so được hai ảnh chụp ở góc nắng khác nhau"""
    f = np.log(c + 8.)
    b = lambda a: ml.blur(a, q)
    z = (f - b(f * m) / np.maximum(b(m), 1e-3)) * m
    return np.clip(z / max(z[m > 0].std(), 1e-6), -2.5, 2.5)


def bright_limb(c, S, R):
    """-> hướng giữa cung rìa sáng (độ; 0 = phải, 90 = dưới), số độ của cung sáng ở vòng 0,94 R"""
    a = np.radians(np.arange(0, 360, 2.))
    r = np.arange(.90, .975, .01)[None] * R
    P = cv2.remap(ml.blur(c, 2), (S / 2 - .5 + r * np.cos(a)[:, None]).astype(np.float32),
        (S / 2 - .5 + r * np.sin(a)[:, None]).astype(np.float32), cv2.INTER_LINEAR).mean(1)
    lit = P > .25 * np.percentile(P, 90)
    return float(np.degrees(np.angle((np.exp(1j * a) * lit).sum())) % 360), float(lit.mean() * 360)


def phase_seen(c, S, R, u):
    """góc pha đo thẳng từ ảnh, sai khoảng 2 độ. Trên mỗi dây cung song song với hướng nắng u, chỗ hết sáng cách giữa dây cung
    cos(góc pha) lần nửa dây cung. Chỉ sai khi có bóng Trái Đất (nguyệt thực)."""
    y, x = np.mgrid[:S, :S].astype(np.float32) - (S - 1) / 2
    q = np.radians(u)
    a, b = (x * np.cos(q) + y * np.sin(q)) / R, (y * np.cos(q) - x * np.sin(q)) / R
    k = np.digitize(a / np.sqrt(np.maximum(1 - b * b, 1e-6)), np.linspace(-1, 1, 101)) * ((abs(b) < .8) & (np.hypot(a, b) < .985))
    f = ml.blur(c, max(R / 150, 1))
    P = np.array([np.median(f[k == i]) if (k == i).sum() > 20 else 0. for i in range(1, 101)])
    t = .25 * np.percentile(P, 97)
    i = int(np.nonzero(P > t)[0].max())
    while i > 0 and P[max(i - 3, 0):i].max() > t:  # đi từ phía nắng vào, bỏ qua vệt tối hẹp
        i -= 1
    if i == 0:
        return 0.
    v = (i + .5 - (P[i] - t) / max(P[i] - P[i - 1], 1e-3)) / 50 - 1
    # đất sát terminator tối hơn ngưỡng nên góc đo được luôn hơi lớn: trừ 4,5 độ (bốn buổi quay thật biết giờ: thừa 5-9 độ, clip giả lập: khoảng 4 độ).
    # Thà ước pha nhỏ đi một chút, vì ước lớn thì đất mờ sát terminator bị coi là đêm rồi bị xóa
    return float(max(np.degrees(np.arccos(np.clip(-v, -1, 1))) - 4.5, 0))


def sun_fit(c, S, R, seen):
    """-> hướng nắng trong ảnh (độ), góc pha (độ), khi các clip chỉ quay tới một phần đĩa (seen = chỗ đã quay tới): tìm cặp số mà phần có nắng tính ra
    trùng nhất với phần sáng trong ảnh. Lấy giữa cung rìa sáng như bright_limb thì lệch hẳn về phía cung được quay, có khi tới 20 độ.
    None = chỉ quay tới phần có nắng (hoặc chỉ phần tối), không thấy ranh giới sáng tối thì hướng nắng nào cũng khớp"""
    n = 192
    sm = lambda x: cv2.resize(x.astype(np.float32), (n, n), interpolation=cv2.INTER_AREA)
    y, x = (np.mgrid[:n, :n] - (n - 1) / 2) / (R * n / S)
    m = (sm(seen) > .99) & (np.hypot(x, y) < .95)
    if m.sum() < 200:
        return None
    f, x, y = sm(ml.blur(c, max(R / 150, 1)))[m], x[m], y[m]
    z, on = np.sqrt(1 - x * x - y * y), f > .25 * np.percentile(f, 97)
    if not .03 < on.mean() < .97:
        return None
    hit = lambda u, i: np.mean((np.sin(i) * (x * np.cos(u) + y * np.sin(u)) + z * np.cos(i) > .078) == on)  # .078: nắng cao 4,5 độ, xem phase_seen
    best = max((hit(np.radians(u), np.radians(i)), u, i) for u in range(0, 360, 6) for i in range(6, 175, 6))
    for d in (3., 1.5, .75, .4):
        for _ in range(4):
            best = max([best] + [(hit(np.radians(best[1] + p * d), np.radians(best[2] + q * d)), best[1] + p * d, best[2] + q * d) for p in (-1, 0, 1) for q in (-1, 0, 1)])
    return float(best[1] % 360), float(np.clip(best[2], 0, 179))


def template(lib):
    """ảnh mẫu trọn đĩa, bắc ở trên, nhìn lại ở bình động của đêm quay. Dựng từ hai đêm thật (một đêm trăng đang lên, một đêm đang tàn)
    và đã khử bóng nắng, nên pha nào cũng có đủ phần sáng để so."""
    T = ml.imload(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'moon_template.png'), 0).astype(np.float32)
    return ml.turn_moon(T, RT, (0, 0), lib)


def find_north(c, R, u, phase, sun, lib=None, north=None):
    """c: ảnh đĩa ở canvas tạm (tâm giữa ảnh). So với ảnh mẫu bắc ở trên -> (phi, mirror, điểm khớp, điểm của giả thuyết hạng nhì, bình động).
    Đường sáng tối luôn gần như đi qua hai cực, nên khi không gần trăng tròn thì hướng nắng u đã cho hướng bắc sai không quá 20 độ. Biết giờ quay thì
    tính được hướng nắng khi bắc ở trên (sun, độ) và chỉ còn sai vài độ; không biết (None) thì thử cả nắng bên phải lẫn bên trái.
    lib None = không biết giờ quay nên cũng không biết bình động. Mặt Trăng lắc tới 8 độ mỗi chiều, đủ để cả hướng đúng lẫn hướng sai đều khớp kém như
    nhau, nên phải dò luôn cả bình động. Khi đó hướng nắng lúc bắc ở trên suy ra từ bình động đang thử và góc pha, vì Mặt Trời luôn ở gần như ngay trên
    xích đạo Mặt Trăng (lệch không quá 1,6 độ). north = (phi, mirror) đặt tay: chỉ dò bình động."""
    n = 512
    Rt = RT
    o = (n - 1) / 2
    a = np.arange(n) - o
    r = np.hypot(*np.meshgrid(a, a)) / Rt
    k = Rt / R
    t = o - k * (c.shape[0] - 1) / 2
    B = ml.blur(cv2.warpAffine(c, np.float32([[k, 0, t], [0, k, t]]), (n, n),
        flags=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR), 1.)
    lit = lambda x: ((ml.blur(x, 4) > .1 * np.percentile(x[r < .9], 97)) & (r < .95)).astype(np.float32)
    flat = lambda x, m: [flatten(x, m, Rt / q) for q in (3, 8, 16)]
    mb = lit(B)
    FB = flat(B, mb)
    memo = {}

    def score(phi, mir, l):
        if l not in memo:
            T = template(l)
            memo[l] = lit(T), flat(T, lit(T))
        mt, FT = memo[l]
        q = np.radians(phi)
        M = np.array([[np.cos(q), -np.sin(q)], [np.sin(q), np.cos(q)]]) @ np.diag([mir, 1])
        W = np.float32(np.c_[M, o * (1 - M.sum(1))])
        w = lambda x: cv2.warpAffine(x, W, (n, n), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
        m = w(mb) * mt > .5
        if m.sum() < 800:
            return -1.
        z = [(w(fb)[m], ft[m]) for ft, fb in zip(FT, FB)]
        z = [(x - x.mean(), y - y.mean()) for x, y in z]
        return float(np.mean([(x * y).sum() / np.sqrt((x * x).sum() * (y * y).sum()) for x, y in z]))

    slack = [3 + 1.6 / max(np.sin(np.radians(phase)), .1)]

    def lean(mir, side, l):
        """hướng bắc suy từ hướng nắng nếu bình động là l; side: nắng từ bên phải (1) hay bên trái (-1) khi bắc ở trên"""
        b = np.radians(l[1])
        d = np.arccos(np.clip(np.cos(np.radians(phase)) / np.cos(b), -1, 1))
        s = np.degrees(np.arctan2(np.sin(b) * np.cos(d), side * np.sin(d)))
        return u - s if mir > 0 else u - 180 + s

    def polish(mir, side, p, l):
        """dò mịn dần hướng bắc và bình động quanh một nghiệm thô"""
        best = score(p, mir, l), p, l
        for h in (2., 1., .5):
            for _ in range(5):
                old = best
                for dp, dl, db in ((1, 0, 0), (-1, 0, 0), (0, 1.5, 0), (0, -1.5, 0), (0, 0, 1.5), (0, 0, -1.5)):
                    if dp and north:
                        continue
                    q = best[1] + dp * h, (float(np.clip(best[2][0] + dl * h, -8.5, 8.5)), float(np.clip(best[2][1] + db * h, -7.5, 7.5)))
                    if phase > 25 and not north:
                        v = lean(mir, side, q[1])
                        q = float(np.clip(q[0], v - slack[0], v + slack[0])), q[1]
                    best = max(best, (score(q[0], mir, q[1]), *q))
                if best == old:
                    break
        return best

    def refine(H):
        """dò mịn hai giả thuyết đứng đầu, để so chúng cho công bằng"""
        return {**H, **{q: polish(*q, *H[q][1:]) for q in sorted(H, key=lambda q: -H[q][0])[:2]}}

    LB = [lib] if lib else [(l, b) for l in (-6., 0., 6.) for b in (-5., 0., 5.)]
    H = {}  # giả thuyết -> (điểm, phi, bình động)
    if north:
        H[north[1], 0] = max((score(north[0], north[1], l), north[0], l) for l in LB)
        if not lib:
            H = refine(H)
    elif phase > 25 and not lib:
        for w in (slack[0], 20.):  # hướng nắng đo từ ảnh có khi sai nhiều (rìa bị che, tối góc): khớp kém thì nới rộng ra rồi tìm lại
            slack[0] = w
            G = {}
            for mir in (1, -1):
                for s in (1, -1):
                    G[mir, s] = max((score(lean(mir, s, l) + d, mir, l), lean(mir, s, l) + d, l) for l in LB for d in np.arange(-w, w + .1, w / max(2, round(w / 4))))
            G = refine(G)
            if not H or max(G.values())[0] > max(H.values())[0] + .05:  # vùng rộng thì dễ gặp nghiệm sai khớp ngang ngửa: phải hơn hẳn mới lấy
                H = G
            if max(H.values())[0] > .25:
                break
    else:
        for mir in (1, -1):
            if phase > 25:
                w = 12 if sun is not None and phase > 60 else 20
                for s in ([sun] if sun is not None else [0., 180.]):
                    base = u - s if mir > 0 else u - 180 + s
                    q = max((score(base + d, mir, lib), -abs(d), base + d) for d in range(-w, w + 1, 2))
                    H[mir, s] = q[0], q[2], lib
            else:
                for s in range(4):
                    H[mir, s] = max((score(p, mir, l), p, l) for l in LB for p in range(90 * s, 90 * s + 90, 4))
        if not lib:
            H = refine(H)
    (mir, _), (s1, p1, l1) = max(H.items(), key=lambda v: v[1][0])
    if s1 < .12 and phase > 60 and sun is not None:  # lưỡi liềm mỏng, đĩa quá nhỏ: không đủ chi tiết để so, tin vào hướng nắng
        return float((u - sun + 180) % 360 - 180), 1, s1, None, l1
    s2 = max([v[0] for k_, v in H.items() if k_[0] != mir or abs((v[1] - p1 + 180) % 360 - 180) > 24] or [-1.])
    if s1 > -1 and not north:
        s1, p1 = max((score(p, mir, l1), p) for p in np.arange(p1 - 3, p1 + 3.1, .25))
    return float((p1 + 180) % 360 - 180), mir, s1, s2, l1 if lib or s1 > .15 else (0., 0.)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--work', required=True,
        help='thư mục làm việc của đêm này (probe.py tạo ra)')
    ap.add_argument('--north', type=float,
        help="đặt hướng bắc bằng tay: lấy số độ 'xoay' đã in ra rồi cộng trừ. Cộng 10 thì ảnh xoay 10 độ ngược chiều kim đồng hồ")
    ap.add_argument('--mirror', type=int, default=1,
        help='-1 nếu ảnh bị lật gương (chỉ dùng cùng --north)')
    ap.add_argument('--phase', type=float,
        help='góc pha (0 = trăng tròn, 90 = bán nguyệt, 180 = trăng non); mặc định tính từ giờ quay trong file')
    ap.add_argument('--every', type=float, default=3.,
        help='cứ bao nhiêu giây lấy một keyframe để đo hình học')
    a = ap.parse_args()
    T0 = time.time()
    from concurrent.futures import ProcessPoolExecutor
    W = ml.Work(a.work)
    W.save(geom=None, canvas=None)
    sc = ml.Scene(a.work)
    C = [sc.clip[i] for i in sc.ids]
    rc = max((c for c in C if c['full'] > .3), key=lambda c: c['sharp'], default=max(C, key=lambda c: c['sharp']))
    # Frame mốc: đĩa trọn khung, gần tâm khung, và khớp được nhiều điểm nhất với các frame khác. Chỉ xét vị trí thì có khi trúng một frame nhòe
    cand = [q for q in (grab(rc['path'], ml.spot(rc, ml.secs(rc) * f)) for f in (.12, .28, .42, .5, .58, .72, .88)) if q]
    cand = cand or [q for q in [grab(rc['path'], max(ml.spot(rc, 0) - .01, 0))] if q]  # đoạn dùng được chỉ vừa một keyframe
    if not cand:
        raise SystemExit('Trong đoạn dùng được của clip %s không có keyframe nào. Nới "spans" của nó trong project.json (null = cả clip) rồi chạy lại.' % rc['id'])
    rsky = bool(rc.get('sky'))
    cand = [(q[0], ml.find_disc(q[1], sc.black, rsky), feats(q[1])) for q in cand]
    cand = [q for q in cand if q[1] and q[1]['edge'] >= .6] or [q for q in cand if q[1]] or cand
    cand = [q for q in cand if q[1] and q[1]['full']] or cand
    hit = np.zeros((len(cand),) * 2)
    for i in range(len(cand)):
        for j in range(i):
            p, q = cand[i][2][1], cand[j][2][1]
            if p is not None and q is not None and min(len(p), len(q)) > 2:
                hit[i, j] = hit[j, i] = sum(x.distance < .78 * y.distance for x, y in cv2.BFMatcher(cv2.NORM_L2).knnMatch(p, q, k=2))
    off = [np.hypot(q[1]['cx'] / sc.fw - .5, q[1]['cy'] / sc.fh - .5) if q[1] else .5 for q in cand]
    rt = cand[int(np.argmax((hit.sum(1) + 1) * (1 - np.array(off))))][0]
    # clip ngắn vẫn cần vài mốc để biết Mặt Trăng trôi nhanh chậm ra sao
    jobs = [(c['id'], c['path'], float(t), rc['path'], rt, sc.black, bool(c.get('sky')), rsky) for c in C for v0, v1 in ml.spans(c) for t in np.arange(max(v0 - .01, 0),
        max(v1 - min(1.2, .2 * (v1 - v0)), v0 + .1), min(a.every, max((v1 - v0) / 6, .3)))]
    jobs.append((rc['id'], rc['path'], max(float(rt) - .005, 0), rc['path'], rt, sc.black, rsky, rsky))  # chính frame mốc: tư thế của nó phải đúng tuyệt đối
    O = []
    with ProcessPoolExecutor(ml.workers(.9, 12), mp_context=ml.CTX) as ex:
        for r in ex.map(job, jobs, chunksize=4):
            if r:
                O.append(r)
    O = list({r[:2]: r for r in O}.values())  # clip vài giây: hai mốc xin gần nhau có thể rơi vào cùng một keyframe
    good = [r for r in O if r[2]]
    if not good:
        raise SystemExit('Không keyframe nào khớp được với frame mốc: clip quá mờ, quá tối, hoặc đĩa quá nhỏ. Xem probe.png; bỏ các clip hỏng (đổi "use" thành false trong project.json) rồi chạy lại.')
    print('Keyframe khớp được %d/%d (frame mốc %s, giây %.0f)' % (len(good), len(O), rc['id'], rt))
    rng = np.random.default_rng(1)
    sub = [good[i] for i in np.linspace(0, len(good) - 1, min(len(good), 140)).astype(int)]
    D = [(P[k], Q[k]) for _, _, (P, Q, _d) in sub for k in [rng.permutation(len(P))[:160]]]
    med = lambda g: np.median([np.median(np.hypot(*lens_err(sc, P, Q, g).T)) for P, Q in D])
    r0 = med(sc.g)
    # chỉ khớp méo xuyên tâm khi các điểm khớp thật sự thay đổi khoảng cách tới tâm khung (kính bám sao chỉ xoay quanh tâm khung -> không tách được méo với tỷ lệ)
    c_mid = np.array([sc.fw / 2, sc.fh / 2])
    dr_rad = np.concatenate([np.abs(np.hypot(*(Q - c_mid).T) - np.hypot(*(P - c_mid).T)) for P, Q in D])
    R_pr = float(np.median([c['R'] for c in C if c.get('R')] or [sc.fh / 4]))
    rad_mv = float(np.percentile(dr_rad, 90)) / max(R_pr, 1.)
    if rad_mv < .05:
        print('Đĩa gần như không đổi khoảng cách tới tâm khung (%.2f bán kính): bỏ qua mô hình méo' % rad_mv)
        g, r1 = sc.g, r0
    else:
        g = fit_lens(sc, D)
        r1 = med(g)
        bend = np.abs(zoom(sc, np.concatenate([Q for P, Q in D]), g) - 1)
        if r1 > .97 * r0 or np.percentile(bend, 99) > .15:
            print('Không thấy méo ống kính đáng kể, bỏ qua mô hình méo' if r1 > .97 * r0 else
                'Mô hình méo ra con số vô lý (%.0f%% ở mép) vì đĩa gần như đứng yên trong khung: bỏ qua, coi như không méo' % (100 * np.percentile(bend, 99)))
            g, r1 = sc.g, r0
    # đĩa: gộp điểm rìa của nhiều keyframe; ưu tiên đĩa có rìa thật (edge >= 0,6) và khớp cỡ đĩa của probe
    has_d = [r for r in good if r[2][2]]
    clean_d = [r for r in has_d if r[2][2]['edge'] >= .6 and (not sc.clip[r[0]].get('R') or abs(r[2][2]['R'] / sc.clip[r[0]]['R'] - 1) < .16)]
    if not clean_d:
        clean_d = [r for r in has_d if r[2][2]['edge'] >= .6]
    if not clean_d:
        print('CHÚ Ý: không khung nào vượt ngưỡng rìa sạch (edge >= 0,6); tạm dùng toàn bộ khung tìm được')
        clean_d = has_d
    full = [r for r in clean_d if r[2][2]['full']]
    part = not full  # không khung nào chứa trọn đĩa: lấy cung rìa của nhiều khung rải khắp buổi quay, mỗi khung cho một phần vòng tròn
    full = full or clean_d
    full = [full[i] for i in np.linspace(0, len(full) - 1, min(len(full), 30 if part else 10)).astype(int)]
    edge = []
    for cid, t, (P, Q, d) in full:
        q = ml.limb_points(grab(sc.clip[cid]['path'], t - .01)[1], d, sc.black)
        edge.append(q[abs(ml.fit_circle(q, tol=1.5)[3]) < 4])

    def circle(g):
        """vòng tròn khớp vào rìa sáng gộp từ các khung trên, nếu ống kính méo theo mô hình g"""
        pts = []
        for (cid, t, (P, Q, d)), q in zip(full, edge):
            M, tr, _ = pose(sc.und(P, g), sc.und(Q, g), 4)
            pts.append((sc.und(q, g) - tr) @ np.linalg.inv(M).T)
        return ml.fit_circle(np.concatenate(pts), tol=1.5, it=12)

    if g is not sc.g:
        # Phép thử độc lập: rìa Mặt Trăng tròn. Đĩa ít đi lại trong khung thì điểm khớp không đủ để đo méo, mô hình bẻ ảnh theo nhiễu và rìa méo đi
        (_, _, q0, e0), (_, _, q1, e1) = circle(sc.g), circle(g)
        e0, e1 = float(np.median(abs(e0))), float(np.median(abs(e1)) * q0 / q1)  # mô hình bóp nhỏ cả ảnh thì phần dư tính bằng px cũng nhỏ đi
        if e1 > 1.1 * e0 + .05:
            print('Mô hình méo làm rìa Mặt Trăng kém tròn đi (%.2f -> %.2f px): bỏ qua, coi như không méo' % (e0, e1))
            g, r1 = sc.g, r0
    sc.g = g
    print('Sai số hình học trung vị: %.2f px khi bỏ qua méo -> %.2f px khi có mô hình méo | tâm méo (%.0f, %.0f), a = %.4f %.4f %.4f' % (r0,
        r1, *g))
    poses = {}
    for cid, t, (P, Q, d) in good:
        R, tr, e = pose(sc.und(P), sc.und(Q), 4)
        poses.setdefault(cid, []).append((t, R[0, 0], R[1, 0], *tr))
    poses = {k: np.array(sorted(v)) for k, v in poses.items()}
    lost = [i for i in sc.ids if i not in poses]
    if lost:
        print('LOẠI clip không khớp được frame nào:', lost)
        W.save(clips=[dict(c, use=c['use'] and c['id'] not in lost,
            reason='không khớp được với frame mốc' if c['id'] in lost else c['reason']) for c in sc.J['clips']])
    np.savez(W.path('poses.npz'), **poses)
    for k, v in poses.items():
        s = np.hypot(v[:, 1], v[:, 2])
        q = np.degrees(np.arctan2(v[:, 2], v[:, 1]))
        print('  %-22s xoay %7.2f -> %7.2f độ | tỷ lệ %.4f..%.4f | trôi %.1f px/s' % (k, q[0], q[-1], s.min(), s.max(),
            np.hypot(*np.polyfit(v[:, 0], v[:, 3:], 1)[0]) if len(v) > 2 else 0))
    cx, cy, R, e = circle(g)
    R = float(R)
    S = int(np.ceil(2 * (R * 1.08 + 12) / 32 / 2) * 64)
    er = float(np.median(abs(e)))
    print('Đĩa: bán kính %.2f px, lệch trung vị %.2f px (núi ở rìa làm lệch 1-2 px là bình thường), canvas %d px' % (R, er, S))
    if er > .005 * R:
        print('  XEM LẠI: rìa sáng lệch nhiều (%.2f px = %.1f%% bán kính), kiểm tra geometry.png xem vòng tròn có ôm khít rìa không.' % (er, 100 * er / R))
    utc = C[len(C) // 2]['utc']
    sc.poses = {**poses, '_': np.array([[0., 1, 0, 0, 0]])}
    cv = dict(S=S, R=R, X0=[float(cx), float(cy)], phi=0., mirror=1)
    shots = [(grab(rc['path'], rt - .01)[1], '_', 0.)]
    if part:
        shots += [(grab(sc.clip[i]['path'], t - .01)[1], i, t) for i, t, _ in [good[k] for k in np.linspace(0, len(good) - 1, min(len(good), 24)).astype(int)]]

    def view():
        """mặt đĩa ở hướng đang xét"""
        sc.set_canvas(cv)
        return sc.mosaic(shots) if part else sc.canon(shots[0][0], sc.nodes_map('_', 0))

    def sunlight(c):
        """-> hướng nắng trong ảnh, góc pha đo từ ảnh, số độ của cung rìa sáng"""
        u, arc = bright_limb(c, S, R)
        if part:
            hit = np.max([sc.margin(sc.nodes_map(i, t), 12, 13) for _, i, t in shots], 0)
            return *(sun_fit(c, S, R, sc.grid.dense(hit) > .5) or (u, None)), arc
        return u, phase_seen(c, S, R, u), arc

    c = view()
    sun, seen, _ = sunlight(c)
    ph = ml.phase_angle(utc) if utc else None
    utc_user = any(c_.get('utc_user') for c_ in C)
    has_sky = any(c_.get('sky') for c_ in C)
    eclipse = False
    if a.phase is not None:
        ph = a.phase
    elif ph is None and seen is None:
        ph = 0.
        print('CHÚ Ý: file không có giờ quay, và không clip nào quay tới ranh giới sáng tối nên không đo được góc pha. Tạm coi như trăng tròn. '
            'Hỏi người dùng quay lúc nào rồi chạy lại probe.py với --utc, hoặc chạy lại bước này với --phase.')
    elif ph is None:
        ph = seen
        print('CHÚ Ý: file không có giờ quay. Góc pha và hướng bắc đo từ ảnh, có thể lệch vài độ. Hỏi người dùng quay lúc nào rồi chạy lại probe.py với --utc.')
    elif seen is None:
        print('Các clip chỉ quay tới phần có nắng, không thấy ranh giới sáng tối: góc pha và hướng nắng tính từ giờ quay trong file')
    elif abs(ph - seen) > 10 and ph < 9:
        eclipse = ph < 3
        print('CHÚ Ý: theo giờ trong file thì trăng gần tròn, nhưng trong ảnh có một phần đĩa tối. Đêm nguyệt thực thì đúng là vậy; '
            'không phải thì đồng hồ của máy sai, hỏi người dùng quay lúc nào rồi chạy lại probe.py với --utc.')
    elif seen < ph - (20 if has_sky else 10) or seen > ph + 20:
        if utc_user:
            print('CHÚ Ý: giờ --utc bạn nhập (%s UTC) cho góc pha %.0f độ, nhưng đo từ ảnh là khoảng %.0f độ (vẫn giữ giờ --utc bạn nhập; kiểm tra lại nếu sai).' % (utc.replace('T', ' ')[:16], ph, seen))
        else:
            print('CHÚ Ý: đồng hồ của máy sai. Giờ trong file là %s UTC, lúc đó góc pha là %.0f độ, nhưng trong ảnh là khoảng %.0f độ. '
                'Bỏ giờ này và lấy góc pha theo ảnh; biết giờ đúng thì chạy lại probe.py với --utc.' % (utc.replace('T', ' ')[:16], ph, seen))
            ph, utc = seen, ''
            W.save(clips=[dict(c, utc='') for c in W.load()['clips']])
    lib = ml.libration(utc) if utc else None
    if a.north is not None:
        cv.update(phi=a.north, mirror=a.mirror)
        print('Hướng bắc đặt tay: %.1f độ%s' % (a.north, ', lật gương' if a.mirror < 0 else ''))
        lib = lib or find_north(c, R, 0., ph, None, None, (a.north, a.mirror))[4]
    else:
        # không đo được hướng nắng thì dò đủ mọi hướng, như lúc trăng tròn
        phi, mir, s1, s2, lib = find_north(c, R, sun, 0. if seen is None else ph, ml.sun_side(utc) if utc else None, lib)
        cv.update(phi=phi, mirror=mir)
        if s2 is None:
            print('Hướng bắc: xoay %.2f độ, tính từ hướng nắng và giờ quay (phần có nắng quá ít chi tiết để so với ảnh mẫu, điểm khớp %.2f), sai khoảng 5 độ. '
                'Ống kính có gương chéo thì ảnh bị lật mà bước này không biết: khi đó chạy lại với --north %.0f --mirror -1' % (phi, s1,
                (sun - 180 + ml.sun_side(utc) + 180) % 360 - 180))
        else:
            print('Hướng bắc: xoay %.2f độ%s, điểm khớp %.2f (giả thuyết hạng nhì %.2f) -> %s' % (phi,
                '' if mir == 1 else ', ảnh bị LẬT GƯƠNG và đã lật lại', s1, s2,
                'tin được' if s1 > .2 and s1 - s2 > .12 else 'KHÔNG CHẮC: nhìn geometry.png, nếu sai thì chạy lại với --north'))
    if not utc:
        print('Bình động dò từ ảnh: kinh độ %.1f, vĩ độ %.1f độ' % lib)
    c = view()
    u, ok, arc = sunlight(c)
    if ok is None and utc:
        u = ml.sun_side(utc) % 360
    elif arc > 330:
        # gần trăng tròn: cả vòng rìa đều sáng, độ sáng không còn chỉ được hướng nắng
        up = ml.waxing(utc) if utc else -1
        u = 0. if up > 0 else 180.
        print('Cả vòng rìa đều sáng (gần trăng tròn): hướng nắng lấy theo ngày, trăng đang', 'lên' if up > 0 else 'tàn')
    print('Hướng Mặt Trời: góc %.0f độ trong ảnh (0 = phải, 90 = dưới, 180 = trái) | góc pha %.1f độ (0 = trăng tròn, 90 = bán nguyệt), '
        '%s' % (u, ph, 'không đo được từ ảnh' if seen is None else 'đo từ ảnh được %.0f độ' % seen))
    W.save(geom=[float(v) for v in g], canvas=cv, phase=float(ph), sun_dir=u, ref_frame=[rc['id'], float(rt)], part=part,
        eclipse=eclipse, lib=lib, features=ml.crater_xy(lib))
    v = cv2.cvtColor(np.clip(c * 255 / max(np.percentile(c, 99.8), 1), 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)
    cv2.circle(v, (S // 2, S // 2), int(round(R)), (0, 200, 255), 1, cv2.LINE_AA)
    for k, (x, y) in ml.crater_xy(lib).items():
        p = (int(S / 2 + x * R), int(S / 2 + y * R))
        cv2.circle(v, p, 14, (0, 255, 0), 1, cv2.LINE_AA)
        cv2.putText(v, k, (p[0] + 16, p[1] + 5), cv2.FONT_HERSHEY_SIMPLEX, .5, (0, 255, 0), 1, cv2.LINE_AA)
    q = np.radians(u)
    cv2.arrowedLine(v, (int(S / 2 + 1.06 * R * np.cos(q)), int(S / 2 + 1.06 * R * np.sin(q))),
        (int(S / 2 + .93 * R * np.cos(q)), int(S / 2 + .93 * R * np.sin(q))), (0, 255, 255), 2, cv2.LINE_AA)
    ml.imsave(W.path('geometry.png'), v)
    print('Kiểm tra bằng mắt: %s (bắc ở trên, vòng tròn ôm khít rìa sáng, tên miệng hố nằm đúng chỗ) | %.0f giây' % (W.path('geometry.png'),
        time.time() - T0))
