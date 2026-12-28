"""Bước 6. Làm nét: đo độ nhòe thật của ảnh stack rồi giải chập vừa đủ, có khử nhiễu và chống ringing.
  python sharpen.py --work W [--in merged] [--out sharp] [--strength 1.0] [--ft 0.60] [--f0 0.26] [--ring 1.0] [--lens lens]

0) Nếu có lens.npz (bước lens.py): vùng nào ống kính làm nhòe theo một hướng thì kéo hướng đó về ngang hướng nét nhất, trong giới hạn nhiễu.
1) Đo độ nhòe từng ô: phổ chéo hai nửa A/B (không dính nhiễu) so với phổ địa hình tự nhiên của Mặt Trăng, chỉ tính trên mặt đĩa thật.
2) Ảnh nền G0: đưa mọi ô về cùng một độ mờ Gauss (khử luôn quầng nét do điện thoại tự thêm). Mờ đều, không ringing.
3) Ảnh nét S: lọc Wiener theo SNR đo được, đích là PSF Gauss hẹp hơn; khử nhiễu wavelet với nhiễu đo từ A-B;
   ở vùng phẳng xóa các vòng đồng tâm mờ mà bước này sinh ra quanh hố sáng nhỏ (--ring).
4) Ghép: y = nền + (S - nền) nén theo biên độ. Cạnh vốn đã mạnh thì thêm ít, chi tiết mờ thì thêm gần đủ;
   phần thêm trái dấu với độ lồi/lõm của ảnh (ringing) bị giảm; bóng tối và sát rìa làm nét nhẹ hơn.
--strength: >1 mạnh tay hơn, <1 nhẹ hơn. Tăng cho tới khi check.py báo ringing thì lùi lại một nấc.
Ghi sharp.npz: y (thang chuẩn c), noise (nửa hiệu A-B sau xử lý)."""
import argparse, os, time
import numpy as np, cv2
import moonlib as ml
from moonlib import blur, smooth
from freq import Tiles

GAM = 1 / 2.2
UNIT = 165 / 100 ** GAM  # L^GAM -> thang chuẩn c
B3 = np.array([1, 4, 6, 4, 1], np.float32) / 16


def to_gamma(A, B):
    """đưa hai nửa sang miền gamma; tuyến tính hóa phần chênh A-B để nhiễu ở vùng tối không bị lệch"""
    M = np.maximum((A + B) / 2, 0)
    D = (A - B) / 2
    s = GAM * np.maximum(M, .4) ** (GAM - 1)
    return (M ** GAM + s * D).astype(np.float32), (M ** GAM - s * D).astype(np.float32)


# ln phổ công suất tự nhiên của mặt Trăng theo số chu kỳ trên một bán kính đĩa. Đo trên đĩa 581 px, đúng cho mọi cỡ đĩa từ 130 tới 800 px: chỗ thưa
# là biển và cao nguyên nên dốc hơn, từ 56 chu kỳ trở đi là hố và núi, dốc đều 1,6 bậc
NATURE = np.log([8, 12, 18, 26, 38, 56]), np.array([2.99, 1.94, 1.12, .52, 0, -.52])


def terrain(f, y, snr, R):
    """Phổ y (ln công suất) = phổ tự nhiên + mức chung - g ln f - 2 u f^2 (nhòe Gauss) + quầng nét do máy tự thêm. Giải chung một lượt, vì ảnh nhòe nặng
    thì phổ dốc hẳn ngay từ chi tiết lớn, khớp riêng phần đó sẽ tưởng địa hình vốn dốc và báo ảnh nét. -> (ln phổ mà ảnh không nhòe phải có, g)"""
    x, (nu, p) = np.log(f * R), NATURE
    P = np.interp(x, nu, p) - 1.6 * np.maximum(x - nu[-1], 0) - 2.6 * np.minimum(x - nu[0], 0)
    X = np.stack([np.ones(len(f)), -np.log(f / .05), -2 * f * f, 2 * (1 - np.exp(-(f / .16) ** 2))], 1)
    snr = np.maximum(snr, 0)
    ok = (f > .014) & np.isfinite(y) & np.minimum.accumulate((np.sqrt(snr) > 1.5) | (f < .1))
    w = np.clip(np.sqrt(snr) / 3, .2, 1) * np.where((f > .03) & (f < .09), 3, 1) / .12
    v, on = np.ones(len(f)), np.ones(4)
    for _ in range(14):
        W = (w * np.sqrt(v))[:, None]
        A = np.vstack([(X * on * W)[ok], np.diag([0, 1 / .1, 1e-6, 1 / .3])])
        c = np.linalg.lstsq(A, np.r_[((y - P) * W[:, 0])[ok], 0, 0, 0, 0], rcond=None)[0] * on
        v = 1 / (1 + ((y - P - X @ c) / .24) ** 2)
        on[2:] *= c[2:] >= 0
    return P + c[0] - c[1] * np.log(f / .05), c[1]


