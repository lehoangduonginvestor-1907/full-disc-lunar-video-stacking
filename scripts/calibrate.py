"""Bước 3. Ảnh mốc, tự hiệu chuẩn quang trắc, chấm độ nét từng vùng của từng cửa sổ (1 cửa sổ = 1 đoạn giữa hai keyframe).
  python calibrate.py --work W
Vì sao phải hiệu chuẩn sáng trước khi chấm độ nét: đường cong tông của điện thoại làm frame tối trông nét hơn thật, thứ hạng clip bị đảo.
Cách hiệu chuẩn: cùng một điểm trên Mặt Trăng được quay ở nhiều vị trí khung và nhiều mức sáng -> tách được đường cong tông, tối góc, độ sáng clip.
Ghi ref.npy, photo.npz, keys.npz, rank.npz, calibrate.png."""
import argparse, os, re, time
import numpy as np, cv2, moonlib as ml
from geometry import flatten, template, RT

def seg(a):
    cid, t0, n, rp = a
    sc = ml.scene()
    ref = sc.ref(rp)
    m = sc.mask_nodes(ref)
    acc, cov = np.zeros((2, sc.S, sc.S))
    ws = 0
    nm = None
    st = []
    for t, Y, U, V in ml.frames(sc.clip[cid]['path'], t0, t0 + n / sc.clip[cid]['fps']):
        nm, d, q = sc.align(Y, cid, t, ref, nm=nm)
        g = ref.lw / np.maximum(q[..., 2], 8)
        c = sc.grid.dense(sc.margin(nm, 4, 24))  # chỗ khung không chứa tới thì không được tính vào trung bình
        F = sc.canon(Y, ml.compose(nm, ml.blur(d, 1.)), cv2.INTER_LANCZOS4) * sc.grid.dense(np.clip(g, .4, 2.5))
        w = max(sc.frame_q(q, nm, m), .05) ** 2
        acc += F * w * c
        cov += w * c
        ws += w
        mi = m & sc.inside(nm, 8)
        st.append(np.median(np.hypot(*d[mi].T)) if mi.any() else 9.)
    return acc / max(ws, 1e-9), ws / max(len(st), 1), np.median(st) if st else 9, cov / max(ws, 1e-9)

def scan(a):
    cid, t0, t1, rp = a
    sc = ml.scene()
    ref = sc.ref(rp)
    o = []
    for t, Y, U, V in ml.frames(sc.clip[cid]['path'], t0, t1, key=True):
        nm, d, q = sc.align(Y, cid, t, ref)
        o.append((t, nm.astype(np.float32), d.astype(np.float32), q.astype(np.float32)))
    return cid, o

def scan_all(work, sc, rp, name):
    J = [(i, float(t), float(t) + 8, rp) for i in sc.ids for t in np.arange(0, sc.clip[i]['dur'], 8.)
        if any(a < t + 8 and b >= t for a, b in ml.spans(sc.clip[i]))]
    R = {}
    with ml.pool(work, ml.workers(.7)) as ex:
        for c, o in ex.map(scan, J):
            R.setdefault(c, []).extend(o)
    K = {f'{c}|{k}': np.array([x[i] for x in o]) for c, o in R.items() if o for i, k in enumerate(('t', 'nm', 'd',
        'q'))}
    np.savez(sc.work.path(name), **K)
    return K

def slope_of(sc, K, ref):
    """Bậc mã hóa đo từ chính Mặt Trăng: độ sáng giảm dần về phía terminator theo quy luật đã biết (Lommel-Seeliger pha Lambert), so độ dốc
    ấy với độ dốc của mức sáng trong file. Vùng nắng xiên ngoài đời tối nhanh hơn công thức nên số thô thấp đi 1,45 lần, đo trên hai đêm thật.
    -> bậc (1 = tuyến tính, 2,2 = video thường) hoặc None khi gần trăng tròn hay quá ít dữ liệu"""
    g, i, u = sc.grid, np.radians(sc.J['phase']), np.radians(sc.J['sun_dir'])
    x, y = (g.GX - (sc.S - 1) / 2) / sc.R, (g.GY - (sc.S - 1) / 2) / sc.R
    z = np.sqrt(np.clip(1 - x * x - y * y, 0, 1))
    m0 = np.sin(i) * (x * np.cos(u) + y * np.sin(u)) + z * np.cos(i)
    A = np.interp(np.degrees(i), [0, 30, 60, 90], [1, .8, .6, .4])
    m = (m0 > .12) & (z > .35) & (ref.w > .8)
    X = np.log(np.maximum(2 * A * m0 / np.maximum(m0 + z, 1e-6) + (1 - A) * m0, 1e-3))
    if m.sum() < 60 or X[m].std() < .12:
        return None
    o = []
    for c in sc.ids:
        for q, nm in list(zip(K.get(f'{c}|q', []), K.get(f'{c}|nm', [])))[::3]:
            k = m & sc.inside(nm, 8) & (q[..., 2] > 6) & (q[..., 0] > .35)
            if k.sum() < .6 * m.sum():
                continue
            T, l, w = np.column_stack([X[k], np.ones(k.sum())]), np.log(q[..., 2][k]), np.ones(k.sum())
            for _ in range(6):
                p = np.linalg.lstsq(T * w[:, None] ** .5, l * w ** .5, rcond=None)[0]
                e = l - T @ p
                w = 1 / (1 + (e / (2.96 * np.median(abs(e)) + 1e-9)) ** 2)
            o.append(1.45 / max(p[0], .1))
    return float(np.median(o)) if len(o) > 2 else None

def anchor(kind, clips, slope=None):
    """đường cong tông làm điểm tựa: ln(ánh sáng thật / gamma 2,2) tại 13 nút -> (giá trị, tên)"""
    f = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'tone_note20_video.npz')
    note = ''
    if kind == 'auto':
        trc = [c.get('trc', 0) for c in clips]
        kind = {18: 'hlg', 16: 'pq'}.get(max(set(trc), key=trc.count), 'phone')
        raw = max(c.get('raw', 0) for c in clips)
        if any(c.get('log') for c in clips):
            kind = 'none'
        elif raw:  # SER, AVI thô: camera thiên văn thường ghi tuyến tính, nhưng file do PIPP xuất từ video thì không
            kind = '1' if (slope or (1 if raw > 8 else 9)) < (3.2 if raw > 8 else 1.5) else 'phone'
            note = ', ' + ('đo được bậc %.1f' % slope if slope else 'KHÔNG đo được (gần trăng tròn hoặc ít dữ liệu), tạm đoán theo loại file; nếu ảnh gắt hay bệt thì thử --tone linear hoặc --tone phone')
        if raw > 8:  # moonlib đã mã hóa căn bậc hai lúc đọc file trên 8 bit
            kind = '2' if kind == '1' else '4.4'
    if kind == 'linear':
        kind = '2' if max(c.get('raw', 0) for c in clips) > 8 else '1'
    if re.fullmatch(r'[\d.]+', kind):
        v = (float(kind) - 2.2) * np.log(np.load(f)['kn'])
        return v - v[4], ('file tuyến tính' if float(kind) <= 2 else 'gamma ' + kind) + note
    if kind in ('none', 'pq'):  # PQ đã được moonlib đổi sang gamma 2,2 lúc đọc
        return np.zeros(13), 'gamma 2,2 chuẩn' + (', đã đổi từ HDR PQ' if kind == 'pq' else '')
    if kind == 'hlg':
        y = np.clip(np.load(f)['kn'], 1e-3, 1)
        v = np.log(np.where(y <= .5, y * y / 3, (np.exp((y - .55991073) / .17883277) + .28466892) / 12)) - 2.2 * np.log(y)
        return v - v[4], 'chuẩn HDR HLG'
    return np.load(f if kind == 'phone' else kind)['sk'], 'điện thoại (đo trên Galaxy Note 20)' if kind == 'phone' else kind

