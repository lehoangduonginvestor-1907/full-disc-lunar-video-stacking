"""Ô tần số dùng chung cho merge, sharpen, check: ảnh 2x được chia thành các ô 384 px chồng nhau một nửa,
vì độ nhòe, nhiễu và SNR thay đổi theo vị trí trên đĩa nên mọi bộ lọc đều phải đo và áp dụng riêng từng vùng."""
import numpy as np, cv2


class Bands:
    """gom phổ 2 chiều thành các dải tần số (chu kỳ / px video)"""

    def __init__(s, FR, edges):
        lab = np.digitize(FR, edges) - 1
        lab[(lab < 0) | (lab >= len(edges) - 1)] = -1
        s.m = lab.ravel() >= 0
        s.lab, s.k = lab.ravel()[s.m], len(edges) - 1
        s.n = np.maximum(np.bincount(s.lab, None, s.k), 1)
        s.f = np.bincount(s.lab, FR.ravel()[s.m], s.k) / s.n  # tần số trung bình của mỗi dải

    def __call__(s, P):
        return np.bincount(s.lab, P.ravel()[s.m], s.k) / s.n


class Sectors(Bands):
    """như Bands, nhưng mỗi dải còn chia theo hướng sóng thành nd cung (0-180 độ) -> mảng (dải, cung)"""

    def __init__(s, FR, AN, edges, nd=6):
        r = np.digitize(FR, edges) - 1
        r[(r < 0) | (r >= len(edges) - 1)] = -1
        d = (AN / np.pi * nd).astype(int) % nd
        s.m = r.ravel() >= 0
        s.lab, s.k, s.nd = (r * nd + d).ravel()[s.m], (len(edges) - 1) * nd, nd
        s.n = np.maximum(np.bincount(s.lab, None, s.k), 1)
        s.f = (np.bincount(s.lab, FR.ravel()[s.m], s.k) / s.n).reshape(-1, nd)
        s.c, s.s = [(np.bincount(s.lab, g(2 * AN).ravel()[s.m], s.k) / s.n).reshape(-1, nd) for g in (np.cos, np.sin)]

    def __call__(s, P):
        return super().__call__(P).reshape(-1, s.nd)


COARSE = np.arange(0, .761, .04)
FINE = np.r_[.012, .02, .03, .04, .055, .07, .09, np.arange(.12, .761, .04)]


class Tiles:
    def __init__(s, S, R, n=384):
        s.SZ, s.R2, s.n, s.hop, s.p = 2 * S, 2 * R, n, n // 2, n // 2
        s.FR = np.hypot(np.fft.fftfreq(n)[:, None] * 2, np.fft.rfftfreq(n)[None] * 2)  # lưới 2x nên nhân 2
        s.AN = np.arctan2(np.fft.fftfreq(n)[:, None], np.fft.rfftfreq(n)[None]) % np.pi  # hướng sóng, 0-180 độ
        h = np.hanning(n + 1)[:-1]
        s.WE = np.outer(h, h).astype(np.float32)
        s.WS = np.sqrt(s.WE)
        s.nt = int(np.ceil((s.SZ + 2 * s.p - n) / s.hop)) + 1
        s.after = (s.nt - 1) * s.hop + n - s.SZ - s.p
        s.T = [(y, x) for y in range(s.nt) for x in range(s.nt)]
        s.c = np.array(s.T) * s.hop - s.p + n / 2  # tâm ô (y, x) trên ảnh 2x
        s.rc = np.hypot(*(s.c - s.SZ / 2).T)
        s.act = s.rc < s.R2 + .6 * n
        s.coarse, s.fine = Bands(s.FR, COARSE), Bands(s.FR, FINE)

    def pad(s, a):
        return cv2.copyMakeBorder(a, s.p, s.after, s.p, s.after, cv2.BORDER_REFLECT_101)

    def at(s, i):
        y, x = s.T[i]
        return np.s_[y * s.hop:y * s.hop + s.n, x * s.hop:x * s.hop + s.n]

    def smooth(s, a, q=.8):
        """làm mượt đại lượng theo ô (len(T), ...) qua các ô lân cận"""
        b = a.reshape(s.nt, s.nt, -1).astype(np.float32)
        return np.stack([cv2.GaussianBlur(b[..., k], (0, 0), q,
            borderType=cv2.BORDER_CONSTANT) for k in range(b.shape[-1])], -1).reshape(a.shape)

    def apply(s, imgs, fn):
        """cửa sổ căn-Hann hai đầu, cộng chồng. fn(i, [F]) -> [F]"""
        P = [s.pad(a) for a in imgs]
        out = None
        for i in np.nonzero(s.act)[0]:
            p = s.at(i)
            Q = fn(i, [np.fft.rfft2(a[p] * s.WS) for a in P])
            if out is None:
                out = [np.zeros_like(P[0]) for _ in Q]
            for o, q in zip(out, Q):
                o[p] += (np.fft.irfft2(q, (s.n, s.n)) * s.WS).astype(np.float32)
        return [o[s.p:s.p + s.SZ, s.p:s.p + s.SZ] for o in out]

    def filt(s, imgs, f, H, cut=.76):
        """nhân mỗi ô với đáp ứng H[i] cho tại các tần số f (tần số 0 luôn giữ nguyên). H[i] có thể thêm chiều thứ hai: hướng sóng 0-180 độ"""
        if H.ndim == 3:
            g, nd = np.r_[0, f], H.shape[2]
            j = np.clip(np.searchsorted(g, s.FR, 'right') - 1, 0, len(g) - 2)
            u = np.clip((s.FR - g[j]) / (g[j + 1] - g[j]), 0, 1).astype(np.float32)
            v = s.AN / np.pi * nd - .5
            d = np.floor(v).astype(int)
            v = (v - d).astype(np.float32)
            d, e = d % nd, (d + 1) % nd

            def fd(i, F):
                t = np.concatenate([np.ones((1, nd)), H[i]]).astype(np.float32)
                h = (1 - u) * ((1 - v) * t[j, d] + v * t[j, e]) + u * ((1 - v) * t[j + 1, d] + v * t[j + 1, e])
                h[s.FR > cut] = 0
                return [q * h for q in F]

            return s.apply(imgs, fd)

        def fn(i, F):
            h = np.interp(s.FR, np.r_[0, f], np.r_[1., H[i]]).astype(np.float32)
            h[s.FR > cut] = 0
            return [q * h for q in F]

        return s.apply(imgs, fn)