def measure(tl, a, b, D):
    """-> dict(S phổ tín hiệu, N phổ nhiễu, M đường truyền tần số, act, inner) theo từng ô. Chỉ đo trên mặt đĩa thật (D < -12): đường nối với
    phần phản chiếu ngoài rìa là một nếp gấp sắc, tính cả nó thì ô ở rìa bị tưởng là đã nét sẵn và gần như không được làm nét"""
    bd = tl.fine
    f = bd.f
    K = len(f)
    n = len(tl.T)
    S, N, act = np.zeros((n, K)), np.zeros((n, K)), tl.act.copy()
    on = smooth(-D, 12, 52)
    if getattr(tl, 'cover', None) is not None:
        on = on * tl.cover  # chỗ không clip nào quay tới chỉ là nền mờ lấp vào, tính cả thì tưởng cả đĩa đang mờ
    hp = lambda q: (q - blur(q * on, 80) / np.maximum(blur(on, 80), .02)) * on
    pa, pb, mk = tl.pad(a * on), tl.pad(b * on), tl.pad(on)
    day = getattr(tl, 'day', None)
    day = None if day is None else tl.pad(day * on)
    ha, hb = [tl.pad(hp(q)) for q in (a, b)]
    area = np.zeros(n)
    for i in np.nonzero(act)[0]:
        p = tl.at(i)
        area[i] = (mk[p] * tl.WE).sum() / tl.WE.sum()
        if area[i] < .02:
            continue  # ô nằm ngoài rìa: lấy theo ô bên cạnh
        m = (pa[p] * tl.WE).sum() / tl.WE.sum() / area[i]
        if m < .3 or day is not None and (day[p] * tl.WE).sum() < .01 * area[i] * tl.WE.sum():
            # ô phía đêm: chỉ có nhiễu, tính vào thì số đo chung của trăng lưỡi liềm sai hẳn
            act[i] = False
            continue
        fa, fb = np.fft.rfft2(ha[p] * tl.WE) / m, np.fft.rfft2(hb[p] * tl.WE) / m
        S[i], N[i] = bd((fa * fb.conj()).real), bd(abs(fa - fb) ** 2) / 4
    good = act & (S[:, :12].min(1) > 0) & (area > .15)
    inner = good & (tl.rc < .86 * tl.R2)
    ln = np.log(np.maximum(S, 1e-30))
    w = np.where(S > 0, np.minimum(np.maximum(S, 0) / np.maximum(N, 1e-30), 30) / 30, 0)[inner]
    off = np.zeros(n)
    for _ in range(6):  # phổ chung, sau khi khử mức riêng của từng ô
        mean = ((ln - off[:, None])[inner] * w).sum(0) / np.maximum(w.sum(0), 1e-9)
        off = ((ln - mean)[:, 3:10] * bd.n[3:10]).sum(1) / bd.n[3:10].sum()
    base, slope = terrain(f, mean, np.median((S / np.maximum(N, 1e-30))[inner], 0), tl.R2 / 2)
    common = .5 * (mean - base)  # ln MTF chung = độ hụt so với phổ địa hình tự nhiên
    # Mọi ô dùng chung một độ mờ. Độ mờ đo riêng từng ô từ phổ chỉ chạy theo loại địa hình (biển trông như bị nhòe, cao nguyên trông như nét sẵn)
    M = np.repeat(np.exp(common)[None], n, 0)
    M[:, f < .05] = 1
    S, N = tl.smooth(np.maximum(S, 0)), np.maximum(tl.smooth(N), 1e-30)
    s = S / N
    k = f > .12
    # SNR giảm đơn điệu, tránh đáp ứng răng cưa
    s = np.minimum.accumulate(np.where(k, s, np.maximum(s, s[:, k].max(1, keepdims=True))), 1)
    return dict(f=f, M=M, snr=s, act=act, inner=inner, beta=slope, mean=mean, w=w.sum(0), n=bd.n)


