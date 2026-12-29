"""Kiểm tra chất lượng: bảng số đạt/xem lại/hỏng và tờ crop phải xem bằng mắt.
  python check.py --work W --img ANH.tif [--style mineral]     chấm một ảnh cuối (render.py tự gọi bước này)
  python check.py --work W --resolution                        chi tiết thật nhỏ tới đâu (so hai nửa dữ liệu độc lập)
  python check.py --work W --compare A.tif B.tif --out so.png   hai phương án cạnh nhau, cùng vùng, phóng 250%

Số đo chỉ bắt được lỗi đã biết. Viền kép, vệt giun, cặp màu giả chỉ lộ ở 100-250% nên luôn phải mở hai tờ crop ra nhìn."""
import argparse, copy, os, struct
import numpy as np, cv2
import moonlib as ml
from moonlib import blur, smooth
from freq import Tiles

LUM = np.array([.0722, .7152, .2126], np.float32)
KM = 1737.4


def font(size):
    from PIL import ImageFont
    for f in ('segoeui.ttf', 'arial.ttf', 'DejaVuSans.ttf', 'NotoSans-Regular.ttf', 'LiberationSans-Regular.ttf',
        '/System/Library/Fonts/Supplemental/Arial.ttf', '/System/Library/Fonts/Supplemental/Arial Unicode.ttf'):
        try:
            return ImageFont.truetype(f, size), lambda t: t
        except OSError:
            pass
    # máy không có font nào đủ dấu tiếng Việt: in không dấu
    import unicodedata
    return ImageFont.load_default(), lambda t: ''.join(c for c in unicodedata.normalize('NFD', t.replace('đ', 'd').replace('Đ',
        'D')) if ord(c) < 128)


