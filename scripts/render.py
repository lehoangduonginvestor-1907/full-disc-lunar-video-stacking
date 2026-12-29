"""Bước 8. Dựng ảnh cuối và tự kiểm tra.
  python render.py --work W --style natural|mineral|mono|raw|sharp --out THƯ_MỤC --name TÊN [--sat 1.0] [--contrast 1.0] [--exposure 1.0] [--veil 1.0]

natural: màu thật tăng nhẹ. mineral: màu khoáng vật (biển titan cao = xanh, đất nhiều sắt/già = nâu) có trần mềm để không bệt.
mono: đơn sắc. raw, sharp: hai ảnh trung gian (stack chưa làm nét; đã làm nét nhưng chưa chỉnh tông).
--sat, --contrast, --exposure, --veil là hệ số nhân so với công thức có sẵn.
Xuất TIFF 16-bit không nén (lưới 2x) + PNG 8-bit, rồi gọi check.py để in bảng đạt/xem lại/hỏng và tạo tờ crop 100% phải xem bằng mắt."""
import argparse, os, time
import numpy as np, cv2
import moonlib as ml
from moonlib import blur, smooth
from chroma import GRID, RG

BASE = 1158.66  # bán kính đĩa (px lưới 2x) của bộ dữ liệu gốc; các cỡ làm mờ co giãn theo R
STYLE = dict(natural=dict(k=1.08, s=.12, l1=.18, l2=0., gain=(1.3, 1.3), amp=(9., 9.), wb=(1.06, 1., .93), neutral=0.),
    mineral=dict(k=1.05, s=.18, l1=.26, l2=.15, gain=(14.5, 13.), amp=(.47, .62), wb=(1., .985, 1.), neutral=-.017),
    mono=dict(k=1.08, s=.12, l1=.18, l2=0., gain=(0., 0.), amp=(9., 9.), wb=(1., 1., 1.), neutral=0.))


def ell(r):
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))


class Std:
    """đổi qua lại giữa lưới 2x và lưới chuẩn 640 px"""

    def __init__(s, sc):
        s.n, s.k = 2 * sc.S, 2 * sc.R / RG

    def _w(s, a, n, k, m):
        c, o = (n - 1) / 2, (a.shape[0] - 1) / 2
        return cv2.warpAffine(np.asarray(a, np.float32), np.float32([[k, 0, c - k * o], [0, k, c - k * o]]), (n, n),
            flags=m, borderMode=ml.REPL)

    def down(s, a):
        q = max(1, int(s.k))
        b = cv2.resize(np.asarray(a, np.float32), None, fx=1 / q, fy=1 / q,
            interpolation=cv2.INTER_AREA) if q > 1 else a
        return s._w(b, GRID, q / s.k, cv2.INTER_LINEAR)

    def up(s, a):
        return s._w(a, s.n, s.k, cv2.INTER_CUBIC)


# ------------------------------------------------------------------ bản đồ màu
def highland_trend(s, I, L, h):
    """Màu trung vị của cao nguyên theo độ cao Mặt Trời. Cao nguyên ngả xanh khi nắng xiên (do góc nắng, không phải khoáng vật): trừ phần lệch đi."""
    e = np.array([5, 7, 9, 11, 13, 15, 18, 21, 24, 28, 33, 40, 50, 65, 90])
    mid, t, top = [], [], []
    for a, b in zip(e[:-1], e[1:]):
        k = I & (h >= a) & (h < b)
        if k.sum() < 300:
            continue
        mid.append((a + b) / 2)
        top.append(np.percentile(L[k], 88))
    if len(mid) < 5 or mid[-1] < 28:
        return None, None, 0.
    H = I & (L / np.maximum(np.interp(h, mid, top), 1e-3) > .8)
    t = np.array([np.median(s[k]) if (k := H & (abs(h - m) < 1.5 + .06 * m)).any() else np.nan for m in mid])
    ok = np.isfinite(t)
    if ok.sum() < 5 or not (ok & (np.array(mid) >= 28)).any():
        return None, None, 0.
    mid, t = np.array(mid)[ok], t[ok]
    ref = float(np.median(t[mid >= 28][:3]))
    d = ref - np.convolve(np.r_[t[0], t, t[-1]], [.25, .5, .25], 'valid')
    return mid, np.clip(np.where(mid < 35, d, 0), -.025, .025), ref