def lens_gain(z, tl, f):
    """lens.npz -> số lần cần nâng ở (ô, tần số f, hướng) để hướng nhòe ngang hướng nét nhất của ô. Chỗ độ nét theo hướng đó chỉ còn dưới
    khoảng 0,2 thì thôi: phép thử có đáp án cho thấy chi tiết ở đó đã sai pha, nâng lên chỉ ra vệt giả"""
    v, e = z['off'], z['err'][:, None, None]
    m = v.mean(-1, keepdims=True)
    s2 = ((v - m) ** 2).mean((1, 2), keepdims=True)
    v = m + (v - m) * s2 / (s2 + 4 * e ** 2)  # đo không chắc thì co về 0
    d2 = ((tl.c[:, None] - 2 * z['pos'][None]) ** 2).sum(-1)
    w = np.exp(-d2 / (2 * 96 ** 2)) + 1e-4 * np.exp(-d2 / (2 * 300 ** 2)) + 1e-12
    v = np.einsum('ik,bkd->ibd', w / w.sum(1, keepdims=True), v)
    keep = np.minimum.accumulate(smooth(np.exp(np.minimum(v, 0)), .05, .5), 1)
    h = 1 + (np.exp(np.sort(v, -1)[..., -2:].mean(-1, keepdims=True) - v).clip(1, 6) - 1) * keep
    x, g = np.log(np.maximum(f, 1e-3)), np.log(np.r_[.025, np.sqrt(z['edge'][1:] * z['edge'][:-1]), .4])
    h = np.concatenate([np.ones_like(h[:, :1]), h, np.ones_like(h[:, :1])], 1)
    k = np.clip(np.searchsorted(g, x, 'right') - 1, 0, len(g) - 2)
    u = np.clip((x - g[k]) / (g[k + 1] - g[k]), 0, 1)[None, :, None]
    return h[:, k] * (1 - u) + h[:, k + 1] * u


def unsmear(tl, a, b, D, z, q=2.):
    """kéo hướng bị ống kính làm nhòe về ngang hướng nét nhất của từng ô; hướng nét giữ nguyên, chỗ tín hiệu chìm trong nhiễu cũng giữ nguyên"""
    E = measure(tl, a, b, D)
    h = lens_gain(z, tl, E['f'])
    s = E['snr'][:, :, None] / h ** 2 / (1 / h ** 2).mean(-1, keepdims=True)
    H = 1 + (h - 1) * s / (s + q)
    H[~E['act']] = 1
    i = np.argmin(abs(E['f'] - .14))
    h = H[E['act'] & (tl.rc < tl.R2), i].max(-1)
    print('Gỡ nhòe có hướng của ống kính: hướng nhòe nhất được nâng trung vị %.2f lần, nhiều nhất %.2f lần (chi tiết cỡ 7 px)' % (np.median(h), h.max()))
    return tl.filt([a, b], E['f'], H)


def response(E, target, q, gmax):
    """đáp ứng lọc từng ô: đưa MTF đo được về exp(-(f/target)^2), nhân Wiener snr/(snr+q)"""
    f = E['f']
    T = np.exp(-(f / target) ** 2)
    H = np.minimum(T / E['M'], gmax) * E['snr'] / (E['snr'] + q)
    return T, H


def atrous(a, J):
    out, c = [], a.astype(np.float32)
    for j in range(J):
        k = np.zeros(4 * 2 ** j + 1, np.float32)
        k[::2 ** j] = B3
        s = cv2.sepFilter2D(c, cv2.CV_32F, k, k, borderType=cv2.BORDER_REFLECT_101)
        out.append(c - s)
        c = s
    return out, c


