"""Bước 4. Stack: mỗi vùng của đĩa tự chọn những giây nét nhất của riêng nó trong toàn bộ clip.
  python stack.py --work W [--limit N] [--clips ID,ID] [--out stack]

- Cửa sổ (1 đoạn giữa hai keyframe) được chia theo hạng độ nét thành vài nhóm; mỗi nhóm là một ảnh drizzle 2x riêng.
  Các nhóm được trộn theo từng tần số ở bước merge: chi tiết mịn lấy từ nhóm nét, vùng tần số thấp lấy từ nhiều frame.
- Cửa sổ chẵn vào nửa A, cửa sổ lẻ vào nửa B. Hai nửa độc lập nên hiệu A-B chính là nhiễu đo được, dùng cho mọi bước sau.
- Mỗi frame được căn lại: dịch + affine ở 1/2 độ phân giải, rồi dịch cục bộ ở độ phân giải đầy đủ (bù nhiễu động khí quyển).
Đây là bước nặng nhất, nên chạy nền. --limit N chỉ lấy N cửa sổ rải đều, để thử nhanh."""
import argparse, os, time
from concurrent.futures import as_completed
import numpy as np, cv2
import moonlib as ml
from moonlib import H, K, G


def bin_edges(n):
    """Mép các nhóm theo hạng độ nét (0 = nét nhất). Nhóm đầu cần chừng 12 cửa sổ để cả hai nửa A/B đều có dữ liệu."""
    e = [min(max(.03, 12 / n), 1.)]
    while e[-1] * 2 < .55:
        e.append(e[-1] * 2)
    if .4 < e[-1] < .5:
        e[-1] = .5
    return [0.] + e