def sheet(cells, cols, path, size=480):
    """cells: [(nhãn, ảnh BGR uint8 vuông)]"""
    from PIL import Image, ImageDraw
    rows = -(-len(cells) // cols)
    c = Image.new('RGB', (cols * (size + 6) - 6, rows * (size + 34)), (24, 24, 24))
    d = ImageDraw.Draw(c)
    f, plain = font(19)
    for i, (t, a) in enumerate(cells):
        x, y = i % cols * (size + 6), i // cols * (size + 34)
        a = cv2.resize(a, (size, size), interpolation=cv2.INTER_CUBIC if a.shape[0] < size else cv2.INTER_AREA)
        c.paste(Image.fromarray(cv2.cvtColor(a, cv2.COLOR_BGR2RGB)), (x, y + 30))
        d.text((x + 6, y + 3), plain(t), font=f, fill=(235, 235, 235))
    ok, b = cv2.imencode('.png', cv2.cvtColor(np.array(c), cv2.COLOR_RGB2BGR))
    b.tofile(path)


def spots(R):
    """tự chọn vùng kiểm tra: 2 ở terminator, 2 ở rìa sáng, 1 vùng sáng mạnh, 1 vùng biển phẳng, 2 mũi tối -> [(loại, tên, x, y)] trên lưới 2x"""
    n = R.y.shape[0]
    q = 8
    m = n // q
    dn = lambda a: cv2.resize(np.asarray(a, np.float32), (m, m), interpolation=cv2.INTER_AREA)
    c = (n - 1) / 2
    R2 = R.lb.R0
    ks = R.ks
    y = np.maximum(R.y, 0)
    hp = y - blur(y, 8)
    ct = np.sqrt(np.maximum(blur(dn(hp * hp), 5), 0))
    h, D = dn(R.h), dn(R.D)
    inn = D < -120 * ks
    O = []
    t = np.where(inn & (h > 3) & (h < 16), ct, 0)
    for k in (1, 2):
        j, i = np.unravel_index(np.argmax(t), t.shape)
        if t[j, i] <= 0:
            break
        O.append(('term', f'Terminator {k}', i * q, j * q))
        yy, xx = np.mgrid[0:m, 0:m]
        t = np.where(np.hypot(xx - i, yy - j) < .45 * R2 / q, 0, t)
    u = np.radians(R.sc.J['sun_dir'])
    for k, da in ((1, 0), (2, 55)):
        O.append(('limb', f'Rìa sáng {k}', c + (R2 - 60 * ks) * np.cos(u + np.radians(da)),
            c + (R2 - 60 * ks) * np.sin(u + np.radians(da))))
    F = {k: (c + v[0] * R2, c + v[1] * R2) for k, v in known(R).items()}
    pk = {k: y[int(b) - 30:int(b) + 31, int(a) - 30:int(a) + 31].max() for k, (a, b) in F.items() if R.h[int(b),
        int(a)] > 8 and R.D[int(b), int(a)] < -60}
    far = {k: v for k, v in pk.items() if min(np.hypot(F[k][0] - o[2], F[k][1] - o[3]) for o in O) > .3 * R2} or pk
    if far:
        k = max(far, key=far.get)
        O.append(('bright', f'Vùng sáng: {k}', *F[k]))
    else:
        b = np.where(inn & (h > 8), dn(blur(y, 2)), 0)
        j, i = np.unravel_index(np.argmax(b), b.shape)
        O.append(('bright', 'Vùng sáng nhất', i * q, j * q))
    L = dn(blur(y, 6))
    deep = D < -max(120 * ks, min(240., .45 * R2))
    f = np.where(deep & (h > 18) & (L > 40), cv2.dilate(ct, np.ones((9, 9))), 9e9)
    if f.min() >= 9e8:
        f = np.where(inn & (h > 18) & (L > 40), cv2.dilate(ct, np.ones((9, 9))), 9e9)
    j, i = np.unravel_index(np.argmin(f), f.shape)
    if f[j, i] < 9e8:
        O.append(('flat', 'Vùng phẳng, tăng tương phản', i * q, j * q))
    # hai mũi, nơi rìa sáng tắt dần vào phía đêm: góc mũi dịch về sát ±90 độ khi gần bán nguyệt / lưỡi liềm
    da_c = float(90 + np.clip(14 * np.cos(np.radians(R.sc.J['phase'])), 2, 14))
    for k, da in ((1, da_c), (2, -da_c)):
        O.append(('cusp', f'Mũi tối {k}, kéo sáng', c + (R2 - 12 * ks) * np.cos(u + np.radians(da)), c + (R2 - 12 * ks) * np.sin(u + np.radians(da))))
    return O


def known(R):
    """các miệng hố mốc khớp chắc với ảnh mẫu (điểm từ 0,6); dưới mức đó thì tên không đáng tin"""
    return {k: v for k, v in R.sc.J['features'].items() if len(v) > 2 and v[2] >= .6}


def cut(img, x, y, w):
    n = img.shape[0]
    a, b = [int(np.clip(round(v - w / 2), 0, n - w)) for v in (x, y)]
    return img[b:b + w, a:a + w]


def crops(img, S, w):
    out = []
    for kind, name, x, y in S:
        p = cut(img, x, y, w // 2 if kind == 'ring' else w).astype(np.float32)
        if kind in ('flat', 'ring'):
            m = p.mean((0, 1), keepdims=True)
            p = .45 + (4 if w < 300 else 2) * (p - m) + (m - m.mean())
        elif kind == 'cusp':
            p = (np.clip(p - .006, 0, .16) / .16) ** .6
        out.append((name, (np.clip(p, 0, 1) * 255 + .5).astype(np.uint8)))
    return out


def overview(img):
    """toàn đĩa 360 độ kéo sáng vùng tối không cắt trần: giữ rõ cả quầng mờ 10/255 lẫn khe tối của viền kép 70-120/255"""
    p = np.clip(img.astype(np.float32) - .006, 0, 1) ** .42
    return ('Toàn đĩa 360°, kéo sáng nền/rìa', (np.clip(p, 0, 1) * 255 + .5).astype(np.uint8))


def worst_limb_arc(Y, raw, lb, seen, ms):
    """So ảnh cuối Y với rìa sáng thật của ảnh stack thô raw quanh đủ 360 độ: bắt viền kép mờ hoặc chỏm sọc cục bộ mà trung bình cả vòng bỏ sót.
    -> (độ sáng trung vị cung 15° nặng nhất ở dải 4..15 px ngoài rìa thật raw, thang 255; bề rộng lấn ngoài rìa thật, px; góc giữa cung nặng nhất, độ)"""
    span = max(45, int(.045 * lb.R0))
    th = np.linspace(0, 2 * np.pi, 360, endpoint=False)
    dr = np.arange(-span - 25, span + 15, 1.0)
    mx = (lb.C + (lb.R0 + dr[None, :]) * np.cos(th[:, None])).astype(np.float32)
    my = (lb.C + (lb.R0 + dr[None, :]) * np.sin(th[:, None])).astype(np.float32)
    PY = cv2.remap((Y * 255.).astype(np.float32), mx, my, cv2.INTER_LINEAR) - ms
    PR = cv2.remap(ml.to_c(raw).astype(np.float32), mx, my, cv2.INTER_LINEAR)
    S = cv2.remap(seen.astype(np.float32), mx, my, cv2.INTER_LINEAR)
    lit = lb.AW[::max(1, lb.NT // 360)][:360] > .9
    vis = S[:, (dr > -25) & (dr < 15)].min(1) > .98
    arc_out, arc_ext = np.full(360, np.nan), np.full(360, np.nan)
    for k in np.nonzero(lit & vis)[0]:
        pr, py = PR[k], PY[k]
        ref_r = float(np.percentile(pr[dr < -span], 80))
        ref_y = float(np.percentile(py[dr < -span], 80))
        if ref_r < 25 or ref_y < 25:
            continue
        ir = np.nonzero(pr > .45 * ref_r)[0]
        iy = np.nonzero(py > max(6., .08 * ref_y))[0]
        if len(ir) and len(iy):
            j = ir[-1]
            arc_ext[k] = dr[iy[-1]] - dr[j]
            sl = py[min(j + 4, len(py)):min(j + 16, len(py))]
            if len(sl) >= 5:
                arc_out[k] = float(sl.mean())
    po, pe = np.r_[arc_out, arc_out[:14]], np.r_[arc_ext, arc_ext[:14]]
    wo = [(float(np.nanmedian(po[i:i + 15])), (i + 7) % 360) for i in range(360) if np.isfinite(po[i:i + 15]).sum() >= 10]
    we = [float(np.nanmedian(pe[i:i + 15])) for i in range(360) if np.isfinite(pe[i:i + 15]).sum() >= 10]
    best_o, best_a = max(wo, key=lambda x: x[0]) if wo else (0., 0)
    return (best_o, max(we) if we else 0., best_a)


ASK = dict(term='bóng miệng hố có viền đen kép, lõi xám ở giữa bóng, hay vệt lặp song song với cạnh không?',
    limb='có đường sáng/tối chạy song song với rìa, răng cưa, hay thềm xám ngoài rìa không? chi tiết có mềm hẳn hoặc kéo thành sọc so với các ô khác không?',
    bright='đỉnh sáng còn chi tiết hay bẹt thành mảng trắng? có quầng cam/xanh sát cạnh không?',
    flat='nền có vệt giun, đốm hạt, ô vuông hay mảng màu loang không?',
    cusp='sát rìa có đường răng cưa, đường kẻ song song với rìa hay thềm xám không?',
    ring='quanh chấm sáng có vòng đồng tâm mờ không, rõ tới mức nào? (chỉ có trong tờ 250%, phóng 500%)',
    full='rà đủ 4 góc phần tư (12h, 3h, 6h, 9h): có viền kép mờ, chỏm sọc, quầng xám dính rìa, gập góc, hay vết cắt thẳng không? Nếu có vết cắt thẳng/khuyết đen, đối chiếu probe.png xem là do nguồn bị cắt khung hay lỗi xử lý.')


def tiff_info(p):
    b = open(p, 'rb')
    h = b.read(8)
    en = '<' if h[:2] == b'II' else '>'
    b.seek(struct.unpack(en + 'I', h[4:])[0])
    t = {}
    for _ in range(struct.unpack(en + 'H', b.read(2))[0]):
        d = b.read(12)
        g, ty, ct, v = struct.unpack(en + 'HHII', d)
        t[g] = (ct, struct.unpack(en + 'H', d[8:10])[0] if ty == 3 and ct == 1 else v)
    if t[258][0] > 2:
        b.seek(t[258][1])
        bits = struct.unpack(en + 'H', b.read(2))[0]
    else:
        bits = t[258][1] & 0xffff
    return bits, t.get(259, (1, 1))[1] == 1


def dipoles(R):
    """cặp màu giả quanh vật nhỏ rất sáng: độ lệch màu hai bên vật trên bản đồ màu cuối, và chúng có cùng hướng không (cùng hướng = lỗi quang học)"""
    import render
    m, _ = R.colour()
    s = R.st.down(m)
    L = np.log(np.maximum(blur(R.rs, .7), 1.)).astype(np.float32)
    h = R.sc.sun_alt(render.GRID, render.RG)
    T = blur(cv2.morphologyEx(L, cv2.MORPH_TOPHAT, render.ell(4)), 1.5)
    P = np.argwhere((T == cv2.dilate(T, np.ones((9, 9)))) & (T > .22) & (R.Ds < -50) & (h > 22))
    P = P[np.argsort(-T[tuple(P.T)])][:25]
    V = []
    raw = R.z['s']
    V0 = []
    for y, x in P:
        yy, xx = np.mgrid[-9:10, -9:10]
        d = np.hypot(yy, xx)
        near, far = d <= 4.8, (d > 6) & (d < 8.8)
        g = lambda a, K: np.linalg.lstsq(np.stack([np.ones(K.sum()), xx[K] / 4, yy[K] / 4], 1), a[y - 9:y + 10,
            x - 9:x + 10][K], rcond=None)[0][1:]
        V.append(g(s, near) - g(s, far))
        V0.append(g(raw, near) - g(raw, far))
    if len(V) < 5:
        return None
    V, V0 = np.array(V), np.array(V0)
    return float(np.median(np.hypot(*V0.T))), float(np.median(np.hypot(*V.T))), float(np.hypot(*V0.sum(0)) / np.hypot(*V0.T).sum()), len(V)


def rings(R, Y, most=40):
    """Vòng đồng tâm mờ quanh các hố sáng nhỏ đứng riêng trên nền phẳng, do làm nét khuếch đại những gợn rất yếu quanh điểm sáng.
    Chọn hố trên ảnh stack chưa làm nét (hố nào ở đó đã có gợn thì bỏ, vì có thể là địa hình thật), rồi đo trên ảnh cuối Y biên độ
    của dao động đúng chu kỳ vòng theo bán kính (3-4,6 px lưới 2x ở dữ liệu gốc).
    -> (% so với độ sáng của hố, đỉnh-đáy thang 255, số hố, [(x, y) ba hố lộ vòng rõ nhất]), trung vị; None = quá ít hố để đo"""
    q, rc = R.rho, ml.to_c(R.raw).astype(np.float32)
    rr, th = np.arange(5, 14.01, .25), np.linspace(0, 2 * np.pi, 96, endpoint=False)
    B = [np.linalg.pinv(np.stack([np.ones_like(rr), rr, rr ** 2, rr ** 3, np.cos(2 * np.pi * f * rr) / (rr / 5) ** .5,
        np.sin(2 * np.pi * f * rr) / (rr / 5) ** .5], 1))[4:] for f in np.arange(1 / 4.6, 1 / 3, .012)]

    def amp(a, y, x):
        v = [(p[:, None, None] + q * rr[None, :, None] * g(th)).astype(np.float32) for p, g in ((x, np.cos), (y, np.sin))]
        z = cv2.remap(a, v[0].reshape(len(x), -1), v[1].reshape(len(x), -1), cv2.INTER_CUBIC)
        # 8 múi quanh hố: vòng thật có ở mọi hướng và cùng pha, hố bên cạnh chỉ có ở một phía nên bị trung vị loại đi
        z = z.reshape(len(x), len(rr), 8, 12).mean(3)
        return 2 * np.max([np.hypot(*np.median(np.einsum('kr,nrs->kns', b, z), 2)) for b in B], 0)

    n = int(np.ceil(15 * q))
    d = np.hypot(*np.mgrid[-n:n + 1, -n:n + 1])
    K = ((d > 7 * q) & (d < 15 * q)).astype(np.float32)
    K /= K.sum()

    def around(a):
        """trung bình và độ gồ ghề của nền quanh từng điểm"""
        m = cv2.filter2D(a, cv2.CV_32F, K)
        return m, np.sqrt(np.maximum(cv2.filter2D(a * a, cv2.CV_32F, K) - m * m, 1e-4))

    mu, sd = around(rc)
    g = blur(rc, q) - blur(rc, 3.5 * q)
    w = 2 * int(5 * q) + 1
    P = np.argwhere((g == cv2.dilate(g, np.ones((w, w)))) & (g > 1.6) & (sd < .045 * mu) & (R.D < -150 * R.ks))
    if len(P) < 30:
        return None
    k = int(round(3 * q))
    j, i = np.mgrid[-k:k + 1, -k:k + 1]
    peak = lambda a, m: a[P[:, :1, None] + j, P[:, 1:, None] + i] - m[tuple(P.T)][:, None, None]
    v = np.maximum(peak(rc, mu), 0)
    y, x = [P[:, c] + (v * v * o).sum((1, 2)) / np.maximum((v * v).sum((1, 2)), 1e-6) for c, o in ((0, j), (1, i))]
    v = v.max((1, 2))
    ok = np.nonzero((amp(rc, y, x) < .06 + .005 * v) & (v > 4))[0]
    if len(ok) < 30:
        return None
    # hố nổi rõ nhất so với nền quanh nó: vòng chỉ lộ, và chỉ đo sạch được, trên nền phẳng
    ok = ok[np.argsort(sd[tuple(P.T)][ok] / v[ok])][:most]
    P, y, x = P[ok], y[ok], x[ok]
    Y = (Y * 255).astype(np.float32)
    mu, sd = around(Y)
    a, top = amp(Y, y, x), np.maximum(peak(Y, mu).max((1, 2)), 1)
    b = np.argsort(-a / sd[tuple(P.T)])[:3]
    return float(100 * np.median(a / top)), float(np.median(a)), len(P), [(float(x[c]), float(y[c])) for c in b]


def rim(R, n=192):
    """Mức làm nét ở rìa sáng so với trong đĩa: chi tiết cỡ 3-5 px video mạnh lên bao nhiêu lần từ ảnh stack tới ảnh đã làm nét, trung vị
    các ô ở rìa chia cho trung vị các ô bên trong. Rìa không bao giờ nét hơn trong đĩa, nên dưới 1 nghĩa là rìa bị làm nét thiếu.
    Chỉ tính ô có tín hiệu gấp đôi nhiễu: chỗ ống kính làm mờ hẳn thì không có gì để làm nét. -> (số lần, phần ô ở rìa còn tín hiệu);
    số lần = None khi quá ít ô để đo"""
    lb = R.lb
    tl = Tiles(lb.SZ // 2, lb.R0 / 2, n)
    on = ml.smooth(-R.D, 12, 40)  # chỉ đo trên mặt đĩa thật, không dính đường biên
    low = np.maximum(blur(on, 30), .02)
    P = [tl.pad(((q - blur(q * on, 30) / low) * on).astype(np.float32)) for q in (ml.to_c(R.raw), R.y0, R.noise)]
    area, r = tl.pad(on), tl.rc / tl.R2
    a = np.degrees(np.arctan2(*(tl.c - tl.SZ / 2).T))
    near = abs((a - R.sc.J['sun_dir'] + 180) % 360 - 180) < 75
    cy, cx = np.clip(tl.c, 0, tl.SZ - 1).astype(int).T
    k = (tl.FR > .2) & (tl.FR < .3)
    g, seen = [[], []], [0, 0]
    for i in np.nonzero(tl.act & near & (((r < .8) & (R.h[cy, cx] > 8)) | ((r > .9) & (r < 1.02))))[0]:
        p = tl.at(i)
        if (area[p] * tl.WE).sum() > .2 * tl.WE.sum():
            u, v, m = [(abs(np.fft.rfft2(q[p] * tl.WE)[k]) ** 2).sum() for q in P]
            seen[int(r[i] > .85)] += 1
            if v > 5 * m:
                g[int(r[i] > .85)].append(np.sqrt(v / max(u, 1e-9)))
    return float(np.median(g[1]) / np.median(g[0])) if min(map(len, g)) > 3 else None, len(g[1]) / seen[1] if seen[1] else 1.


def shape(Y, lb, seen=None, thr=.45):
    """Rìa sáng trong ảnh có nằm đúng trên vòng tròn mà mọi phép tính (góc nắng, nền trời, hồ sơ rìa) dựa vào không.
    Các khung có thể khớp nhau hết mà vẫn cùng khớp vào một ảnh mốc bị kéo méo. -> (% bán kính mà 90% số góc không vượt quá, tỷ lệ cung sáng hợp lệ)"""
    a, q = np.arange(0, lb.NT, 20), np.linspace(.6, 1.14, int(.54 * lb.R0) + 1)
    a = a[lb.AW[a] > .9]
    if len(a) < 20:
        return None, 1.
    m = [(lb.C + q * lb.R0 * f(lb.TH[a])[:, None]).astype(np.float32) for f in (np.cos, np.sin)]
    P = cv2.remap(Y.astype(np.float32), *m, cv2.INTER_LINEAR)
    top = np.percentile(P[:, q < 1], 90, axis=1)
    disc_ref = float(np.percentile(Y[lb.r < .85 * lb.R0], 90)) if (lb.r < .85 * lb.R0).any() else float(np.median(top))
    vis = cv2.remap(seen.astype(np.float32), *m, cv2.INTER_LINEAR)[:, (q > .9) & (q < 1.1)].min(1) > .98 if seen is not None else np.ones(len(a), bool)
    ok = (top > .25 * max(disc_ref, float(np.median(top[vis])) if vis.any() else 0., 1e-6)) & vis
    frac = float(ok.sum() / max(int(vis.sum()), 1))
    if ok.sum() < 20:
        return None, frac
    return 100 * float(np.percentile([abs(q[np.nonzero(p > thr * t)[0][-1]] - 1) for p, t in zip(P[ok], top[ok])], 90)), frac


def report(R, img, stem, style, opts={}):
    seen = np.ones(R.D.shape, bool)
    if R.cover is not None:  # chỗ không clip nào quay tới thì để đen, không chấm
        R = copy.copy(R)
        seen = R.cover > .98
        R.D, R.h = np.where(seen, R.D, 99).astype(np.float32), np.where(seen, R.h, -50).astype(np.float32)
        R.Ds = R.st.down(R.D / R.ks)
    lb, ks, D, h = R.lb, R.ks, R.D, R.h
    r = lb.r
    Y = img @ LUM
    rows = []
    bad = 0

    def gate(name, val, ok, warn, text, low=True):
        s = 0 if (val <= ok if low else val >= ok) else 1 if (val <= warn if low else val >= warn) else 2
        rows.append((('đạt', 'XEM LẠI', 'HỎNG')[s], name, text))
        return s

    sky = r > lb.R0 + max(14 * ks, 9)
    ms, ss = img[sky].mean(0) * 255, img[sky].std(0) * 255
    gate('nền trời', float(max(np.ptp(ms) * 1.5, ss.max())), .6, 1.5,
        'B G R trung bình %.1f %.1f %.1f, dao động %.2f (thang 255)' % (*ms, ss.max()))
    n = (h < -8) & (r < lb.R0 - 6) & seen
    if n.sum() > 5000:
        v = Y[n].mean() * 255 - ms.mean()
        gate('phía đêm', v, 1.5, 4., 'sáng hơn trời %.2f, dao động %.2f' % (v, Y[n].std() * 255))
    mx = img.max(-1)
    f = float((mx > .985).mean())
    pk = {k: round(float(cut(mx, lb.C + x * lb.R0, lb.C + y * lb.R0, max(24, int(80 * ks))).max()), 3) for k, (x, y,
        _) in known(R).items() if k in ('Aristarchus', 'Tycho', 'Copernicus',
        'Proclus') and h[int(lb.C + y * lb.R0), int(lb.C + x * lb.R0)] > 5}
    gate('cháy sáng', f, 0, 1e-5, 'cao nhất %.3f, pixel trên 0,985: %.4f%% | đỉnh: %s' % (mx.max(), 100 * f,
        ', '.join('%s %.3f' % v for v in pk.items()) or 'không có miệng hố mốc nào khớp'))
    day = (h > 2) & (D < -15 * ks)
    v = 100 * float((Y[day] * 255 <= 4).mean())
    if R.sc.J.get('eclipse'):
        rows.append(('', 'bóng bị bệt đen', '%.2f%% vùng có nắng rơi xuống <= 4/255 (đêm nguyệt thực: bóng Trái Đất tối là bình thường)' % v))
    else:
        gate('bóng bị bệt đen', v, .6, 1.5, '%.2f%% vùng có nắng rơi xuống <= 4/255' % v)
    v = 100 * float((Y[day] > .93).mean())
    gate('vùng sáng bị ép bẹt', v, .3, 1.5, '%.2f%% vùng có nắng trên 0,93' % v)
    sn = None if R.cover is None else seen
    v1, f1 = shape(Y, lb, sn, .45)
    v2, f2 = shape(ml.to_c(R.raw) / 255., lb, sn, .62)
    vs = [x for x in (v1, v2) if x is not None]
    if vs:
        v = max(vs)
        if min(f1, f2) < .5 and v <= 2.:
            rows.append(('XEM LẠI', 'hình đĩa', 'chỉ %.0f%% cung rìa sáng đủ sáng (sai hướng nắng, đĩa lệch, hoặc nguyệt thực); phần đo được lệch %.1f%% bán kính' % (100 * min(f1, f2), v)))
        else:
            gate('hình đĩa', v, 2., 4., 'rìa sáng lệch khỏi vòng tròn %.1f%% bán kính (đo cả trên stack thô chưa đắp mặt nạ; bản tốt 0,2-1,3)' % v)
    elif min(f1, f2) < .5:
        rows.append(('XEM LẠI', 'hình đĩa', 'phần lớn cung rìa dự kiến bị tối (chỉ %.0f%% sáng): kiểm tra geometry.png xem có sai hướng nắng hay đĩa lệch không' % (100 * min(f1, f2))))
    th = (np.arange(lb.NT) * lb.DT)
    P = lb.polar((Y * seen).astype(np.float32), R.e)
    if R.cover is not None:
        P[lb.polar(seen.astype(np.float32), R.e) < .98] = np.nan
    d = lb.RR
    prof, i = [], np.radians(R.sc.J['phase'])
    j = float(np.clip(lb.R0 / 900, .45, 1))  # đĩa nhỏ: so với chỗ gần rìa hơn, không thì đo nhầm địa hình sáng dần ra rìa
    for a in np.arange(-80, 80, 10):
        k = abs((th - R.sc.J['sun_dir'] - a - 5 + 180) % 360 - 180) < 5
        if np.isnan(P[k][:, (d > -45 * j) & (d < -3)]).any(1).mean() > .5:
            continue  # quá nửa cung này không clip nào quay tới
        m = np.nanmedian(P[k], 0)
        # trăng khuyết nhiều thì mặt đất vốn sáng dần ra rìa (Lommel-Seeliger), đừng tính đó là vòng sáng giả
        q = np.minimum(1 + d / lb.R0, .9995)
        z = np.sqrt(1 - q * q)
        m0 = np.maximum(np.sin(i) * q * np.cos(np.radians(a + 5)) + z * np.cos(i), 1e-3)
        m = m / (m0 / (m0 + z)) ** (np.clip((R.sc.J['phase'] - 60) / 40, 0, 1) / 2.2)
        prof.append((np.median(m[(d > -45 * j) & (d < -28 * j)]), m))
    lo = .15 * np.median([v[0] for v in prof] or [0])
    prof = np.array([m / v for v, m in prof if v > max(lo, 1e-3)] or [np.ones(len(d))])
    z = prof[:, (d > -22 * j) & (d < -3)]
    v = float(np.median(z.max(1)))
    gate('vòng sáng ở rìa', v, 1.10, 1.2, 'sát rìa so với bên trong: trung vị các góc %.2f, góc nặng nhất %.2f' % (v,
        z.max()))
    v, m = rim(R)
    if v:
        gate('làm nét ở rìa', v, .9, .75, 'chi tiết ở rìa được làm rõ bằng %.2f lần trong đĩa (bản tốt 1,0-1,35; bản lỗi rìa mờ 0,64-0,77)' % v +
            ('' if m > .75 else '; %.0f%% rìa chỉ còn nhiễu nên không làm nét được, đó là do nguồn' % (100 - 100 * m)), False)
    elif m < .5:  # rìa có được quay, nhưng chi tiết nhỏ ở đó chìm trong nhiễu
        rows.append(('', 'làm nét ở rìa', 'rìa chỉ còn nhiễu ở cỡ chi tiết nhỏ nên không làm nét được: do nguồn (ống kính mờ ở rìa, rung, hoặc ít frame)'))
    out = (D > 6) & (D < 14) & (lb.tab(lb.AW) > .9) & seen
    v = float(Y[out].mean() * 255 - ms.mean()) if out.any() else 0.
    w_out, w_ext, w_ang = worst_limb_arc(Y, R.raw, lb, seen, float(ms.mean()))
    # lấy mức nặng hơn giữa trung bình cả vòng (ngưỡng 1 / 3) và cung 15° nặng nhất ngoài rìa thật (ngưỡng 3,5 / 8)
    s_out = max(0 if v <= 1. else 1 if v <= 3. else 2, 0 if w_out <= 3.5 else 1 if w_out <= 8. else 2)
    rows.append((('đạt', 'XEM LẠI', 'HỎNG')[s_out], 'quầng ngoài rìa',
        'sáng hơn trời %.2f; cung 15° nặng nhất ngoài rìa thật %.1f / 255 tại %d° (lấn %.0f px)' % (v, w_out, w_ang, w_ext)))
    I = (D < -60 * ks) & (h > 12)
    ns = R.noise * 1.05
    b1, b2 = float(ns[I].std()), float((blur(ns, 1.5) - blur(ns, 5))[I].std())
    gate('nhiễu', b1, .6, 1.2, '%.2f / 255 (trước khử nhiễu)' % b1)
    gate('nhiễu cỡ vệt giun', b2, .3, .6, '%.2f / 255 ở cỡ 3-10 px' % b2)
    rc = R.base
    k5 = np.ones((7, 7), np.uint8)
    J = (D < -20 * ks) & (h > 0)
    hi, lo = np.maximum(R.y0 - cv2.dilate(rc, k5), 0), np.maximum(cv2.erode(rc, k5) - R.y0, 0)
    v = float(np.percentile(np.maximum(hi, lo)[J], 99.9))
    gate('vọt quá cạnh', v, 22., 32.,
        '0,1%% nặng nhất vượt min/max của ảnh stack %.0f / 255 (bản tốt 17, bản Wiener thô 47)' % v)
    u, q = R.y0 - blur(R.y0, 2.5), rc - blur(rc, 2.5)
    E = J & (blur(abs(rc - blur(rc, 4)), 3) > 4)
    v = 100 * float(((u * q < 0) & (abs(u) > 3) & (abs(q) > 1))[E].mean()) if E.any() else 0.
    # Mục trên đo trước bước tông. Mục này đo trên chính ảnh cuối: vạch đen rộng 1-2 px sát mép bóng mà ảnh stack không có
    y = (Y * 255).astype(np.float32)
    K = [cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (q, q)) for q in (3, 9)]
    dark = lambda x: cv2.morphologyEx(x, cv2.MORPH_CLOSE, K[0]) - x
    E = (y < 30) & (cv2.dilate(y, K[1]) > 45) & (D < -15 * ks)
    w = 100 * float(((dark(y) > 5) & (dark(rc) < 1))[E].mean()) if E.sum() > 2000 else 0.
    gate('vạch đen sát mép bóng', w, 5., 12., '%.1f%% diện tích mép bóng (bản tốt 2-3, bản lỗi 8-17)' % w)
    gate('viền kép, lõi xám', v, 1.5, 3.,
        '%.2f%% pixel gần cạnh bị đảo lồi thành lõm so với ảnh stack (bản tốt 0,8, bản Wiener thô 7,3)' % v)
    spot = []
    q = rings(R, Y)
    if q:
        spot = [('ring', 'Hố nhỏ %d, tăng tương phản' % (k + 1), *c) for k, c in enumerate(q[3])]
        gate('vòng quanh hố nhỏ', q[0], 2., 4.,
            '%.1f%% độ sáng của hố (%.1f / 255), trung vị %d hố trên nền phẳng (bản tốt 1,4%%, chưa xóa vòng 2,5%%, bản cắt cụt 5,2%%)' % q[:3])
    else:
        rows.append(('', 'vòng quanh hố nhỏ', 'quá ít hố nhỏ đứng riêng để đo, hãy nhìn bằng mắt ở ô vùng phẳng'))
    if style == 'mineral':
        v = float(R.z['err']) if R.z is not None and 'err' in R.z.files else 0.
        gate('độ tin của màu', v, .006, .011, 'sai số màu cỡ lớn ước chừng ±%.4f, tín hiệu ±0,021%s' % (v,
            '' if v < .006 else ': quá ít clip hoặc Mặt Trăng ít đổi chỗ trong khung, nên xuất natural hoặc mono'))
        q = dipoles(R)
        sat = (img.max(-1) - img.min(-1))[I] * 255
        rows.append(('', 'độ đậm màu', 'trung vị %.0f, 5%% đậm nhất %.0f (bản chuẩn: 16 và 38)' % (np.median(sat),
            np.percentile(sat, 95))))
        if q:
            gate('cặp màu giả', q[1], .003, .006,
                'lệch màu hai bên %d vật sáng nhỏ: %.4f trước xử lý, %.4f sau; mức cùng hướng %.2f (gần 1 = lỗi quang học)' % (q[3],
                q[0], q[1], q[2]))
    if os.path.exists(stem + '.tif'):
        bits, plain = tiff_info(stem + '.tif')
        t = cv2.imdecode(np.fromfile(stem + '.tif', np.uint8), -1)
        g = cv2.imdecode(np.fromfile(stem + '.png', np.uint8), -1).max() if os.path.exists(stem + '.png') else -1
        gate('định dạng', 0 if bits == 16 and plain and t.max() < 65535 and g < 255 else 1, 0, 0,
            'TIFF %d-bit %s, lớn nhất %d/65535; %s' % (bits, 'không nén' if plain else 'CÓ NÉN', t.max(),
            'PNG lớn nhất %d/255' % g if g >= 0 else 'không có PNG đi kèm'))
    print('\nBẢNG KIỂM TRA', os.path.basename(stem), opts if any(v != 1 for v in opts.values()) else '')
    [print('  %-8s %-24s %s' % r_) for r_ in rows]
    S = spots(R)
    if w_out > 3.5:
        wa = np.radians(w_ang)
        S.append(('limb', 'Rìa xấu nhất (%d°)' % w_ang, lb.C + (lb.R0 - 40 * ks) * np.cos(wa), lb.C + (lb.R0 - 40 * ks) * np.sin(wa)))
    ov = overview(img)
    sheet(crops(img, S, 480) + [ov], 3, stem + '_check100.png')
    sheet(crops(img, S + spot, 192), 3, stem + '_check250.png')
    print('\nMỞ XEM ảnh toàn đĩa và hai tờ crop rồi trả lời từng câu (số đo không bắt được mọi lỗi):\n  %s\n  %s\n  %s' % (
        stem + '.png', stem + '_check100.png', stem + '_check250.png'))
    [print('  - %s: %s' % (n_, ASK[k])) for k, n_, *_ in S + [('full', ov[0])] + spot[:1]]
    return rows


def resolution(work, name='merged'):
    sc = ml.Scene(work)
    z = np.load(sc.work.path(name + '.npz'))
    tl = Tiles(sc.S, sc.R)
    from sharpen import to_gamma
    a, b = to_gamma(z['A'], z['B'])
    a, b = [tl.pad(q - blur(q, 20)) for q in (a, b)]
    bd = tl.fine
    h = sc.sun_alt()
    D = sc.limb().dist(z['e'])
    F, km, w = [], [], []
    for i in np.nonzero(tl.act)[0]:
        cy, cx = np.clip(tl.c[i], 0, 2 * sc.S - 1).astype(int)
        if D[cy, cx] > -150 * sc.R / 580 or h[cy, cx] < 4:
            continue
        p = tl.at(i)
        A, B = np.fft.rfft2(a[p] * tl.WE), np.fft.rfft2(b[p] * tl.WE)
        c = bd((A * B.conj()).real) / np.sqrt(bd(abs(A) ** 2) * bd(abs(B) ** 2))
        c = np.clip(2 * c / (1 + c), -1, 1)
        k = np.nonzero((c < .5) & (bd.f > .1))[0]
        F.append(bd.f[k[0]] if len(k) else bd.f[-1])
    F = np.array(F)
    q = np.percentile(F, (10, 50, 90))
    s = KM / sc.R
    print('Chi tiết thật (tương quan hai nửa > 0,5) tới %.2f / %.2f / %.2f chu kỳ/px (10/50/90%% số ô) = %.1f / %.1f / %.1f km một chu kỳ' % (*q,
        *(s / q)))
    print('Lưới 2x chứa được tới 1,0 chu kỳ/px, nên %s' % ('không cần drizzle lớn hơn' if q[2] < .85 else 'nên thử lưới drizzle lớn hơn'))
    print('Con số này là cận trên: lỗi giống nhau ở cả hai nửa (sharpen của máy) cũng được tính là chi tiết.')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--work', required=True,
        help='thư mục làm việc của đêm này (probe.py tạo ra)')
    ap.add_argument('--img',
        help='ảnh TIFF cần kiểm tra')
    ap.add_argument('--style', default='natural',
        help='kiểu của ảnh đó (natural, mineral, mono)')
    ap.add_argument('--sharp', default='sharp',
        help='tên file kết quả của bước sharpen đã dùng cho ảnh đó')
    ap.add_argument('--resolution', action='store_true',
        help='đo chi tiết thật nhỏ nhất của stack')
    ap.add_argument('--compare', nargs=2,
        help='ghép crop của hai ảnh A B cạnh nhau')
    ap.add_argument('--out', default='compare.png',
        help='file ảnh ghép của --compare')
    a = ap.parse_args()
    rd = lambda p: cv2.imdecode(np.fromfile(p, np.uint8), -1)[...,
        :3].astype(np.float32) / (65535 if p.lower().endswith(('.tif', '.tiff')) else 255)
    if a.resolution:
        resolution(a.work)
    if a.img:
        import render
        report(render.Render(a.work, a.sharp), rd(a.img), os.path.splitext(a.img)[0], a.style)
    if a.compare:
        import render
        R = render.Render(a.work, a.sharp)
        A, B = [rd(p) for p in a.compare]
        n = R.y.shape[0]
        A, B = [cv2.resize(v, (n, n), interpolation=cv2.INTER_CUBIC) if v.shape[0] != n else v for v in (A, B)]
        S = [s for s in spots(R) if s[1] not in ('Terminator 2', 'Rìa sáng 2')]
        V = [rings(R, v @ LUM) for v in (A, B)]
        if V[0]:
            S += [('ring', 'Hố nhỏ %d' % (k + 1), *c) for k, c in enumerate(V[0][3][:2])]
        c = [x for p, q in zip(crops(A, S, 192), crops(B, S, 192)) for x in (('A  ' + p[0], p[1]), ('B  ' + q[0],
            q[1]))]
        sheet(c, 4, a.out, 360)
        d = (B - A) @ LUM * 255
        I = R.D < -20
        print('Khác nhau về độ sáng: trung bình %.2f, std %.2f / 255 | A = %s, B = %s | %s' % (d[I].mean(), d[I].std(),
            *[os.path.basename(p) for p in a.compare], a.out))
        # độ mạnh của chi tiết theo cỡ, đo trên mặt đĩa
        y = [(v @ LUM * 255).astype(np.float32) for v in (A, B)]
        r = []
        for q in (.8, 1.6, 3.2):
            u, v = [(blur(x, q) - blur(x, 2 * q))[I].std() for x in y]
            r.append(v / max(u, 1e-6))
        print('Chi tiết của B so với A: cỡ nhỏ %.2f lần, vừa %.2f lần, lớn %.2f lần (chỉ đúng khi hai ảnh dựng từ cùng một thư mục làm việc).' % tuple(r))
        if V[0] and V[1]:
            print('Vòng quanh hố nhỏ: A %.1f%%, B %.1f%% độ sáng của hố.' % (V[0][0], V[1][0]))
        print('Nhiều chi tiết hơn chưa chắc là tốt hơn: so thêm mục "vọt quá cạnh", "viền kép", "vòng quanh hố nhỏ" và "nhiễu" của từng ảnh.')