def dering(m, c, q, k):
    """-> hệ số 0..1 cho một cỡ chi tiết m, và mặt nạ vùng phẳng. Vòng giả = gợn yếu trong khoảng 14 px quanh một đỉnh mạnh, trên nền mà cỡ
    chi tiết lớn hơn (c) cho thấy là phẳng. Trên cao nguyên không phân biệt được vòng với địa hình thật nên để nguyên."""
    e = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(round(14 * q)) + 1,) * 2)
    far = lambda a: blur(cv2.dilate(np.abs(a).astype(np.float32), e), 2 * q)
    flat = 1 - smooth(np.sqrt(np.maximum(blur(c * c, 2 * q), 0)) / np.maximum(far(c), 1e-3), .12, .30)
    # độ gồ ghề của cả khu vực khoảng 44 px (thang 255). Dùng trung vị nên vài hố lẻ không làm sai: biển 0,4-0,9, cao nguyên từ 3
    n = max(16, int(round(c.shape[0] / (4 * q))))
    u = np.sqrt(cv2.resize((c * c).astype(np.float32), (n, n), interpolation=cv2.INTER_AREA))
    u = cv2.medianBlur(np.clip(np.log2(np.maximum(u, .01) / .01) * 20, 0, 255).astype(np.uint8), 11)
    # điểm nằm sát bờ biển thì xét khu vực lệch hẳn về phía phẳng hơn, không thì vòng quanh các hố ven bờ bị bỏ sót
    u = np.min([cv2.warpAffine(u, np.float32([[1, 0, 5 * i], [0, 1, 5 * j]]), u.shape[::-1], borderMode=cv2.BORDER_REPLICATE)
        for i in (-1, 0, 1) for j in (-1, 0, 1)], 0)
    u = cv2.resize((.01 * 2 ** (u / 20.)).astype(np.float32), c.shape[::-1], interpolation=cv2.INTER_LINEAR)
    flat = flat * (1 - smooth(u, 1.2, 2.4))
    v = np.maximum(blur(m * m, 1.5 * q), 1e-9)
    return blur(1 - flat * np.clip((.09 * k * far(m)) ** 2 / v, 0, 1), .8 * q), flat


def denoise(a, b, q=1., ring=1., kap=(1.6, 1.3, 1., .6), win=(3, 4, 6, 8)):
    """hệ số wavelet co theo Wiener cục bộ; nhiễu đo thẳng từ A-B và trọng số mượt nên không sinh vệt giun.
    q: chu kỳ của vòng giả so với bộ dữ liệu gốc (3,7 px lưới 2x). -> ảnh, phần mặt ảnh được coi là phẳng"""
    (wa, ca), (wb, cb) = atrous(a, len(kap)), atrous(b, len(kap))
    y, flat = (ca + cb) / 2, None
    for j in range(len(kap)):
        m, d = (wa[j] + wb[j]) / 2, (wa[j] - wb[j]) / 2
        n, v = blur(blur(d * d, win[j]), win[j] * 1.5), blur(m * m, win[j])
        g = np.clip((v - kap[j] * n) / np.maximum(v, 1e-9), 0, 1)
        if ring > 0 and j < (2 if q < 1.4 else 3):
            r, flat = dering(m, sum(wa[j + 1:j + 3] + wb[j + 1:j + 3]) / 2, q, ring)
            g = g * r
        y += g * m
    return y, flat


def combine(g0, S, D, e0, st=1., rho=1.):
    """nền g0 + phần nét (S - g0) đã nén theo biên độ ở từng cỡ chi tiết. st: độ mạnh; rho: cỡ hạt mờ so với bộ dữ liệu gốc (1 = f0 0,26)"""
    X, hi, lo = (S - g0) * st, 8. * st, 4. * st
    q = g0 - blur(g0, 2.5 * rho)
    t = abs(q) / (abs(q) + 1)
    X = np.where(X * q < 0, X * (1 - .75 * t), X)  # trái dấu với độ lồi/lõm = ringing
    b = np.maximum(g0, 0)
    d = 1 - smooth(blur(b, 1. * rho), 30, 75)
    X = np.where((X > 0) & (q < 0), X * (1 - d * t), X)  # đáy bóng tối không được sáng hơn ảnh mờ của chính nó
    X = X * (.3 + .7 * smooth(blur(b, 1.5 * rho), 4, 45))  # vùng tối: làm nét nhẹ
    X = X * (.15 + .85 * smooth(-D, 3, 30))  # sát rìa: giảm dần
    w, res = atrous(X, len(e0))
    y = g0 + res
    extra = len(e0) - 4
    for j, x in enumerate(w):
        e = np.sqrt(np.maximum(blur(x * x, 3 if j < extra else (3, 4, 6, 8)[j - extra]), 0))
        y = y + x / np.sqrt(1 + (e / e0[j]) ** 2)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(round(3 * rho)) + 1,) * 2)
    # vượt khỏi min/max lân cận thì chỉ được một lượng nhỏ
    H, L = blur(cv2.dilate(g0, k), 1.), blur(cv2.erode(g0, k), 1.)
    u, v = np.maximum(y - H, 0), np.maximum(L - y, 0)
    lo_ = np.maximum(np.minimum(lo, .5 * L + .5), 1e-3)
    return np.clip(y, L, H) + hi * np.tanh(u / hi) - lo_ * np.tanh(v / lo_)