def akimov(i, m0, m):
    """độ sáng của mặt đất theo góc nắng, đã bỏ suất phản chiếu (hàm đĩa Akimov): i góc pha (radian), m0, m cosin góc tới và góc nhìn"""
    m0, m = np.maximum(m0, 1e-3), np.maximum(m, 1e-3)
    g = np.arctan((m0 / m - np.cos(i)) / max(np.sin(i), 1e-3))
    b = np.clip(m / np.cos(g), 1e-3, 1)
    return np.maximum(np.cos(i / 2) * np.cos(np.pi / (np.pi - i) * (g - i / 2)), 1e-4) * b ** (i / (np.pi - i)) / np.cos(g)

def moon_light(sc, ref):
    """Mặt Trăng làm thước đo: ln độ sáng của từng nút phải có đêm nay, từ bản đồ độ sáng mặt đất (assets/moon_light.png, dựng từ hai đêm quay thật ở
    thang chuẩn của bộ công cụ) và góc nắng -> (ln độ sáng, độ tin 0..1), hoặc None khi hoa văn không khớp (hướng bắc sai, lật gương, lưỡi liềm).
    Hai đêm ấy cách nhau 10 tháng, trăng lên và trăng tàn, mà khớp nhau trong 5-8%; hệ số 1,21 là của thang chuẩn, đo cùng lúc."""
    f = os.environ.get('MOON_LIGHT') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'moon_light.png')
    if not os.path.exists(f):
        return None
    T = ml.imload(f, 1).astype(np.float32)
    n, lib = T.shape[0], sc.J.get('lib') or (0, 0)
    Rt = .4526 * n
    W = ml.turn_moon(T[..., 1] / 255, Rt, (0, 0), lib)
    A = ml.turn_moon((T[..., 0] - 128) / 80 * T[..., 1] / 255, Rt, (0, 0), lib) / np.maximum(W, 1e-3)
    g, i, u = sc.grid, np.radians(sc.J['phase']), np.radians(sc.J['sun_dir'])
    x, y = (g.GX - (sc.S - 1) / 2) / sc.R, (g.GY - (sc.S - 1) / 2) / sc.R
    z = np.sqrt(np.clip(1 - x * x - y * y, 0, 1))
    m0 = np.sin(i) * (x * np.cos(u) + y * np.sin(u)) + z * np.cos(i)
    at = lambda q: cv2.remap(ml.blur(q, .5 * ml.H / sc.R * Rt), (x * Rt + (n - 1) / 2).astype(np.float32), (y * Rt + (n - 1) / 2).astype(np.float32), cv2.INTER_LINEAR)
    G = at(A) + 1.21 * np.log(akimov(i, m0, z))
    c = at(W) * ml.smooth(m0, .06, .3) * ml.smooth(z, .12, .3) * (ref.w > .9)
    # so hoa văn biển và cao nguyên sau khi bỏ phần sáng tối trải rộng
    k = (c > .3) & (ref.lw > 6)
    if k.sum() < 40:
        return None
    P = np.stack([np.ones(k.sum()), x[k], y[k], x[k] ** 2, x[k] * y[k], y[k] ** 2], 1)
    a, b = [v - P @ np.linalg.lstsq(P, v, rcond=None)[0] for v in (np.log(ref.lw[k]), G[k])]
    r = float((a * b).sum() / np.sqrt((a * a).sum() * (b * b).sum()))
    return (G, c, r) if r > (.5 if k.sum() >= 80 else .75) else None  # ít nút thì đòi khớp chặt hơn, tránh giống nhau do tình cờ

LAM, LAM1 = .001, .05  # lực kéo đường cong tông về điểm tựa khi có nhiều clip và khi chỉ có 1 clip

def moon_gap(Y, U, J, g, moon, kn, off):
    """So độ sáng mặt đất đo được (g, từng nút) với bản đồ -> (phần phải thêm vào đường cong tông tại 13 nút, độ lệch còn lại sau khi thêm, tối góc
    bậc hai còn sót [dốc x, dốc y, cong]). U: chỗ của phép đo trong khung, tính bằng bán kính đĩa. off: phần đã thêm ở các vòng trước."""
    G, C = moon
    nk, w0 = len(kn), C[J] / np.maximum(np.bincount(J, minlength=len(G)), 1)[J]
    # độ lệch giữa bản đồ và Mặt Trăng thật trải thành mảng nên cả đĩa chỉ có khoảng 30 phép đo độc lập, đĩa nhỏ thì ít hơn
    w0 = min(30, (C > .2).sum() / 5) * w0 / w0.sum()
    i = np.clip(np.searchsorted(kn, Y) - 1, 0, nk - 2)
    f = (Y - kn[i]) / (kn[i + 1] - kn[i])
    M = np.zeros((len(Y), nk + 4))
    M[np.arange(len(Y)), i], M[np.arange(len(Y)), i + 1] = 1 - f, f
    M[:, nk:] = np.stack([-np.ones(len(Y)), -U[:, 0], -U[:, 1], -(U ** 2).sum(1)], 1)
    b, sm, w = (G - g)[J], .1, w0
    # độ dốc theo ln mức sáng đổi từ từ (0,2 mỗi nút), bậc chung khác máy mẫu cỡ 0,4; ít bằng chứng thì ở lại gần máy mẫu
    d1 = np.diff(np.eye(nk), axis=0) / np.diff(np.log(kn))[:, None]
    q = np.histogram(Y, kn, weights=w0)[0]
    P1 = np.diff(d1, axis=0).T @ np.diff(d1, axis=0) / .2 ** 2 + np.outer(q @ d1, q @ d1) / q.sum() ** 2 / .4 ** 2
    P = np.diag(np.r_[np.full(nk, 1e-2), 1e-6, np.full(3, 1 / .5 ** 2)])
    P[:nk, :nk] += P1
    pull = np.r_[P1 @ off, np.zeros(4)]
    for _ in range(12):
        A = (M * w[:, None]).T @ M / sm ** 2 + P
        x = np.linalg.solve(A, (M * w[:, None]).T @ b / sm ** 2 - pull)
        e = M @ x - b
        o = np.argsort(abs(e))
        c = np.cumsum(w0[o])
        sm = max(1.48 * float(abs(e)[o][np.searchsorted(c, c[-1] / 2)]), .04)
        w = w0 / (1 + (e / (2.5 * sm)) ** 2)
    return x[:nk] - x[4], sm, x[nk + 1:]