def guided(p, W, r, eps):
    """lọc giữ ranh giới biển/cao nguyên"""
    b = lambda a: cv2.blur(a, (2 * r + 1, 2 * r + 1))
    n = b(W) + 1e-6
    m = b(p * W) / n
    v = np.maximum(b(p * p * W) / n - m * m, 0)
    a = v / (v + eps)
    return b(a * W) / n * p + b(m * (1 - a) * W) / n


def median(a, k):
    p = k // 2
    v = np.lib.stride_tricks.sliding_window_view(np.pad(a, p, mode='edge'), (k, k))
    return np.median(v.reshape(*a.shape, -1), axis=-1).astype(np.float32)


def compact(raw, D, r=9, lo=.36, hi=.50):
    """0..1: vật nhỏ rất sáng/tối so với nền (Aristarchus, Proclus, Grimaldi...). Quanh chúng quang học sinh cặp màu giả cam/xanh."""
    disc = D < 0
    f = np.where(disc, np.log(np.maximum(blur(raw, .7), 1.)), 0).astype(np.float32)
    f = np.where(disc, f, blur(f, 4) / np.maximum(blur(disc * 1., 4), 1e-3)).astype(np.float32)
    T = np.maximum(cv2.morphologyEx(f, cv2.MORPH_TOPHAT, ell(r)), cv2.morphologyEx(f, cv2.MORPH_BLACKHAT, ell(r)))
    return np.clip(blur(cv2.dilate(smooth(blur(T, .8), lo, hi).astype(np.float32), ell(4)), 1.5), 0, 1)


def colour_map(sc, z, raw, D, lit, key='s', verbose=False):
    """bản đồ s trên lưới chuẩn: bù góc nắng, bỏ đốm lẻ, gộp cặp màu giả, kéo màu từ trong ra sát rìa, giữ ranh giới. -> s, mức cao nguyên"""
    s, w = z[key].astype(np.float32), z['w']
    w = np.clip(w / np.percentile(w[z['I']], 95), 0, 1).astype(np.float32)
    h = sc.sun_alt(GRID, RG)
    L = blur(raw, 2)
    I = z['I'] & (D < -24)
    mid, dl, ref = highland_trend(blur(s, 1.2), I, L, h)
    if mid is not None:
        s = s + np.interp(h, mid, dl).astype(np.float32)
        if verbose:
            print('  bù màu cao nguyên theo độ cao nắng:', {float(m): round(float(v), 4) for m, v in zip(mid,
                dl) if v})
    elif verbose:
        print('  CHÚ Ý: không đủ dải độ cao nắng để bù màu theo góc nắng (trăng lưỡi liềm?), bỏ qua')
    lo, hi = np.percentile(blur(s, 1.2)[I], (1.3, 99.1))
    s = np.clip(s, min(lo, -.05), max(hi, .03))
    keep = np.clip((-D - 40) / 16, 0, 1) * lit + (1 - lit) * np.clip((-D - 4) / 6, 0, 1) * smooth(h, 4, 9)
    W = (w * keep * smooth(ml.to_c(L), 36, 60)).astype(np.float32)
    W[W < .02] = 0
    q = np.maximum(1 - smooth(h, 12, 26), (1 - smooth(-D, 60, 150)) * lit)
    m = (median(s, 5) * (1 - q) + blur(median(s, 11), 1.5) * q).astype(np.float32)
    F = compact(raw, D) * (D < -8)
    Wn = (w * np.clip((-D - 24) / 12, 0, 1)).astype(np.float32)
    m = ((1 - F) * m + F * blur(m * Wn, 5) / np.maximum(blur(Wn, 5), 1e-3)).astype(np.float32)
    y2 = blur(m * W, 24) / np.maximum(blur(W, 24), 1e-6)
    y1 = (blur(m * W, 3.6) + .02 * y2) / (blur(W, 3.6) + .02)
    d0 = blur(W, .9)
    y = (blur(m * W, .9) + .05 * y1) / (d0 + .05)
    y[blur(W, 24) < 1e-4] = 0
    return guided(y.astype(np.float32), np.clip(d0, .02, 1), 5, .006 ** 2).astype(np.float32), ref