def final(raw, g0, S, D, lit, e0, st, rho):
    """vùng tương phản thấp dựa trên nền G0; cạnh mạnh/terminator dựa trên ảnh stack gốc (vốn đã nét sẵn)"""
    h = raw - blur(raw, 12 * rho)
    c = np.sqrt(np.maximum(blur(h * h, 12 * rho), 0))
    w = smooth(c, 8, 16) * (1 - (1 - smooth(-D, 0, 40)) * lit)
    return (w * combine(raw, S, D, e0, st, rho) + (1 - w) * combine(g0, S, D, e0, st, rho)).astype(np.float32)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--work', required=True,
        help='thư mục làm việc của đêm này (probe.py tạo ra)')
    ap.add_argument('--in', dest='inp', default='merged',
        help='tên file kết quả của bước merge')
    ap.add_argument('--out', default='sharp',
        help='tên file kết quả; đổi tên khi thử tham số khác')
    ap.add_argument('--strength', type=float, default=1.,
        help='độ mạnh: 0.7 dịu hơn, 1.3 gắt hơn')
    ap.add_argument('--ft', type=float, default=0,
        help='đích làm nét (chu kỳ/px); 0 = tự chọn theo dữ liệu, hạ xuống 0.5 khi còn hạt')
    ap.add_argument('--ring', type=float, default=1.,
        help='xóa vòng mờ quanh hố sáng nhỏ ở vùng phẳng: 0 = tắt, 1.5 = mạnh hơn nhưng dễ làm mờ lây gờ thật sát hố')
    ap.add_argument('--lens', default='lens',
        help='bản đồ nhòe của ống kính do lens.py đo; "0" = không dùng')
    ap.add_argument('--f0', type=float, default=0,
        help='độ mờ của stack (chu kỳ/px); 0 = tự đo')
    a = ap.parse_args()
    a.strength *= 1.25  # bù phần chi tiết mất do nén biên độ và lọc nhiễu; chọn trên 20 cảnh có đáp án: giống đáp án nhất mà nhiễu chưa tăng rõ
    T0 = time.time()
    sc = ml.Scene(a.work)
    W = sc.work
    lb = sc.limb()
    tl = Tiles(sc.S, sc.R)
    z = np.load(W.path(a.inp + '.npz'))
    A, B = z['A'], z['B']
    D = lb.dist(z['e'])
    lit = lb.tab(lb.AW)
    tl.day = (sc.sun_alt() > -2).astype(np.float32)
    tl.cover = z['cover'] if 'cover' in z.files else None
    ga, gb = to_gamma(A, B)
    ra, rb = ml.to_c(A), ml.to_c(B)
    r0 = ml.to_c((A + B) / 2)
    p = W.path(a.lens + '.npz')
    if a.lens != '0' and os.path.exists(p):
        zl = np.load(p)
        if str(zl['src']) != a.inp:
            print('CHÚ Ý: %s.npz đo trên %s.npz chứ không phải %s.npz; chạy lại lens.py --in %s cho khớp.' % (a.lens, zl['src'], a.inp, a.inp))
        if not zl['use']:
            print('Bỏ qua bước gỡ nhòe của ống kính: lens.py báo chưa đo được (Mặt Trăng đứng yên trong khung hoặc quá ít dữ liệu)')
        else:
            ga, gb = unsmear(tl, ga, gb, D, zl)
        ra, rb = np.maximum(ga, 0) * UNIT, np.maximum(gb, 0) * UNIT
        r0 = np.maximum(ga + gb, 0) * UNIT / 2
    E = measure(tl, ga, gb, D)
    f, I = E['f'], E['inner']
    M, snr = np.median(E['M'][I], 0), np.median(E['snr'][I], 0)
    print('Phổ địa hình so với phổ tự nhiên của Mặt Trăng: lệch %.2f bậc' % E['beta'])
    print('tần số  ', f[3::2])
    print('MTF đo  ', M[3::2])
    print('SNR     ', np.sqrt(snr)[3::2])
    k = (M > .15) & (M < .9) & (f > .08)
    k &= np.minimum.accumulate(np.sqrt(snr) > 1.5)  # từ chỗ nhiễu lấn át trở đi thì "MTF đo" chỉ là nhiễu, lại còn tăng lên
    if k.sum() < 2 and not a.f0:
        print('CHÚ Ý: không đo được độ mờ của stack (quá ít chi tiết hoặc quá nhiều nhiễu), tạm lấy f0 = 0,25. Nhìn ảnh ra, nếu gắt thì chạy lại với --strength 0.6')
    f0 = a.f0 or (float(np.clip(np.sqrt((f[k] ** 4).sum() / (-np.log(M[k]) * f[k] ** 2).sum()), .1, .5)) if k.sum() > 1 else .25)
    k = np.nonzero(np.sqrt(snr) < 2.5)[0]
    # 0,9 lần tần số cuối còn tín hiệu: đáp ứng thoải dần về 0 trước chỗ bị cắt nên ít gợn quanh cạnh mạnh hơn hẳn mà không mờ đi
    ft = a.ft or float(np.clip(.9 * (f[k[0]] if len(k) else f[-1]), 1.2 * f0, .65))
    rho = float(np.clip(.26 / f0, .6, 3))
    extra = max(0, int(round(np.log2(rho))))
    # chỗ nắng cao không có bóng, chi tiết chỉ chênh vài mức sáng nên bị nén nhiều hơn: so với đáp án thiếu 15%, bù lại ở đây
    st = (a.strength * (1 + .5 * smooth(sc.sun_alt(), 12, 35))).astype(np.float32)
    e0 = [v * st for v in [2.5] * extra + [2.5, 3.5, 5, 6]]
    print('Độ mờ của stack: f0 = %.3f (PSF rộng %.1f px video) | đích sau làm nét: ft = %.2f | hệ số cỡ hạt %.2f' % (f0,
        .53 / f0, ft, rho))
    if ft < .4:
        print('CHÚ Ý: chi tiết thật chỉ tới %.2f chu kỳ/px (hai đêm mẫu là 0,56 và 0,45): seeing kém, lệch nét hoặc ít frame. Đừng tăng --strength để bù.' % ft)
    T, H = response(E, f0, 2., 3.)
    H[~E['act']] = T
    ua, ub = [q * UNIT for q in tl.filt([ga, gb], f, H)]
    T, H = response(E, ft, 3., 22.)
    H[:, f < .05] = 1
    H[~E['act']] = 1
    sa, sb = [q * UNIT for q in tl.filt([ga, gb], f, H)]
    h = np.median(H[I], 0)
    # trọng tâm của dải tần được khuếch đại mạnh: gợn quanh điểm sáng có chu kỳ khoảng 1/fr, check.py cần để đo
    u = np.where(f > f0, np.maximum(h - 1, 0) ** 2, 0) + 1e-9 * (f > f0)
    fr = float((f * u).sum() / u.sum())
    print('Độ lợi trung vị', h[3::2])
    S, flat = denoise(sa, sb, float(np.clip(.48 / fr, .6, 3)), a.ring)
    if flat is not None:
        print('Xóa vòng giả quanh hố nhỏ: đang làm trên %.0f%% mặt đĩa (vùng phẳng)' % (100 * flat[D < -40].mean()))
    y = final(r0, (ua + ub) / 2, S, D, lit, e0, st, rho)
    n = (final(ra, ua, sa, D, lit, e0, st, rho) - final(rb, ub, sb, D, lit, e0, st, rho)) / 2
    np.savez(W.path(a.out + '.npz'), y=y, noise=n, e=z['e'], raw=z['raw'], fr=fr, base=r0, **({} if tl.cover is None else {'cover': tl.cover}))
    m = (D < -40) & (tl.cover is None or tl.cover > .98) & (ml.to_c((A + B) / 2) > 40)
    print('Nhiễu còn lại %.2f / 255 trên đĩa (đo từ hai nửa độc lập, chưa tính khử nhiễu) | đã ghi %s.npz | %.0f giây' % (n[m].std() * 1.05,
        a.out, time.time() - T0))