def photocal(sc, K, ref, tone, moon=None):
    """Tách đường cong tông, tối góc và độ sáng mặt đất từ cùng một điểm trên Mặt Trăng nằm ở nhiều chỗ trong khung.
    tone: đường cong tông đã biết (13 nút) làm điểm tựa; dữ liệu đủ phong phú sẽ tự lấn át nó, dữ liệu nghèo (1 clip) thì dựa vào nó.
    Tối góc của máy đặt sau thị kính rất mạnh (tối đi 2-4 lần trong một bán kính đĩa), gần tròn đều quanh một tâm thường nằm lệch khỏi giữa khung,
    và tâm ấy xê dịch chút ít giữa các clip. Ràng buộc dưới đây viết theo đúng hình dạng đó: phạt độ méo khỏi hình tròn và phạt đạo hàm bậc ba,
    không phạt độ cong; phạt độ cong thì tối góc bị đo thiếu và Mặt Trăng sáng tối lệch 15-35% (xem bai-hoc.md).
    moon: độ sáng mặt đất đã biết (moon_light). Phép đo trên không cho biết bậc tương phản chung của máy, và khi ít clip thì cũng không cho biết hình dạng
    đường cong tông; bản đồ cho biết cả hai, nên máy nào quay cũng ra ảnh có tương phản như nhau."""
    top = 219. if sc.black else 255.
    kn = np.array([4, 14, 28, 45, 65, 85, 105, 125, 145, 165, 185, 205, 220.]) * top / 219
    nk = len(kn)
    m = cv2.erode((ref.w > .98).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    m = m if m.sum() > 60 else sc.mask_nodes(ref)
    my, mx = np.nonzero(m)
    nj, nc = len(my), len(sc.ids)
    min_ok = 20 if nj >= 40 else max(8, int(.5 * nj))
    gs = sc.fw / 24
    nvx, nvy = 25, int(np.ceil(sc.fh / gs)) + 1
    nv = nvx * nvy

    def pick(q, nm, d):
        y, xy = q[my, mx, 2], nm[my, mx]
        return y, xy, (y > 5) & (y < .995 * top) & (np.hypot(*d[my, mx].T) < 1) & sc.inside(xy, 8)

    def cells(X):
        """4 ô lưới quanh điểm X và trọng số nội suy"""
        g = np.clip(X / gs, 0, [nvx - 1 - 1e-6, nvy - 1 - 1e-6])
        i = g.astype(int)
        (fx, fy), k = (g - i).T, i[:, 1] * nvx + i[:, 0]
        return np.stack([k, k + 1, k + nvx, k + nvx + 1], 1), np.stack([(1 - fx) * (1 - fy), fx * (1 - fy), (1 - fx) * fy, fx * fy], 1)

    Ys, J, X, F, P, fc = [], [], [], [], [], []
    good = {c: np.nonzero([sc.frame_q(q_, nm_, m) > .4 for q_, nm_ in zip(K[f'{c}|q'], K[f'{c}|nm'])])[0] for c in sc.ids if f'{c}|q' in K}
    skip = 2 if sum(map(len, good.values())) > 80 else 1
    for ic, c in enumerate(sc.ids):
        if c not in good:
            continue
        q, nm, d = K[f'{c}|q'], K[f'{c}|nm'], K[f'{c}|d']
        for i in good[c][::skip]:
            y, xy, ok = pick(q[i], nm[i], d[i])
            if ok.sum() < min_ok:
                continue
            Ys.append(y[ok])
            J.append(np.nonzero(ok)[0])
            X.append(xy[ok])
            F.append(np.full(ok.sum(), len(P)))
            P.append(nm[i][nm.shape[1] // 2, nm.shape[2] // 2])
            fc.append(ic)
    if not Ys:
        raise SystemExit('Không keyframe nào đủ nét và đủ sáng để đo sáng tối. Xem lại geometry.png và probe.png, bỏ các clip mờ hoặc quá tối rồi chạy lại từ probe.py.')
    Y, J, X, F = map(np.concatenate, (Ys, J, X, F))
    P, fc = np.array(P), np.array(fc)
    nf = len(P)
    rep_frac = float((np.bincount(J, minlength=nj)[J] >= 2).mean())
    if rep_frac < .5 or nf < 2:
        raise SystemExit('Quang trắc: KHÔNG ĐO ĐƯỢC (chỉ %.0f%% phép đo nằm trên nút lặp lại >= 2 lần, %d keyframe đạt). Xem lại geometry.png và probe.png, bỏ clip hỏng hoặc tăng số khung dùng được rồi chạy lại.' % (100 * rep_frac, nf))
    # Quãng đĩa đi trong khung, tính bằng bán kính. Đứng yên hoặc lưỡi liềm quá ít nút thì không tách được tối góc khỏi mặt đất: kéo tối góc về 0
    go = float(np.sqrt(max(np.linalg.eigvalsh(np.cov(P.T))[-1], 0)) / sc.R) if nf > 2 else 0.
    still = 4 * .03 ** 4 / max(go, .002) ** 2
    if nj < 40:
        still = max(still, 100.)
    # ẩn: tông (nk) | tối góc (lưới nv) | độ sáng từng clip (nc) | độ dốc riêng từng clip (2 nc) | độ sáng từng frame (nf, chỉ khi cần).
    # Tâm tối góc dời một đoạn thì tối góc dạng parabol đổi đúng một hàm bậc nhất, nên hai số mỗi clip là đủ tả máy bị xê dịch
    o2, o3 = nk, nk + nv
    o4 = o3 + nc
    n = o4 + 2 * nc
    i = np.clip(np.searchsorted(kn, Y) - 1, 0, nk - 2)
    f = (Y - kn[i]) / (kn[i + 1] - kn[i])
    ci, cv = cells(X)
    X0 = np.median(X, 0)
    U, C = (X - X0) / sc.R, fc[F]
    I = np.column_stack([i, i + 1, o2 + ci, o3 + C, o4 + 2 * C, o4 + 2 * C + 1])
    V = np.column_stack([1 - f, f, -cv, -np.ones(len(Y)), -U])
    p9 = range(I.shape[1])
    b = -2.2 * np.log(Y) - np.interp(Y, kn, tone)
    B = np.eye(n) * 1e-6  # chỗ không có phép đo nào thì để bằng 0, đừng làm hệ phương trình suy biến

    def reg(c, v, w):
        B[np.ix_(c, c)] += w * w * np.outer(v, v)

    for k in range(1, nk - 1):
        reg([k - 1, k, k + 1], [1, -2, 1], 30)
    at = lambda x, y: o2 + y * nvx + x
    for y in range(nvy):
        for x in range(nvx):
            reg([at(x, y)], [1], .002)
            if x < nvx - 3:
                reg([at(x + h, y) for h in range(4)], [-1, 3, -3, 1], 6)
            if y < nvy - 3:
                reg([at(x, y + h) for h in range(4)], [-1, 3, -3, 1], 6)
            if 0 < x < nvx - 1 and 0 < y < nvy - 1:  # hình tròn: cong như nhau theo mọi hướng
                reg([at(x - 1, y), at(x + 1, y), at(x, y - 1), at(x, y + 1)], [1, 1, -1, -1], 3)
                reg([at(x - 1, y - 1), at(x + 1, y + 1), at(x - 1, y + 1), at(x + 1, y - 1)], [.5, .5, -.5, -.5], 3)
    # khóa phần bất định: tỷ lệ chung và bậc gamma
    for c, v, w in (([4], [1], 1e3), ([9], [1], 1e3), ([at(12, round(sc.fh / 2 / gs))], [1], 1e3), (range(o3, o4), [1] * nc, 1e2),
            (range(o4, n, 2), [1] * nc, 1e2), (range(o4 + 1, n, 2), [1] * nc, 1e2)):
        reg(list(c), v, w)
    # độ dốc và độ cong chung của tối góc trên vùng có dữ liệu, tính theo bán kính đĩa
    cw = np.bincount(ci[:, 0], minlength=nv) / len(Y)
    gx, gy = (np.arange(nv) % nvx + .5) * gs / sc.R, (np.arange(nv) // nvx + .5) * gs / sc.R
    gx, gy = gx - cw @ gx, gy - cw @ gy
    fun = lambda T: np.linalg.solve((T * cw[:, None]).T @ T + 1e-4 * np.eye(T.shape[1]), (T * cw[:, None]).T)
    tilt = fun(np.stack([np.ones(nv), gx, gy], 1))[1:]
    bend = fun(np.stack([np.ones(nv), gx, gy, gx ** 2 + gy ** 2], 1))[3]

    def solve(wt, wc, wf=None):
        """wt, wc, wf: lực kéo về 0 của độ dốc chung, độ dốc riêng từng clip, độ sáng từng frame (None = không dùng ẩn này)"""
        A0 = B.copy()
        A0[o2:o3, o2:o3] += wt * wt * tilt.T @ tilt
        A0[range(o4, n), range(o4, n)] += wc * wc
        w, N = np.ones(len(Y)), n + (nf if wf is not None else 0)
        for _ in range(5):
            A, L, r = np.zeros((N, N)), np.zeros((N, nj)), np.zeros(N)
            Z = np.zeros((n, n))
            for p in p9:
                for q in p9[p:]:
                    t = np.bincount(I[:, p] * n + I[:, q], V[:, p] * V[:, q] * w, n * n).reshape(n, n)
                    Z += t if p == q else t + t.T
                L[:n] -= np.bincount(I[:, p] * nj + J, V[:, p] * w, n * nj).reshape(n, nj)
                r[:n] += np.bincount(I[:, p], V[:, p] * w * b, n)
            Z[:nk, :nk] *= 1 + (LAM if nc > 1 else LAM1) + still
            Z[o2:o3, o2:o3] *= 1 + still
            A[:n, :n] = Z + A0
            if wf is not None:
                A[:n, n:] = sum(np.bincount(I[:, p] * nf + F, V[:, p] * w, n * nf) for p in p9).reshape(n, nf)
                A[n:, :n] = A[:n, n:].T
                A[range(n, N), range(n, N)] = np.bincount(F, w, nf) + wf * wf
                L[n:] = -np.bincount(F * nj + J, w, nf * nj).reshape(nf, nj)
                r[n:] = np.bincount(F, w * b, nf)
            # khử độ sáng từng điểm mặt đất (hệ số -1) bằng phần bù Schur
            al, rl = np.maximum(np.bincount(J, w, nj), 1e-9), -np.bincount(J, w * b, nj)
            x = np.linalg.solve(A - (L / al) @ L.T, r - (L / al) @ rl)
            g = (rl - L.T @ x) / al
            e = (V * x[I]).sum(1) - g[J] + (x[n + F] if wf is not None else 0) - b
            s = max(1.48 * float(np.median(abs(e))), 1e-4)
            w = 1 / (1 + (e / (2 * s)) ** 2)
        return x[:n], x[n:], g, e, s

    # Lượt 1: thả tự do độ sáng từng frame và ghim độ dốc chung của tối góc (hai thứ này không tách được nhau), để biết tối góc cong bao nhiêu
    # và độ sáng dao động bao nhiêu ngoài phần do Mặt Trăng trôi trong khung
    kk = 4.5  # một frame có cả nghìn phép đo nhưng chỉ khoảng 50 cái độc lập
    drift = lambda a2, s: kk * s / np.hypot(.004, .06 * a2) if nc > 1 else 1e4
    x, dl, g, e, s = solve(1e2, drift(.5, .015), 1e-2)
    a2 = abs(float(bend @ x[o2:o3]))
    pull = np.hypot(.03, a2)  # độ dốc của tối góc có thể lớn cỡ nào: tâm tối góc nằm đâu đó trong khung
    # Dao động độ sáng sr hợp lý nhất: E = mức của clip + độ dốc x vị trí đĩa + dao động. Độ dốc có tiên nghiệm nên vài keyframe cũng đủ để đo
    k = np.linspace(0, nf - 1, min(nf, 240)).astype(int)
    E, T, Q = (dl - x[o3:o4][fc])[k], np.eye(nc)[fc[k]][:, np.unique(fc[k])], P[k] / sc.R
    best = (np.inf, .003, np.zeros(len(k)))
    for sr in np.geomspace(.003, .6, 40):
        S = np.linalg.inv(sr ** 2 * np.eye(len(k)) + pull ** 2 * (Q - Q.mean(0)) @ (Q - Q.mean(0)).T)
        G = T.T @ S @ T
        r = E - T @ np.linalg.solve(G, T.T @ S @ E)
        best = min(best, (-np.linalg.slogdet(S)[1] + np.linalg.slogdet(G)[1] + r @ S @ r, sr, sr ** 2 * S @ r), key=lambda v: v[0])
    _, sr, r = best
    if len(k) > 3 * T.shape[1] + 8:  # đủ frame thì đo bền vững, để vài frame lạc không bị coi là máy đổi sáng
        sr = min(sr, 1.48 * float(np.median(abs(r))) * np.sqrt(len(k) / (len(k) - T.shape[1] - 2)))
    k = fc[k][1:] == fc[k][:-1]
    rho = float(np.clip((r[1:] * r[:-1])[k].sum() / max((r ** 2).sum(), 1e-12), 0, .9)) if nf > 12 else .5
    # Lượt 2: chỉ khi máy thật sự đổi phơi sáng (hoặc mây mỏng) mới cho mỗi frame một độ sáng riêng, kéo về mức chung theo đúng cỡ dao động vừa đo.
    # Lúc nào cũng thả thì độ dốc chung của tối góc trôi mất. Độ dốc ấy được kéo về 0 theo cỡ của độ cong: tâm tối góc nằm đâu đó trong khung
    ae = sr > .02
    go2 = lambda s: solve(kk * s / pull, drift(a2, s), kk * s / (sr * np.sqrt((1 + rho) / (1 - rho))) if ae else None)
    s0 = s
    x, dl, g, e, s = go2(s0)
    # Mây che lệch từng phía của đĩa: một độ sáng chung cho cả frame không đủ, cho mỗi frame thêm một mặt sáng trơn trên lưới nút.
    # Phần chung của mọi frame thuộc về mặt đất và tối góc nên phải bỏ ra
    fb, may, sg = 0., 0., .2 * sc.R / ml.H
    if ae and s > .05 and nf > 5:
        cu, b0, at_ = (x, dl, g, e, s), b, (F, my[J], mx[J])
        E, on, fld = np.zeros((nf,) + ref.w.shape, np.float32), np.zeros((nf,) + ref.w.shape, bool), 0.
        on[at_] = True
        for _ in range(6):
            E[at_] = np.clip(e, -4 * s, 4 * s)
            fld = fld + np.stack([ml.fill(u, p, sg, 1) for u, p in zip(E, on)])
            fld = fld - np.median(fld, 0)
            fb = fld[at_]
            b = b0 + fb
            x, dl, g, e, s = go2(s0)
        may = float(fb.std())
        if s > .6 * cu[-1]:  # không phải mây: bỏ
            (x, dl, g, e, s), b, fb, may = cu, b0, 0., 0.
    byo = 0  # mép đĩa tối đi bao nhiêu % theo bản đồ, chỉ khi đĩa đứng yên
    if moon is not None:
        cu, G0 = (tone, b, x, dl, g, e, s), (moon[0][my, mx], moon[1][my, mx])
        o = np.random.default_rng(0).permutation(len(Y))[:60000]
        for k in range(4):
            d, sm, low = moon_gap(Y[o], U[o], J[o], g, G0, kn, tone - cu[0])
            if k == 3 or sm > .12 or np.abs(d[1:11]).max() < .02:
                break
            tone = tone + d
            b = -2.2 * np.log(Y) - np.interp(Y, kn, tone) + fb
            x, dl, g, e, s = go2(s0)
        dc = np.diff(2.2 * np.log(kn) + x[:nk] + tone) / np.diff(np.log(kn))
        if sm > .12 or dc.min() < .3 or dc.max() > 12:
            tone, b, x, dl, g, e, s = cu
            print('  Độ sáng mặt đất không khớp bản đồ (lệch %.0f%%: nguyệt thực, mây dày, máy tự chỉnh sáng từng vùng?), không dùng Mặt Trăng làm thước đo được' % (100 * sm))
        else:
            print('  Mặt Trăng làm thước đo: hoa văn khớp %.2f, độ sáng mặt đất lệch bản đồ %.0f%%; đường cong tông đã chỉnh theo tới %.0f%%' % (moon[2], 100 * sm, 100 * np.abs(tone - cu[0])[(kn > np.percentile(Y, 2)) & (kn < np.percentile(Y, 98))].max(initial=0)))
            # đĩa đứng yên trong khung: tối góc không tự đo được. So với bản đồ thì chỉ phần tối đều ra phía mép là đáng tin (độ dốc từ bên này
            # sang bên kia sai tới ±0,2, độ cong chỉ sai cỡ 0,06), nên lấy phần đó và coi tâm tối góc nằm giữa khung
            if go < .05 and low[2] < -.2:
                q = lambda p: low[2] * np.minimum(((p - [sc.fw / 2, sc.fh / 2]) ** 2).sum(-1) / sc.R ** 2, 1.5)
                x[o2:o3] += q(np.stack(np.meshgrid(np.arange(nvx) * gs, np.arange(nvy) * gs), -1)).ravel()
                g = g - np.bincount(J, q(X), nj) / np.maximum(np.bincount(J, minlength=nj), 1)
                byo = 100 * (1 - np.exp(low[2]))
    v, sk, ec, extra, mode = x[o2:o3].reshape(nvy, nvx), x[:nk] + tone, x[o3:o4], {}, 'chung cho mọi clip'
    if nc > 1:
        ax, ay = (np.arange(nvx) * gs - X0[0]) / sc.R, (np.arange(nvy) * gs - X0[1]) / sc.R
        extra['v3'] = np.stack([v + x[o4 + 2 * k] * ax + x[o4 + 2 * k + 1] * ay[:, None] for k in range(nc)])
        mode += ', tâm lệch nhau khoảng %.2f bán kính đĩa giữa các clip' % (np.std(x[o4:]) * 1.41 / max(2 * a2, .05))
    if ae:
        print('  Độ sáng đổi ±%.0f%% từ frame này sang frame khác ngay trong clip: máy tự đổi phơi sáng (chưa khóa) hoặc có mây mỏng. Đã đo và bù riêng cho từng frame; lần sau nên khóa phơi sáng' % (100 * sr))
        if may:
            print('  Mây (hoặc máy tự chỉnh sáng từng vùng) làm các phía của đĩa sáng lệch nhau, đổi ±%.0f%% theo thời gian. Đã bù riêng từng vùng của từng frame' % (100 * may))
        extra['ae'] = sr
        for ic, c in enumerate(sc.ids):  # độ sáng của mọi keyframe so với mức chung của clip
            if f'{c}|q' not in K:
                continue
            o, h = [], np.zeros((len(K[f'{c}|q']) if may else 0,) + ref.w.shape, np.float32)
            for i, (q, nm, d) in enumerate(zip(K[f'{c}|q'], K[f'{c}|nm'], K[f'{c}|d'])):
                y, xy, ok = pick(q, nm, d)
                if ok.sum() < min_ok:
                    o.append(np.nan)
                    continue
                k, w = cells(xy[ok])
                r = 2.2 * np.log(y[ok]) + np.interp(y[ok], kn, sk) - (extra.get('v3', v[None])[min(ic, nc - 1)].ravel()[k] * w).sum(1) - ec[ic] - g[ok]
                o.append(np.median(r))
                if may:
                    a, p = np.zeros(ref.w.shape, np.float32), np.zeros(ref.w.shape, bool)
                    a[my[ok], mx[ok]], p[my[ok], mx[ok]] = np.clip(r - o[-1], -1.5, 1.5), True
                    h[i] = ml.fill(a, p, sg)
            extra['d|' + c] = np.stack([K[f'{c}|t'], o])
            if may:
                extra['f|' + c] = h
    # điện thoại bị dịch hẳn trên thị kính giữa các clip: tối góc riêng từng clip, đường cong tông lấy theo điểm tựa
    elif s > .03 and nc > 1 and nf > 12 * nc and go > .05:
        u = X / [sc.fw / 2, sc.fh / 2] - 1
        bs = lambda u: np.stack([u[..., 0] ** i * u[..., 1] ** j for i in range(5) for j in range(5 - i)], -1)
        y = 2.2 * np.log(Y) + np.interp(Y, kn, tone)
        _, Jj = np.unique(J, return_inverse=True)
        Cc = np.unique(C, return_inverse=True)[1]
        c, _, s2 = ml.shared_fit(y, Jj, Cc, bs(u), 1e-5)
        if s2 < .6 * s:
            ay, ax = np.mgrid[:nvy, :nvx]
            g_ = np.stack([ax * gs / (sc.fw / 2) - 1, ay * gs / (sc.fh / 2) - 1], -1)
            v3 = np.zeros((nc, nvy, nvx))
            # ngoài vùng có dữ liệu thì giữ giá trị ở mép
            for h, ic in enumerate(np.unique(C)):
                lo, hi = np.percentile(u[C == ic], (1, 99), axis=0)
                v3[ic] = bs(np.clip(g_, lo, hi)) @ c[h]
            v3 -= np.median(np.concatenate([bs(u[C == ic][::50]) @ c[h] for h, ic in enumerate(np.unique(C))]))
            s, sk, ec, v, extra, mode = s2, tone.copy(), np.zeros(nc), v3.mean(0), dict(v3=v3), 'RIÊNG từng clip (điện thoại đã bị dịch giữa các clip?)'
    if not np.isfinite(s):
        raise SystemExit('Quang trắc: KHÔNG ĐO ĐƯỢC (sai số không hữu hạn). Xem lại geometry.png và probe.png rồi chạy lại.')
    np.savez(sc.work.path('photo.npz'), kn=kn, sk=sk, v=v, gs=gs, clips=np.array(sc.ids), e=ec, **extra)
    slope = np.diff(2.2 * np.log(kn) + sk) / np.diff(np.log(kn))
    print('  Tối góc: ' + mode)
    if byo:
        print('  Đĩa gần như đứng yên trong khung (đi ±%.3f bán kính): tối góc (mép đĩa tối đi khoảng %.0f%%) lấy từ chỗ chênh giữa Mặt Trăng quay được và bản đồ, chỉ đúng cỡ ±10%%. Để Trăng trôi qua khung khi quay thì đo được chính xác hơn' % (go, byo))
    elif go < .02:
        print('  Đĩa gần như đứng yên trong khung (đi ±%.3f bán kính) nên không đo được tối góc của máy: coi như không có. Kính bám sao thì vậy là bình thường, nhìn ảnh ra xem có bên nào tối vô lý không. Video đã qua PIPP thì đưa clip gốc vào sẽ tốt hơn' % go)
    return s, kn, slope, np.exp(v), dict(zip(sc.ids, np.exp(ec))), len(Y)

def drz(a):
    cid, h, wp = a
    sc = ml.scene()
    K = np.load(sc.work.path('keys0.npz'))
    t, NM, D = K[f'{cid}|t'], K[f'{cid}|nm'], K[f'{cid}|d']
    W = np.load(sc.work.path(wp))[cid]
    acc = {0: np.zeros((2 * sc.S) ** 2 + 1, np.complex64)}
    n = 0
    I = np.nonzero((np.arange(len(t)) % 2 == h) & (W.reshape(len(W), -1).max(1) > 0))[0]
    if len(I):
        for tt, Y, U, V in ml.frames(sc.clip[cid]['path'], t[I[0]] - .01, t[I[-1]] + .01, key=True):
            i = int(np.argmin(abs(t - tt)))
            if i not in I:
                continue
            nm = ml.compose(NM[i].astype(float), D[i])
            r, q = sc.roi(Y, nm)
            ml.drizzle(acc, cv2.LUT(np.ascontiguousarray(r), sc.LIN), q, (0, sc.N, 0, sc.N), 1 / sc.vign(nm, cid, tt),
                {0: W[i].astype(float)}, sc.S)
            n += 1
    return acc[0][:-1], n

def make_ref(sc, L):
    S = sc.S
    r = np.hypot(*(np.mgrid[0:2 * S, 0:2 * S] - (S - .5)))
    return ml.to_c(cv2.resize((np.maximum(L, 0) * np.clip((2 * sc.R + 14 - r) / 6, 0, 1)).astype(np.float32), (S, S),
        interpolation=cv2.INTER_AREA))

def reach(s, dark):
    """Phía đêm và hai mũi mỏng không có gì để chấm độ nét: lấy điểm của nút gần nhất chấm được. Bỏ trống thì phía đêm chỉ có dữ liệu ở sát
    terminator, để lại một mép lởm chởm, và hai mũi của trăng lưỡi liềm bị cụt"""
    no = s <= 0
    if (~no).sum() < 8 or not (no & dark).any():
        return s
    lab = cv2.distanceTransformWithLabels(no.astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)[1]
    v = np.zeros(lab.max() + 1, s.dtype)
    v[lab[~no]] = s[~no]
    return np.where(no & dark, v[lab], s)

def stray(sc, ref, m, nm, q):
    """phần diện tích sáng của khung nằm ở chỗ phải tối đen (trời ngoài đĩa, phía đêm). Khung Mặt Trăng thật, kể cả lúc chìm nửa đĩa vào mép thị kính, ra
    dưới 0,05 (hơn 2000 khung, chỉ hai khung vượt và cả hai là lúc máy bị đụng); ảnh tĩnh nhiều mẩu trăng chèn vào phim đã dựng thì từ 0,16. Không thể
    chỉ nhìn chỗ khớp, vì một mẩu có thể khớp hoàn hảo; cũng không thể bỏ khung vì nhiều chỗ không khớp, vì khung chìm nửa đĩa vẫn còn nửa kia dùng được"""
    r = np.hypot(sc.grid.GX - (sc.S - 1) / 2, sc.grid.GY - (sc.S - 1) / 2)
    dark = (r > sc.R + 20) | (r < sc.R) & (sc.sun_alt(sc.N, sc.R / ml.H) < -12)
    n, s = sc.inside(nm, 8), q[..., 2]
    top = np.percentile(ref.lw[m], 90)
    g = n & m & (q[..., 0] > .4)
    k = np.median(s[g] / np.maximum(ref.lw[g], 5)) if g.sum() > 8 else s[n].max() / top if n.any() else 1.
    low = np.percentile(s[n & dark], 25) if (n & dark).sum() > 8 else 0.  # trời hửng dần trong lúc quay: phần sáng đều đó không phải hình chèn
    b = n & (s > .35 * k * top + max(low, 0))
    return (b & dark).sum() / max(b.sum(), 1)


def rank(sc, K, ref):
    """điểm nét từng nút, chuẩn hóa theo trung vị của chính nút đó, làm mượt 1,6 nút và 3 cửa sổ -> hạng 0..1"""
    m = ref.w > .75
    if m.sum() < 20:
        m = sc.mask_nodes(ref)
    if not m.any():
        raise SystemExit('Ảnh mốc cuối không có vùng sáng hợp lệ để xếp hạng độ nét. Xem lại geometry.png và calibrate.')
    b = lambda a, s: cv2.GaussianBlur(a, (0, 0), s, borderType=ml.CONST)
    ids = [c for c in sc.ids if f'{c}|q' in K]
    A = np.concatenate([K[f'{c}|q'][..., 0] for c in ids])
    with np.errstate(all='ignore'):
        import warnings
        warnings.simplefilter('ignore')
        base = np.nanmedian(np.where(A > .25, A, np.nan), 0)
    base = np.where(np.isfinite(base), base, 1)
    far = {c: np.array([stray(sc, ref, m, x, y) for x, y in zip(K[f'{c}|nm'], K[f'{c}|q'])]) for c in ids}
    usual = np.median(np.concatenate(list(far.values())))  # mây sáng, bóng ma của kính, đèn nằm suốt trong khung: lúc nào cũng có thì đừng bỏ
    Q, key = [], []
    for c in ids:
        q0, d, nm = K[f'{c}|q'][..., 0], K[f'{c}|d'], K[f'{c}|nm']
        ins = sc.inside(nm, 40 * sc.rn / 1000)
        w = ((np.hypot(d[..., 0], d[..., 1]) < 1) & (q0 > .2) & m & ins).astype(np.float32) * ref.w.astype(np.float32)
        fake = far[c] > .05 + usual
        w *= ~fake[:, None, None]
        if fake.any():
            print('  %s: bỏ %d/%d cửa sổ vì có ánh sáng ở chỗ phải là trời đêm (hình chèn thêm, đèn, vật che kính)' % (c, sum(fake), len(fake)))
        s = np.stack([b((a / base).astype(np.float32) * v, 1.6) / np.maximum(b(v, 1.6), 1e-6) for a, v in zip(q0, w)])
        cov = np.stack([b(v, 1.6) for v in w])
        s = np.where((cov < .02) | ~ins, 0, s)
        s = np.stack([reach(x, sc.on & ~m) for x in s]) * ins
        k = np.array([.25, .5, .25])
        p = np.pad(s, ((1, 1), (0, 0), (0, 0)))
        o = np.pad(np.ones(len(s)), 1)
        s = np.where(s > 0, (p[:-2] * k[0] + p[1:-1] * k[1] + p[2:] * k[2]) / (o[:-2] * k[0] + o[1:-1] * k[1] + o[2:] * k[2])[:,
            None, None], 0)
        Q.append(s)
        key += [(c, i) for i in range(len(s))]
    Q = np.nan_to_num(np.concatenate(Q)).astype(np.float32)
    r = (np.argsort(np.argsort(-Q, 0, kind='stable'), 0, kind='stable') / len(Q)).astype(np.float32)
    np.savez(sc.work.path('rank.npz'), Q=Q, r=r, clip=np.array([k[0] for k in key]), idx=np.array([k[1] for k in key]),
        on=sc.on, m=m)
    return Q, r, np.array([k[0] for k in key]), m

if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--work', required=True,
        help='thư mục làm việc của đêm này (probe.py tạo ra)')
    ap.add_argument('--top', type=float, default=.07, help='tỷ lệ keyframe nét nhất dùng dựng ảnh mốc')
    ap.add_argument('--tone', default='auto',
        help='điểm tựa của đường cong tông. auto = theo file: HLG, PQ (video HDR), tuyến tính (SER, AVI thô của camera thiên văn), còn lại dùng '
        'phone; phone = đo trên một điện thoại Samsung, app gốc; none = gamma 2,2; linear = tuyến tính; hoặc đường dẫn file .npz')
    a = ap.parse_args()
    T = time.time()
    lap = lambda s: print('[%4.0f s] %s' % (time.time() - T, s), flush=True)
    W = ml.Work(a.work)
    if os.path.exists(W.path('photo.npz')):
        os.remove(W.path('photo.npz'))
    sc = ml.Scene(a.work)
    rid, rt = sc.J['ref_frame']
    part = sc.J.get('part')  # đĩa lớn hơn khung: phải lấy cửa sổ của mọi clip và khởi đầu bằng ảnh ghép thì mới phủ hết mặt đĩa
    top = sorted(sc.ids, key=lambda i: -sc.clip[i]['sharp'])[:None if part else 5]
    nw = [24] if len(top) == 1 else [max(2, int(np.ceil(36 / len(top))))] * len(top) if part else [8] + [int(np.ceil(16 / (len(top) - 1)))] * (len(top) - 1)
    base = [(c, float(ml.spot(sc.clip[c], x))) for c, n in zip(top, nw) for x in np.linspace(1, max(ml.secs(sc.clip[c]) - 2, 1.1), n)]
    first = lambda c, t0: next(((Y, c, t) for t, Y, U, V in ml.frames(sc.clip[c]['path'], t0, 1e9, key=True)), None)
    q = first(rid, rt - .01)
    q = sc.mosaic([s for s in [q] + [first(*b) for b in base] if s]) if part else sc.canon(q[0], sc.nodes_map(*q[1:]))
    np.save(W.path('ref0.npy'), q.astype(np.float32))
    for it in range(2):
        with ml.pool(a.work, ml.workers(.8, 10)) as ex:
            L = list(ex.map(seg, [(c, t, 4, 'ref0.npy') for c, t in base]))
        L = [l for l in L if l[2] < 1.5] or L
        w = np.array([l[1] for l in L])
        c = sum(l[3] * k for l, k in zip(L, w)) / w.sum()
        np.save(W.path('ref0.npy'), (sum(l[0] * k for l, k in zip(L, w)) / w.sum() / np.maximum(c, 1e-3) * (c > .002)).astype(np.float32))
        lap('ảnh mốc tạm, vòng %d: %d cửa sổ, phần dư %.2f px' % (it + 1, len(L), np.median([l[2] for l in L])))
    K = scan_all(a.work, sc, 'ref0.npy', 'keys0.npz')
    ref = sc.ref('ref0.npy')
    fit = []  # độ khớp của từng keyframe, chỉ tính phần đĩa nằm trong khung
    m_fit = sc.mask_nodes(ref)
    for c in sc.ids:
        for q, nm in zip(K.get(f'{c}|q', []), K.get(f'{c}|nm', [])):
            k = m_fit & sc.inside(nm, 8)
            fit += [np.median(q[..., 0][k])] if k.sum() > 5 else []
    fit = np.array(fit)
    lap('đã căn %d/%d keyframe' % ((fit > .15).sum(), len(fit)))
    if (fit > .15).sum() < min(3, max(len(fit), 1)):  # clip 2 giây chỉ có 2 keyframe, vẫn làm được
        raise SystemExit('Gần như không keyframe nào khớp được với ảnh mốc: clip quá mờ hoặc rung quá mạnh, hoặc các clip không cùng một buổi quay. Xem geometry.png và probe.png, bỏ clip lạ rồi chạy lại.')
    if (fit > .15).mean() < .7:
        print('  XEM LẠI: hơn 30% keyframe căn không khớp với ảnh mốc. Kiểm tra calibrate.png; ảnh mốc bị nhòe đôi thì bỏ bớt clip rung lắc nặng.')
    use = [sc.clip[i] for i in sc.ids]
    tone, tname = anchor(a.tone, use, slope_of(sc, K, ref) if a.tone == 'auto' and any(c.get('raw') for c in use) else None)
    s, kn, sl, Vg, ex_, n = photocal(sc, K, ref, tone, moon_light(sc, ref))
    sc.load_photo()
    print('  Quang trắc: sai số %.2f%% độ sáng (%d phép đo) -> %s' % (100 * s, n,
        'đạt' if s < .02 else 'XEM LẠI' if s < .04 else 'HỎNG: thứ hạng độ nét và ranh giới giữa các clip không tin được; thử --tone none, hoặc bỏ bớt clip lạ; video đã qua PIPP thì dùng clip gốc'))
    print('  Độ dốc tông dlogL/dlogY theo mức sáng (2,2 đều = gamma chuẩn, tăng mạnh ở cuối = máy nén vùng sáng):',
        sl)
    print('  Điểm tựa của đường cong tông: %s. Đường cong cuối cùng khác điểm tựa nhiều nhất %.0f%% (chỉ để biết, không phải lỗi; cái cần xem là sai số ở dòng Quang trắc)' % (tname,
        100 * np.abs(np.load(W.path('photo.npz'))['sk'] - tone).max()))
    print('  Độ sáng clip:', {ml.short(k): round(float(v), 2) for k, v in ex_.items()})
    # bù độ dốc tông trước khi xếp hạng
    mid = np.sqrt(kn[1:] * kn[:-1])
    m = ref.w > .8
    ids = [c for c in sc.ids if f'{c}|q' in K]
    q = np.concatenate([K[f'{c}|q'][..., 0] * np.interp(np.log(np.maximum(K[f'{c}|q'][..., 2], 4)), np.log(mid),
        sl) / 2.2 for c in ids])
    d = np.concatenate([K[f'{c}|d'] for c in ids])
    nm = np.concatenate([K[f'{c}|nm'] for c in ids])
    bad = (np.hypot(d[..., 0], d[..., 1]) > 1) | ~sc.inside(nm)
    k = int(np.clip(len(q) * a.top, 24, 140))
    r = np.argsort(np.argsort(-np.where(bad, -9, q), 0), 0)
    w = np.clip((1.3 * k - r) / (.6 * k), 0, 1) * ~bad
    w = np.stack([ml.blur(x, .8) for x in w]) * ~bad
    o = np.cumsum([0] + [len(K[f'{c}|t']) for c in ids])
    np.savez(W.path('w0.npz'), **{c: w[o[i]:o[i + 1]].astype(np.float32) for i, c in enumerate(ids)})
    acc = 0
    nu = 0
    with ml.pool(a.work, ml.workers(1.1, 9)) as ex:
        for z, n in ex.map(drz, [(c, h, 'w0.npz') for c in ids for h in (0, 1)]):
            acc = acc + z
            nu += n
    L = ml.acc_image(acc.reshape(2 * sc.S, -1))
    np.save(W.path('ref.npy'), make_ref(sc, L))
    lap('ảnh mốc cuối: %d keyframe, mỗi điểm khoảng %d frame' % (nu, k))
    K = scan_all(a.work, sc, 'ref.npy', 'keys.npz')
    ref = sc.ref('ref.npy')
    lap('đã chấm lại mọi keyframe')
    Q, r, cl, m = rank(sc, K, ref)
    print('  Độ nét so với trung vị: ' + ' | '.join('%d%% tốt nhất: %.2f' % (100 * f,
        np.median((Q * (r < f)).sum(0)[m] / np.maximum(((r < f) & (Q > 0)).sum(0)[m], 1))) for f in (.03, .1, .25,
        .5)))
    nm = np.concatenate([K[f'{c}|nm'] for c in ids])
    print('  clip: độ nét trung vị, phần góp vào 12% nét nhất, tỷ lệ keyframe hỏng')
    for c in ids:
        x = Q[cl == c][:, m]
        bad_k = [sc.frame_q(q_, nm_, m) < .35 for q_, nm_ in zip(K[f'{c}|q'], K[f'{c}|nm'])]
        print('    %-22s %.2f  %4.0f%%  %3.0f%%' % (c, np.median(x[x > 0]) if (x > 0).any() else 0,
            100 * ((r[cl == c][:, m] < .12) & (x > 0)).sum() / max(((r[:, m] < .12) & (Q[:, m] > 0)).sum(), 1),
            100 * np.mean(bad_k)))
    cov = (Q > 0).mean(0)[m]
    print('  Mỗi điểm trên đĩa có dữ liệu trong %.0f%% thời lượng (ít nhất %.0f%%)' % (100 * np.median(cov),
        100 * cov.min()))
    # dò lại vị trí các miệng hố quanh chỗ tính được từ tọa độ và bình động
    lib = sc.J.get('lib') or (0., 0.)
    Tm, Rt = template(lib), RT
    kk = Rt / sc.R
    B = cv2.warpAffine(ref.R, np.float32([[kk, 0, 255.5 - kk * (sc.S - 1) / 2], [0, kk, 255.5 - kk * (sc.S - 1) / 2]]),
        (512, 512), flags=cv2.INTER_AREA)
    lit = lambda x: (ml.blur(x, 4) > .08 * np.percentile(x, 95)).astype(np.float32)
    ft, fb = flatten(Tm, lit(Tm), Rt / 9), flatten(B, lit(B), Rt / 9)
    F = {}
    for n_, (x, y) in ml.crater_xy(lib).items():
        px, py = int(round(255.5 + x * Rt)), int(round(255.5 + y * Rt))
        h, sr = 16, 8  # bình động tính được sai tối đa khoảng 1 độ, tức 2% bán kính
        x0, y0 = max(px - h, 0), max(py - h, 0)
        pt = ft[y0:py + h + 1, x0:px + h + 1]
        sx, sy = max(x0 - sr, 0), max(y0 - sr, 0)
        sb = fb[sy:y0 + pt.shape[0] + sr, sx:x0 + pt.shape[1] + sr]
        z = cv2.matchTemplate(sb.astype(np.float32), pt.astype(np.float32), cv2.TM_CCOEFF_NORMED)
        _, v, _, (mx, my) = cv2.minMaxLoc(z)
        dx, dy = (sx + mx - x0, sy + my - y0) if v > .5 else (0, 0)
        F[n_] = [x + dx / Rt, y + dy / Rt, round(float(v), 2)]
    W.save(features=F)
    print('  Miệng hố mốc (điểm khớp):', {k: v[2] for k, v in F.items()})
    if sum(v[2] >= .6 for v in F.values()) < 2:
        print('  CHÚ Ý: gần như không miệng hố nào khớp ảnh mẫu. Hoặc hướng bắc sai (xem lại geometry.png), hoặc vùng có nắng đêm nay khác hẳn ảnh mẫu.')
    vg = np.clip(cv2.resize(Vg / Vg.max(), (960, int(960 * Vg.shape[0] / Vg.shape[1])),
        interpolation=cv2.INTER_CUBIC) * 255, 0, 255).astype(np.uint8)
    rv = np.clip(ref.R * 240 / np.percentile(ref.R, 99.8), 0, 255).astype(np.uint8)
    rv = cv2.resize(rv, (vg.shape[0],) * 2, interpolation=cv2.INTER_AREA)
    ml.imsave(W.path('calibrate.png'), np.hstack([vg, rv]))
    lap('xong. calibrate.png: trái = bản đồ tối góc, phải = ảnh mốc')