def colour_curve(s, s0, gain, amp):
    """tuyến tính quanh màu trung tính, trần mềm ở hai đầu: vùng rất xanh / rất nâu không bị rực"""
    u = s - s0
    k = 1 / (1 + np.exp(-np.clip(u / .004, -40, 40)))
    f = lambda G, A: A * np.tanh(G * u / A)
    return k * f(gain[0], amp[0]) + (1 - k) * f(gain[1], amp[1])


def ratios(v, wb):
    # giữ nguyên độ sáng
    r, g, b = wb[0] * np.exp(.6 * v), wb[1], wb[2] * np.exp(-.8 * v)
    n = .2126 * r + .7152 * g + .0722 * b
    return [(q / n) ** (1 / 2.2) for q in (b, np.full_like(r, g), r)]


# ------------------------------------------------------------------ tông
def deveil(y, ks, h, D, veil=1., cap=.30, seen=True):
    """trừ lớp sáng tán xạ mỏng phủ phía đêm, để trời và phía đêm tối đều mà không cắt bóng gần terminator"""
    L = ml.to_L(y)
    # vùng nắng xiên 2-4 độ càng tối thì càng ít thứ được phép trừ, nếu không bóng miệng hố ở đó bị bệt đen
    k = (h > 2) & (h < 4) & (D < -15 * ks) & seen
    # không có vùng ấy (trăng tròn, nguyệt thực, chỉ quay phần sáng) thì cũng không có phía đêm nào để làm sạch: phần tối trên đĩa là thật
    q = float(np.clip(.07 * np.median(L[k]) / cap, .05, 1)) if k.sum() > 500 else .05
    q = max(q * veil, 1e-3)
    c = cap * q
    v = blur(cv2.erode(blur(L, 3), ell(max(8, round(30 * ks)))), 20 * ks)
    n = ((h < -5) & (D < -8 * ks) & seen).astype(np.float32)
    if n.sum() > 5000:
        # Nơi chưa có nắng thì không có gì để giữ: mây mỏng, bóng ma của kính, trời còn sáng, nhiễu cộng dồn làm cả vùng ấy sáng đều lên
        # thì trừ đúng mức trung bình đo được, và cho phép trừ tới mức đó ở sát terminator
        m = min(veil, 1) * (blur(L * n, 60 * ks) + 1e-3 * float(np.median(L[n > 0]))) / (blur(n, 60 * ks) + 1e-3)
        c = np.maximum(c, m * (1 - smooth(h, 0, 3)))
        v = np.maximum(v, 1.15 * m * smooth(-h, 4, 8))
        c = np.maximum(c, 1.15 * m * smooth(-h, 4, 8))
    v = np.minimum(v, c)
    L = np.maximum(L - .92 * v, 0)
    # quá terminator thì chỉ đỉnh núi cao mới bắt nắng, mà đỉnh núi thì sáng rõ: thứ mờ hơn hẳn là ánh tán xạ và nhiễu, bỏ mạnh tay hơn
    s = min(veil, 1) * smooth(-h, 1.5, 3.5)
    m = blur(L, 3)
    # Bóng sâu dưới khoảng 15/255 chỉ còn hoa văn li ti do video 8-bit làm tròn mức sáng: làm mượt đi.
    # Chỉ làm ở chỗ cả lân cận đều tối; làm sát mép bóng thì ánh sáng loang vào trong, thành viền kép
    w = 1 - smooth(blur(cv2.dilate(blur(L, 1), ell(6)), 1.5), .15, .9)
    return ml.to_c((L * (1 - w) + blur(L, 1.3) * w) * smooth(m, .02 * q + .06 * s, .20 * q + .25 * s))