class Sub:
    """Lucas-Kanade trên một ô con b = (y0, y1, x0, x1) của lưới nút, để không tính ở nơi cửa sổ này không được dùng"""

    def __init__(s, L, ref, b):
        y0, y1, x0, x1 = b
        h = H // L.k
        p, n = np.s_[y0 * h:y1 * h, x0 * h:x1 * h], np.s_[y0:y1, x0:x1]
        s.a, s.gx, s.gy, s.ok = [np.ascontiguousarray(v[p]) for v in (L.a, L.gx, L.gy, L.ok)]
        s.xy, s.aa, s.w = L.xy[n], L.aa[n], ref.w[n]
        reg = 1e-7 + .02 * (L.xx[n] + L.yy[n])
        s.rx, s.ry = L.xx[n] + reg, L.yy[n] + reg
        s.det = s.rx * s.ry - s.xy ** 2
        s.k, s.q, s.sh = L.k, L.q, (y1 - y0, x1 - x0)
        s.m, s.sz = (s.sh[1] * H // K, s.sh[0] * H // K), (s.sh[1] * h, s.sh[0] * h)
        S = ref.g.S
        s.A = np.stack([np.ones(s.sh), ref.g.GX[n] / S - .5, ref.g.GY[n] / S - .5], -1).reshape(-1, 3)

    def local(s, a):
        t = cv2.GaussianBlur(cv2.resize(a, s.m, interpolation=cv2.INTER_AREA), (0, 0), 3., borderType=ml.REPL)
        return cv2.resize(t, (s.sh[1], s.sh[0]), interpolation=cv2.INTER_LINEAR)

    def lk(s, F):
        s.low = low = cv2.GaussianBlur(cv2.resize(F, s.m, interpolation=cv2.INTER_AREA), (0, 0), 1.5)
        n = F / np.maximum(cv2.resize(low, s.sz, interpolation=cv2.INTER_LINEAR), 8)
        n *= s.ok
        a = cv2.subtract(G(n, s.q[0]), G(n, s.q[1]))
        gain = np.clip(s.local(cv2.multiply(a, s.a)) / (s.aa + 1e-9), .3, 3)
        e = cv2.subtract(a, cv2.multiply(cv2.resize(gain.astype(np.float32), s.sz, interpolation=cv2.INTER_LINEAR),
            s.a))
        bx, by = s.local(cv2.multiply(s.gx, e)), s.local(cv2.multiply(s.gy, e))
        d = -np.stack([(s.ry * bx - s.xy * by) / s.det / gain, (s.rx * by - s.xy * bx) / s.det / gain], -1) * s.k
        var = s.local(cv2.multiply(e, e)) / (ml.NEFF * np.minimum(s.rx, s.ry) + 1e-12) * s.k ** 2
        return np.clip(d, -4, 4), var, gain

    def affine(s, d, w):
        """khớp affine bền vững; phần co giãn bị phạt nhẹ để ô nhỏ không sinh méo"""
        A, dd = s.A, d.reshape(-1, 2)
        w = (w * (s.w > .5)).ravel() + 1e-9
        ww = w
        for _ in range(3):
            Aw = A * ww[:, None]
            c = np.linalg.solve(Aw.T @ A + np.diag([1e-6, 2., 2.]) * ww.sum() * 1e-2, Aw.T @ dd)
            r = np.hypot(*(dd - A @ c).T)
            s0 = max(np.median(r), .05)
            ww = w / (1 + (r / (2.5 * s0)) ** 2)
        return (A @ c).reshape(d.shape)


def box(msk, N, pad=3, least=8):
    """hình chữ nhật nút bao vùng msk, nới pad nút và rộng ít nhất least nút"""
    out = []
    for v in np.nonzero(msk):
        a, b = max(v.min() - pad, 0), min(v.max() + pad + 1, N)
        if b - a < least:
            a = min(a, N - least)
            b = a + least
        out += [int(a), int(b)]
    return tuple(out)


def job(a):
    rows, out, cfg = a
    sc = ml.scene()
    ref = sc.ref('ref.npy')
    N, M = sc.N, (2 * sc.S) ** 2
    edge, sub, dmax = cfg['edge'], cfg['sub'], cfg['dmax']
    nb = len(edge) - 1
    z = np.load(sc.work.path('rank.npz'))
    r, Q, clip, idx, on = z['r'][rows], z['Q'][rows], z['clip'][rows], z['idx'][rows], z['on']
    B = np.where((Q > 0) & on[None] & (r < edge[-1]), np.digitize(r, edge) - 1, -1)
    keys = np.load(sc.work.path('keys.npz'))
    cache = {}
    acc = {b: np.zeros(M + 1, np.complex64) for b in range(nb)}
    log = []
    for j in range(len(rows)):
        c, i, bn = str(clip[j]), int(idx[j]), B[j]
        if (bn >= 0).sum() < 4:
            continue
        if c not in cache:
            cache = {c: [keys[f'{c}|{k}'] for k in ('t', 'nm', 'q')]}
        t, NM, q = cache[c]
        n0 = NM[i].astype(float)
        end = ml.run_end(sc.clip[c], t[i])
        good = i + 1 < len(t) and t[i + 1] <= end + 2e-3 and sc.frame_q(q[i + 1], NM[i + 1], sc.mask_nodes(ref)) > .35
        if good:
            vel = (NM[i + 1] - n0) / (t[i + 1] - t[i])
        elif i and ml.run_end(sc.clip[c], t[i - 1]) == end:
            vel = (n0 - NM[i - 1]) / (t[i] - t[i - 1])
        else:
            vel = 0 * n0
        gap = ml.window(sc.clip[c])
        t_end = t[i + 1] if i + 1 < len(t) else t[i] + gap
        t_end = min(min(t_end, t[i] + 1.5 * gap) - .3 / sc.clip[c]['fps'], end + 2e-3)
        step = max(1, int(round(sc.clip[c]['fps'] / 30)))
        gy, gx = np.gradient(n0, H, axis=(0, 1))
        geo, gains, devs, off = {}, {0: [], 1: []}, {0: [], 1: []}, np.zeros(2)
        for k in (0, 1):  # k=0: frame phục vụ mọi nhóm; k=1: chỉ các nhóm nét
            use = [b for b in range(nb) if k == 0 or sub[b] == 1]
            msk = np.isin(bn, use)
            if msk.sum() < 4:
                geo[k] = None
                continue
            b = box(msk, N)
            n = np.s_[b[0]:b[1], b[2]:b[3]]
            W = {u: (bn[n] == u) * 1. for u in use if (bn[n] == u).any()}
            geo[k] = b, n, Sub(ref.L2, ref, b), Sub(ref.L1, ref, b), W
        for f, (tt, Y, U, V) in enumerate(ml.frames(sc.clip[c]['path'], t[i], t_end)):
            if f % step:
                continue
            k = 0 if (f // step) % 3 == 0 or max(sub) == 1 else 1
            if geo[k] is None:
                continue
            b, n, s2, s1, W = geo[k]
            Jx, Jy = gx[n], gy[n]
            nm = n0 + vel * (tt - t[i])
            # gió hay tay chạm vào kính làm cả đĩa giật vài px tới vài chục px giữa hai frame, quá tầm bắt của Lucas-Kanade
            Y4 = cv2.resize(Y, (sc.fw // 4, sc.fh // 4), interpolation=cv2.INTER_AREA)
            see = lambda o: cv2.LUT(cv2.remap(Y4, (sc.grid.dense(nm + gx * o[0] + gy * o[1], sc.S // 4) + .5) * .25 - .5, None, cv2.INTER_LINEAR,
                borderMode=ml.CONST), sc.CANON)
            F4 = see(off)
            v = ref.jump(F4)
            # dưới 2,5 px thì Lucas-Kanade bên dưới tự bắt được, mà chính xác hơn
            if np.hypot(*v) > 2.5 and ref.agree(see(off + v)) > ref.agree(F4):
                off = off + v
            nm = (nm + gx * off[0] + gy * off[1])[n]
            roi, cur = sc.roi(Y, nm)  # cắt ở chỗ đã dời: cú giật có khi xa hơn lề của ô ảnh
            if min(roi.shape) < 64:
                continue
            o = nm - cur  # gốc của ô ảnh trong frame
            roi = np.ascontiguousarray(roi)
            L8 = cv2.LUT(roi, sc.CANON)
            msk = sum(W.values()) + 1e-3
            he, we = L8.shape[0] // 2 * 2, L8.shape[1] // 2 * 2  # chẵn, nếu không tỷ lệ 1/2 bị lệch
            h2 = cv2.resize(L8[:he, :we], (we // 2, he // 2), interpolation=cv2.INTER_AREA)
            m2 = (cv2.resize(cur.astype(np.float32), s2.sz, interpolation=cv2.INTER_LINEAR) + .5) * .5 - .5
            d, var, g = s2.lk(cv2.remap(h2, m2, None, cv2.INTER_LINEAR, borderMode=ml.CONST))
            aff = s2.affine(d, msk)
            cur = cur + Jx * aff[..., :1] + Jy * aff[..., 1:]
            v = np.average(aff.reshape(-1, 2), axis=0, weights=msk.ravel())
            if np.hypot(*v) < 3:
                off = off + v  # frame sau xuất phát từ vị trí frame này
            m1 = cv2.resize(cur.astype(np.float32), s1.sz, interpolation=cv2.INTER_LINEAR)
            d, var, g = s1.lk(cv2.remap(L8, m1, None, cv2.INTER_CUBIC, borderMode=ml.CONST))
            sw = msk * (s1.w > .5) + 1e-6
            gs = float((g * sw).sum() / sw.sum())
            dv = float((np.hypot(d[..., 0], d[..., 1]) * sw).sum() / sw.sum())
            gains[k].append(gs)
            devs[k].append(dv)
            # loại frame mờ đột ngột hoặc căn hỏng. Khí quyển động mạnh thì frame nào cũng lệch nhiều mà vẫn dùng được, nên ngưỡng nới theo
            # mức chung của cửa sổ, tới một trần mà quá đó thì chắc chắn là căn hỏng
            lost = dv > min(max(dmax, 1.8 * np.median(devs[k])), 2.2 * dmax)
            ok = gs >= .9 * np.median(gains[k]) and not lost
            log.append((rows[j], f, gs, dv, 1 if ok else -1 if lost else 0))
            if not ok:
                continue
            dd = ml.wiener(d, var)
            cur = cur + Jx * dd[..., :1] + Jy * dd[..., 1:]
            vg = sc.vign(cur + o, c, tt, n)
            if sc.AE:
                # Máy tự đổi phơi sáng hoặc mây mỏng: đưa frame về đúng độ sáng của ảnh mốc. Giá trị nội suy giữa hai keyframe không theo kịp cú nhảy sáng
                lr = ref.lw[n]
                p = (msk > .05) & (lr > 30) & sc.inside(cur + o, 8)
                if p.sum() >= 12:
                    e = 2.2 * np.log(np.maximum(s1.local(s1.low), 1) / np.maximum(lr, 1)) - np.log(vg)
                    md = np.median(e[p])
                    if c in sc.VF:  # mây che lệch từng phía: bù từng vùng
                        md = md + ml.fill(np.clip(e - md, -.7, .7), p, .2 * sc.R / H)
                    vg = vg * np.exp(md)
            ml.drizzle(acc, cv2.LUT(roi, sc.LIN), cur, b, 1 / vg, {u: w * vg ** .9 for u, w in W.items()}, sc.S)
    np.save(out, np.stack([acc[b][:M] for b in range(nb)]))
    return out, np.array(log).reshape(-1, 5)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--work', required=True,
        help='thư mục làm việc của đêm này (probe.py tạo ra)')
    ap.add_argument('--limit', type=int, default=0,
        help='chỉ stack chừng này cửa sổ (mỗi cửa sổ khoảng 1 giây) để thử nhanh')
    ap.add_argument('--clips', default='',
        help='chỉ dùng các clip này (id cách nhau bằng dấu phẩy), để tạo stack độc lập')
    ap.add_argument('--out', default='stack',
        help='tên bộ stack ghi trong thư mục làm việc')
    ap.add_argument('--workers', type=int, default=0,
        help='số tiến trình; 0 = tự chọn theo CPU và RAM trống')
    a = ap.parse_args()
    T = time.time()
    sc = ml.Scene(a.work)
    W = sc.work
    z = np.load(W.path('rank.npz'))
    I = np.arange(len(z['idx']))
    if a.clips:
        I = I[np.isin(z['clip'], a.clips.split(','))]
    if a.limit and a.limit < len(I):
        I = I[np.linspace(0, len(I) - 1, a.limit).astype(int)]
    edge = bin_edges(len(I)) if a.clips or a.limit else bin_edges(len(z['idx']))
    nb = len(edge) - 1
    cfg = dict(edge=edge, sub=[3 if e >= .11 and len(I) > 400 else 1 for e in edge[:-1]], dmax=max(.5,
        .8 * sc.R / 580))
    M = (2 * sc.S) ** 2
    gb = nb * M * 8 / 2 ** 30
    nw = ml.workers(gb * 2.2 + .5, a.workers)
    half = np.arange(len(I)) % 2  # xen kẽ trong số cửa sổ thật sự dùng: chia theo idx % 2 thì --limit dồn cả clip vào một nửa
    m = max(1, min(nw // 2 * 3, len(I) // 8))
    jobs = [(I[half == h][k::m], W.path(f'{a.out}_part{h}_{k}.npy'), cfg) for k in range(m) for h in (0, 1)]
    print('%d cửa sổ, %d nhóm (mép hạng %s), %d tiến trình, %d phần, mỗi phần %.2f GB trên đĩa' % (len(I), nb,
        ' '.join('%.3g' % e for e in edge), nw, len(jobs), gb), flush=True)
    tot = [np.zeros((nb, M), np.complex64) for _ in (0, 1)]
    log = []
    with ml.pool(a.work, nw) as ex:
        for n, f in enumerate(as_completed([ex.submit(job, j) for j in jobs])):
            o, s = f.result()
            tot[int(o.split('_part')[-1][0])] += np.load(o, mmap_mode='r')
            os.remove(o)
            log.append(s)
            print('phần %d/%d xong, %.0f giây' % (n + 1, len(jobs), time.time() - T), flush=True)
    for h in (0, 1):
        np.save(W.path(f'{a.out}_{"AB"[h]}.npy'), tot[h].reshape(nb, 2 * sc.S, 2 * sc.S))
    log = np.concatenate(log)
    np.save(W.path(a.out + '_log.npy'), log)
    ok, lost, dim = [log[:, 4] == v for v in (1, -1, 0)]
    print('Dùng %d lượt frame, loại %.1f%% vì mờ hơn hẳn các frame liền kề và %.1f%% vì căn không khớp | lệch cục bộ trung bình trước khi bù: '
        '%.2f px | %.0f giây' % (ok.sum(), 100 * dim.mean(), 100 * lost.mean(), log[ok, 3].mean() if ok.any() else 0, time.time() - T))
    if lost.mean() > .1:
        print('XEM LẠI: hơn 10% frame căn không khớp. Kiểm tra calibrate.png và bảng clip ở bước calibrate; clip rung lắc nặng thì bỏ bớt.')
    if dim.mean() > .3:
        print('Khí quyển đổi nhanh từng khung hình nên phần loại vì mờ cao; bình thường, không phải lỗi.')