def tone(y, M, ks, k, s, l1, l2, cap=.955):
    """tương phản cục bộ (làm mờ chuẩn hóa trong đĩa, nếu không sẽ có quầng sáng ở rìa) + chữ S nhẹ + vai mềm chống cháy sáng.
    Vai mềm nén độ sáng nền của từng chỗ, chi tiết nhỏ nằm trên nền đó giữ nguyên: nén thẳng từng pixel thì lõi Aristarchus, Tycho và các tia sáng bẹt đi.
    M là mặt nạ mềm của đĩa. Đừng cắt cứng tại biên đĩa: gần hai mũi tối, mặt nạ rộng hơn biên nên vết cắt hiện thành đường răng cưa."""
    x = y * k / 255
    nb = lambda v, q: blur(v * M, q) / np.maximum(blur(M, q), .05)
    b1, b2 = nb(x, 28 * ks), nb(x, 90 * ks)
    x = x + (l1 * (x - b1) + l2 * (b1 - b2)) * smooth(b1, .10, .35)
    x = np.where(x > 0, x - s * smooth(x, .18, .42) * np.sin(2 * np.pi * np.clip(x, 0, 1)) / (2 * np.pi), 0)
    knee = lambda v, a, m: np.where(v < a, v, a + (m - a) * np.tanh((v - a) / (m - a)))
    b = np.maximum(nb(x, 5 * ks), 1e-3)
    return knee(x * (knee(b, .70, .90) / b), .90, 1.) * cap


class Render:
    """giữ sẵn dữ liệu của một thư mục làm việc để dựng nhiều phương án nhanh"""

    def __init__(s, work, sharp='sharp', veil=1.):
        s.sc = sc = ml.Scene(work)
        W = sc.work
        s.lb = sc.limb()
        s.st = Std(sc)
        s.ks = 2 * sc.R / BASE
        z = np.load(W.path(sharp + '.npz'))
        s.y0, s.noise, s.e, s.raw = z['y'], z['noise'], z['e'], np.maximum(z['raw'], 0)
        # ảnh trước khi làm nét, đã gỡ nhòe có hướng (nếu có lens.npz): check.py so vọt cạnh với ảnh này
        s.base = z['base'] if 'base' in z.files else ml.to_c(s.raw)
        # chu kỳ của gợn quanh điểm sáng so với bộ dữ liệu gốc (file cũ không ghi fr thì coi như bằng 1)
        s.rho = float(np.clip(.48 / z['fr'], .6, 3)) if 'fr' in z.files else 1.
        s.D = s.lb.dist(s.e)
        s.mask = s.lb.mask(s.raw, s.e)
        s.cover = z['cover'] if 'cover' in z.files else None  # chỗ không clip nào quay tới, xem merge.py
        if s.cover is not None:
            s.mask = s.mask * s.cover
        s.h = sc.sun_alt()
        s.y = deveil(s.y0, s.ks, s.h, s.D, veil, seen=True if s.cover is None else s.cover > .98)
        # Chỗ nắng cao không có bóng, chi tiết chỉ chênh vài mức sáng nên trông mềm hơn vùng terminator: nâng nhẹ dải 3-12 px ở đó.
        # Đây là phép tuyến tính nên không sinh thêm viền như khi tăng --strength
        b = lambda q: blur(s.y * s.mask, q * s.rho) / np.maximum(blur(s.mask, q * s.rho), .05)
        s.y = s.y + .25 * smooth(s.h, 12, 35) * (b(1.2) - b(5))
        p = W.path('chroma.npz')
        s.z = np.load(p) if os.path.exists(p) else None
        s.cm = {}
        s.Ds, s.rs = s.st.down(s.D / s.ks), s.st.down(s.raw)
        s.lit = s.st.down(s.lb.tab(s.lb.AW))

    def colour(s, key='s'):
        if s.z is None:
            return np.zeros_like(s.y), 0.
        if key not in s.cm:
            m, ref = colour_map(s.sc, s.z, s.rs, s.Ds, s.lit, key, key == 's')
            s.cm[key] = s.st.up(m), ref
        return s.cm[key]

    def __call__(s, style='natural', sat=1., contrast=1., exposure=1., key='s', ped=.010, top=.972):
        """-> BGR 0..1 mã hóa gamma"""
        if style == 'raw':
            x = np.clip(ml.to_c(s.raw) * .74 / 255 * (1 if s.cover is None else s.cover), 0, 1)
            return ped + (1 - ped) * np.stack([x] * 3, -1)
        if style == 'sharp':
            x = np.clip(np.maximum(s.y0, 0) * .74 / 255 * s.mask, 0, 1)
            return ped + (1 - ped) * np.stack([x] * 3, -1)
        p = STYLE[style]
        x = tone(s.y, s.mask, s.ks, p['k'] * exposure, *[p[q] * contrast for q in ('s', 'l1', 'l2')])
        v = np.zeros_like(x)
        if p['gain'][0]:
            m, ref = s.colour(key)
            v = colour_curve(m, ref + p['neutral'] if p['neutral'] else 0., [g * sat for g in p['gain']], [q * max(sat,
                1) ** .5 for q in p['amp']])
            # tắt màu dần về phía terminator theo góc nắng, không theo độ sáng
            v = v * smooth(blur(np.maximum(s.y, 0), 14 * s.ks), 44, 76) * smooth(s.h, 4, 13)
        wb = (1., 1., 1.) if s.z is None else p['wb']
        # giảm màu vừa đủ ở chỗ rất sáng để không kênh nào chạm trần
        big = np.max(ratios(v, wb), 0)
        t = np.clip(np.log(top / np.maximum(x, 1e-3)) / np.maximum(np.log(big), 1e-4), 0, 1)
        # chốt chặn cuối
        a = np.stack([x * c for c in ratios(v * t, wb)], -1)
        a *= np.minimum(1, .976 / np.maximum(a.max(-1), 1e-3))[..., None]
        return (ped + (1 - ped) * np.clip(a * s.mask[..., None], 0, 1)).astype(np.float32)


def save(stem, a):
    os.makedirs(os.path.dirname(os.path.abspath(stem)), exist_ok=True)
    a = np.clip(a, 0, 1)
    ok, b = cv2.imencode('.tif', (a * 65535 + .5).astype(np.uint16), [cv2.IMWRITE_TIFF_COMPRESSION, 1])
    assert ok
    b.tofile(stem + '.tif')
    n = min(2048, a.shape[0])
    p = cv2.resize(a, (n, n), interpolation=cv2.INTER_LANCZOS4) if n < a.shape[0] else a
    # Lanczos có thể vọt lên 255
    ok, b = cv2.imencode('.png', (np.clip(p, 0, .984) * 255 + .5).astype(np.uint8), [cv2.IMWRITE_PNG_COMPRESSION, 7])
    assert ok
    b.tofile(stem + '.png')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--work', required=True,
        help='thư mục làm việc của đêm này (probe.py tạo ra)')
    ap.add_argument('--style', default='natural', choices=[*STYLE, 'raw', 'sharp'],
        help='natural và mineral và mono là ảnh cuối; raw và sharp là ảnh trung gian')
    ap.add_argument('--out', required=True,
        help='thư mục ghi ảnh')
    ap.add_argument('--name', default='Moon',
        help='phần đầu của tên file')
    ap.add_argument('--sat', type=float, default=1.,
        help='nhân độ đậm màu: 0.8 dịu hơn, 1.2 đậm hơn')
    ap.add_argument('--contrast', type=float, default=1.,
        help='nhân độ tương phản: 0.8 giữ bóng nhiều hơn')
    ap.add_argument('--exposure', type=float, default=1.,
        help='nhân độ sáng: 0.95 khi vùng sáng bị bẹt')
    ap.add_argument('--veil', type=float, default=1.,
        help='mức trừ lớp sáng mỏng phía đêm: 0.3 khi bóng gần terminator bệt đen, 0 = không trừ')
    ap.add_argument('--sharp', default='sharp', help='tên file kết quả của bước sharpen')
    ap.add_argument('--force', action='store_true', help='cho phép ghi đè')
    a = ap.parse_args()
    T = time.time()
    stem = os.path.join(a.out, f'{a.name}_{a.style}')
    if os.path.exists(stem + '.tif') and not a.force:
        raise SystemExit('Đã có ' + stem + '.tif. Đổi --name, hoặc thêm --force nếu chắc chắn muốn ghi đè.')
    R = Render(a.work, a.sharp, a.veil)
    img = R(a.style, a.sat, a.contrast, a.exposure)
    save(stem, img)
    print('Đã ghi %s.tif và .png (%d px) | %.0f giây' % (stem, img.shape[0], time.time() - T))
    if a.style not in ('raw', 'sharp'):
        import check
        check.report(R, img, stem, a.style, dict(sat=a.sat, contrast=a.contrast, exposure=a.exposure))
