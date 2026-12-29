"""Bước 1. Khám nhanh các clip: có Mặt Trăng không, cỡ đĩa, cháy sáng, độ nét; chọn nhóm clip stack chung được; chấm cách quay.
  python probe.py <thư mục hoặc các file video> --work <thư mục làm việc>
Clip chỉ tốt một phần (Mặt Trăng trôi khỏi khung, máy tự tăng sáng tới cháy, phim đã dựng có chữ và ảnh chèn) thì chỉ dùng các đoạn tốt.
Ghi project.json và probe.png (mỗi clip 3 khung hình). Không đồng ý với lựa chọn thì sửa tay "use" (dùng hay không) và "spans" (các đoạn dùng, tính
bằng giây; null = cả clip) trong project.json."""
import argparse, glob, os, re, time
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
import moonlib as ml  # trước numpy, để thiếu thư viện nào thì nó báo rõ
import numpy as np, cv2

def files(src):
    """file video trong các thư mục (không đi vào thư mục con) hoặc chính các file được chỉ tên"""
    o = []
    for s in src:
        o += sorted(os.path.join(s, f) for f in os.listdir(s) if f.lower().endswith(ml.VIDEO) and not f.startswith('.')) if os.path.isdir(s) else sorted(glob.glob(s)) or [s]
    return list(dict.fromkeys(os.path.abspath(p) for p in o))

HOT, AWAY, SIZE, MORE = 'cháy sáng', 'không thấy đĩa Mặt Trăng', 'cỡ đĩa khác hẳn', 'có hình khác nằm ngoài đĩa'

def judge(s, h):
    """s: các khung đã xem của một clip, h: chiều cao khung -> (với từng khung: '' nếu dùng được, không thì lý do; cỡ đĩa chung; lý do bỏ cả clip)"""
    D = [r['disc'] if r['disc'] and r['disc']['edge'] >= .6 else None for r in s]
    n = sum(d is not None for d in D)
    # lượt xem đầu chỉ có 7 khung; lượt xem dày thì clip tốt có một đoạn ngắn cũng giữ lại đoạn ấy
    if n < max(min(2, len(s)), (.2 if len(s) < 8 else .08) * len(s)):
        close = any(r['disc'] and r['disc']['edge'] == 0 for r in s)
        return [], None, 'không thấy đĩa Mặt Trăng rõ (cận cảnh chỉ thấy một cung rìa ngắn, nền quá sáng, hoặc không phải Mặt Trăng)' if close else 'không thấy đĩa Mặt Trăng rõ'
    R = np.array([d['R'] if d else np.nan for d in D])
    near = abs(R[:, None] / R - 1) < .08
    R0 = float(np.median(R[near[near.sum(1).argmax()]]))
    same = abs(R / R0 - 1) < .08
    if same.sum() < .6 * n:
        return [], None, 'cỡ đĩa đo được cứ thay đổi: Mặt Trăng to hơn vòng nhìn của thị kính nên bị cắt, đang phóng to thu nhỏ, hoặc không phải Mặt Trăng'
    # ống kính méo thì đĩa ra gần mép khung nhỏ đi hay to lên tới hơn 10%; vẫn khớp được, khác hơn nữa mới là đang phóng to thu nhỏ
    fit = abs(R / R0 - 1) < .16
    top = np.median([r['top'] for r, q in zip(s, same) if q])
    lim = 1. if np.median([r['hot'] for r, q in zip(s, same) if q]) <= .5 else .5
    # đĩa lớn hơn khung: khung chỉ thấy phần giữa đĩa thì không có rìa, thấy một cung rìa ngắn thì đo cỡ đĩa sai nhiều; cả hai đều vẫn dùng được.
    # Đĩa nhỏ hơn khung mà đang bị mép khung cắt cũng vậy
    big = 2 * R0 > .97 * h
    cut = [r['top'] > .4 * top and (big if d is None else (big or not d['full']) and .6 < d['R'] / R0 < 1.6) for r, d in zip(s, D)]
    # so với mức thường của chính clip: đèn đường, chữ in của máy nằm suốt trong khung thì không phải hình chèn, đừng bỏ cả clip vì chúng
    more = .15 + np.median([r['out'] for r, q in zip(s, same) if q])
    return [HOT if r['hot'] > lim else '' if big and c else MORE if q and r['out'] > more else '' if q or c else SIZE if d else AWAY
        for r, d, q, c in zip(s, D, fit, cut)], R0, ''

def good_spans(s, why, dur):
    """gộp các khung tốt liền nhau thành đoạn [từ, tới]; đoạn chạm khung đầu hoặc khung cuối đã xem thì lấy tới đầu, tới cuối file"""
    o = []
    for i, r in enumerate(s):
        if not why[i]:
            if i and not why[i - 1]:
                o[-1][1] = r['t']
            else:
                o.append([r['t'] if i else 0., r['t']])
    if o and not why[-1]:
        o[-1][1] = dur
    return [[round(v, 3) for v in q] for q in o if q[1] - q[0] > 1]

def grade(U, D, main):
    """chấm cách quay -> [(mức 0 tốt / 1 tạm / 2 thiếu, mục, số đo, lời khuyên)]. Ngưỡng lấy từ các phép thử ghi trong references/cach-quay.md"""
    O = []

    def add(k, name, text, tip=''):
        O.append((int(k), name, text, tip if k else ''))

    low = lambda v, good, ok: 0 if v >= good else 1 if v >= ok else 2
    sec = sum(ml.secs(c) for c in U)
    add(low(sec, 480, 90), 'thời lượng', '%.0f giây = %.1f phút dùng được' % (sec, sec / 60),
        'nên gom ít nhất 8 phút; dưới 2 phút thì ảnh mềm và hạt hơn rõ')
    add(low(len(U), 3, 1), 'số clip', '%d clip' % len(U),
        'nên từ 3 clip, mỗi clip để Mặt Trăng đi qua chỗ khác trong khung; ít hơn thì sáng tối giữa hai đầu đĩa có thể lệch nhẹ')
    long = sum(ml.secs(c) >= 40 for c in U)
    add(long < 4, 'cho bản mineral', '%d clip, %d clip dài từ 40 giây' % (len(U), long),
        'muốn làm mineral thì cần từ 5 clip dài 1-3 phút, trong lúc quay để Mặt Trăng trôi ngang khung; ảnh màu tự nhiên và đơn sắc thì không cần')
    add(low(D, 1000, 550), 'cỡ đĩa', '%.0f px, %.0f%% chiều cao khung %dx%d' % (D, 100 * D / main[1], *main),
        'quay 4K và phóng to bằng quang học để đĩa chiếm 60-85% chiều cao khung')
    if D / main[1] > .97:
        add(1, 'đĩa so với khung', 'gần bằng hoặc lớn hơn khung', 'các clip gộp lại phủ kín đĩa thì vẫn ghép được cả đĩa; chỗ không clip nào quay tới sẽ để đen')
    top = 219 if U[0]['black'] else 255
    lev, hot = np.median([c['level'] for c in U]) / top, max(c['hot'] for c in U)
    add(low(lev, .6, .4), 'phơi sáng', 'chỗ sáng nhất ở %.0f%% thang đo' % (100 * lev), 'tăng sáng cho chỗ sáng nhất lên khoảng 60-90%')
    if hot > .1:
        add(2, 'cháy sáng', 'nhiều nhất %.2f%% đĩa' % hot, 'giảm EV hoặc ISO, phần đã cháy không cứu được')
    cut = [c for c in U if c.get('spans')]
    if cut:
        lost = {k: sum(c['lost'].get(k, 0) for c in cut) for k in (HOT, AWAY, SIZE, MORE)}
        add(1, 'đoạn phải bỏ', '%d clip chỉ dùng được một phần: %s' % (len(cut), ', '.join('%s %.0f giây' % (k, v) for k, v in lost.items() if v)),
            '; '.join(t for k, t in ((HOT, 'khóa phơi sáng trước khi quay (giữ ngón tay trên Mặt Trăng tới khi máy báo đã khóa) và giảm EV'),
                (AWAY, 'chỉnh kính đưa Mặt Trăng về giữa khung trước khi nó trôi ra ngoài'), (SIZE, 'đừng phóng to thu nhỏ trong lúc quay'),
                (MORE, 'phim đã dựng, có chữ hay ảnh chèn, thì dùng file gốc; đèn hay vật sáng lọt vào khung thì che đi')) if lost[k]))
    fps = float(np.median([c['fps'] for c in U]))
    add(fps < 23, 'tốc độ khung', '%.0f khung hình/giây' % fps, 'nên quay 30 khung/giây trở lên')
    hdr = [c for c in U if c['trc'] in (16, 18)]
    if hdr:
        pq = any(c['trc'] == 16 for c in hdr)
        add(1, 'video HDR', '%d clip %s' % (len(hdr), 'PQ' if pq else 'HLG'), 'công cụ tự đổi được, nhưng mới thử bằng clip giả lập%s; lần sau tắt HDR' % (
            ', và kiểu PQ nén mất chi tiết mịn nhiều hơn' if pq else ''))
    if any((c['gop'] or 99) > ml.SPARSE for c in U):
        add(1, 'keyframe', 'quá thưa ở %d clip' % sum((c['gop'] or 99) > ml.SPARSE for c in U),
            'thường là file xuất lại từ phần mềm hay đã gửi qua ứng dụng nhắn tin; vẫn chạy được nhưng chậm hơn và nén nặng hơn, tìm file gốc nếu còn')
    utc = sorted(c['utc'] for c in U if c['utc'])
    if len(utc) < len(U):
        add(1, 'giờ quay', '%d clip không có giờ quay trong file' % (len(U) - len(utc)),
            'thường là file đã gửi qua ứng dụng nhắn tin hoặc xuất lại từ phần mềm, chất lượng kém hơn file gốc; lấy file gốc bằng dây cáp')
    elif len(utc) > 1:
        m = (datetime.fromisoformat(utc[-1]) - datetime.fromisoformat(utc[0])).total_seconds() / 60 + U[-1]['dur'] / 60
        add(0 if m < 90 else 1 if m < 240 else 2, 'độ dài buổi quay', '%.0f phút từ clip đầu tới clip cuối' % m,
            'bóng ở ranh giới sáng tối đổi dần theo giờ; chỉ dùng các clip trong khoảng 1 tiếng rưỡi, hoặc làm hai ảnh riêng')
    return O

def job(a):
    path, t, wide, raw, lut = a
    cv2.setNumThreads(1)
    for t1, Y, U, V in ml.frames(path, t, t + 12, key=True, lut=lut):
        lo = float(np.percentile(Y[::8, ::8], 1))
        b = 16 if lut is not None or raw > 8 or lo >= 12 and not wide else 0
        d = ml.find_disc(Y, b, lut is not None)
        th = cv2.resize(Y, (384, round(384 * Y.shape[0] / Y.shape[1])), interpolation=cv2.INTER_AREA)
        r = dict(t=t1, black=b, disc=d, thumb=th, sky=ml.sky_level(Y, b, d), top=float(np.percentile(Y[::4, ::4], 97)) - b)
        if d:
            y0, y1, x0, x1 = [int(np.clip(v, 0, m)) for v, m in ((d['cy'] - d['R'], Y.shape[0]), (d['cy'] + d['R'],
                Y.shape[0]), (d['cx'] - d['R'], Y.shape[1]), (d['cx'] + d['R'], Y.shape[1]))]
            p = Y[y0:y1, x0:x1].astype(np.float32) - b
            yy, xx = np.mgrid[y0:y1, x0:x1]
            m = (np.hypot(xx - d['cx'], yy - d['cy']) < .92 * d['R'])
            m &= ml.blur(p, 6) > .3 * np.percentile(p[m], 95)
            q = ml.blur(p, 1.) - ml.blur(p, 2.2)
            r.update(sharp=float(q[m].std() / p[m].mean() * 100),
                hot=float((p[m] >= 219 - (0 if b else -31)).mean() * 100), level=float(np.percentile(p[m], 99.5)))
            v = cv2.resize(Y, None, fx=.25, fy=.25, interpolation=cv2.INTER_AREA).astype(np.float32) - b > .35 * r['level'] + max(r['sky'], 0)
            yy, xx = np.mgrid[:v.shape[0], :v.shape[1]]
            r['out'] = float((v & (np.hypot(xx - d['cx'] / 4, yy - d['cy'] / 4) > 1.06 * d['R'] / 4 + 2)).sum() / max(v.sum(), 1))
        else:
            v = Y[::4, ::4].astype(np.float32) - b
            r['hot'] = float((v[v > .3 * max(r['top'], 1)] >= 219 - (0 if b else -31)).mean() * 100) if r['top'] > 20 else 0.
        return path, r
    return path, None

if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('src', nargs='+',
        help='thư mục chứa clip, hoặc từng file clip')
    ap.add_argument('--work', required=True,
        help='thư mục làm việc của đêm này (probe.py tạo ra)')
    ap.add_argument('--utc',
        help='giờ quay theo UTC, ví dụ 2026-02-26T15:15, cho file không có sẵn giờ (SER, AVI, file đã qua ứng dụng nhắn tin) hoặc ghi sai giờ. '
        'Cần để tính pha và hướng Mặt Trăng, sai một giờ không sao')
    ap.add_argument('--log', action='store_true',
        help='clip quay kiểu Log (S-Log, C-Log, V-Log, N-Log, F-Log, Apple Log): hình xám bệt, chỗ tối nhất cũng xám')
    a = ap.parse_args()
    T = time.time()
    try:
        doc = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'SKILL.md'), encoding='utf-8').read(4000)
        v = re.search(r'version:\s*"?([\d.]+)', doc)
        if v and v.group(1) != ml.VERSION:
            print('CHÚ Ý: SKILL.md là bản %s nhưng scripts là bản %s. Hai bản skill đang bị trộn vào nhau, hãy cài lại cả thư mục.' % (v.group(1), ml.VERSION))
    except OSError:
        pass
    lack = [p for p in a.src if not os.path.exists(p) and not glob.glob(p)]
    if lack:
        raise SystemExit('Không có đường dẫn này: %s\nKiểm tra lại tên; có dấu cách thì đặt trong ngoặc kép.' % ' | '.join(lack))
    P = files(a.src)
    if not P:
        raise SystemExit('Không thấy file video nào. Đuôi file đọc được: ' + ' '.join(ml.VIDEO))
    I = {}
    for p in P:
        try:
            I[p] = ml.info(p)
        except Exception as e:
            print('BỎ QUA %s: không đọc được (%s)' % (os.path.basename(p), e))
    P = [p for p in P if p in I]
    if not P:
        raise SystemExit('Không file nào đọc được. Chép lại file gốc từ máy quay (file chép dở hoặc hỏng thì không cứu được ở đây).')
    if a.utc:
        for p in P:
            I[p]['utc'] = datetime.fromisoformat(a.utc).isoformat()[:19]
            I[p]['utc_user'] = True
    S = {p: [] for p in P}
    few = lambda d: [max(d * f - .5, 0) for f in (0, .1, .3, .5, .7, .9, 1)]
    with ProcessPoolExecutor(ml.workers(.4, 10), mp_context=ml.CTX) as ex:

        def scan(P, lut, when):
            for p in P:
                S[p] = []
            for p, r in ex.map(job, [(p, t, I[p]['wide'], I[p]['raw'], lut.get(p)) for p in P for t in when(p)]):
                if r and all(abs(r['t'] - q['t']) > 1e-3 for q in S[p]):
                    S[p].append(r)

        scan(P, {}, lambda p: few(I[p]['dur']))
        # nền trời không đen: trừ đi rồi tìm đĩa lại
        lut = {}
        for p in P:
            sky, top, b = [float(np.median([r[k] for r in S[p]] or [0])) for k in ('sky', 'top', 'black')]
            if sky >= 12 or a.log and S[p]:
                I[p].update(sky=max(sky, .5), sky_hi=top, sky_black=b, log=a.log)
                q = np.array([(r['t'], r['sky']) for r in S[p]])
                if len(q) > 3 and not a.log:
                    v = np.median(np.stack([np.r_[q[:1, 1], q[:-1, 1]], q[:, 1], np.r_[q[1:, 1], q[-1:, 1]]]), 0)  # bỏ số đo lẻ
                    if np.ptp(v) > 1.5 and v.min() > 3:
                        I[p]['sky_t'] = [q[:, 0].round(3).tolist(), v.round(2).tolist()]
                lut[p] = ml.Sky(b, I[p]['sky'], top, a.log, I[p].get('sky_t'))
        scan(lut, lut, lambda p: few(I[p]['dur']))
        # clip có khung tốt lẫn khung hỏng: xem dày cả clip để biết dùng được những đoạn nào
        seen = lambda p: any(r['disc'] and r['disc']['edge'] >= .6 for r in S[p])
        mixed = [p for p in P if I[p]['dur'] > 3 and seen(p) and (lambda w, _, e: e or any(w))(*judge(S[p], I[p]['h']))]
        step = lambda d: max(ml.KEY_GAP, d / 90)
        scan(mixed, lut, lambda p: np.arange(0, max(I[p]['dur'] - .5, .1), step(I[p]['dur'])))
    C = []
    for p in P:
        i, s = I[p], S[p]
        why, R0, bad = judge(s, i['h']) if s else ([], None, 'không đọc được hình')
        D = [r for r, w in zip(s, why or [''] * len(s)) if r['disc'] and not w] or [r for r in s if r['disc']]
        med = lambda k: float(np.median([r[k] for r in D])) if D else None
        n = name = os.path.splitext(os.path.basename(p))[0].replace(',', '_').replace('|', '_')
        while n in {c['id'] for c in C}:  # máy ảnh đánh số lại từ đầu ở mỗi thẻ nhớ nên hai clip khác thư mục có thể trùng tên
            n = '%s_%d' % (name, next(k for k in range(2, 9999) if '%s_%d' % (name, k) not in {c['id'] for c in C}))
        c = dict(id=n, path=p, **i, gop=ml.gop(p),
            R=float(np.median([r['disc']['R'] for r in D])) if D else None, sharp=med('sharp'), hot=med('hot'),
            level=med('level'), full=float(np.mean([r['disc']['full'] for r in D])) if D else 0,
            black=int(np.median([r['black'] for r in s])) if s else 16, use=True, reason='')
        if bad:
            c.update(use=False, reason=bad)
        elif c['dur'] < 1:
            c.update(use=False, reason='ngắn dưới 1 giây')
        elif any(why):
            w = [v for v in why if v]
            gap = float(np.median(np.diff([r['t'] for r in s]))) if len(s) > 1 else c['dur']
            c.update(spans=good_spans(s, why, c['dur']), lost={k: round(w.count(k) * gap, 1) for k in set(w)})
            if not c['spans']:
                k = max(set(w), key=w.count)
                c.update(use=False, reason='cháy sáng %.1f%% đĩa' % np.median([r['hot'] for r in s if r['disc']]) if k == HOT else k)
        C.append(c)
    ok = [c for c in C if c['use']]
    if not ok:
        for c in C:
            print('  %s: %s' % (c['id'], c['reason']))
        raise SystemExit('Không có clip nào dùng được: cần thấy rõ đĩa Mặt Trăng trên nền trời tối, không cháy sáng.')
    grp = {}
    for c in ok:
        grp.setdefault((c['w'], c['h']), []).append(c)
    big = {k: np.median([c['R'] for c in v]) for k,
        v in grp.items() if sum(ml.secs(c) for c in v) >= 20} or {k: np.median([c['R'] for c in v]) for k,
        v in grp.items()}
    main = max(big, key=big.get)
    R = big[main]
    q = np.median([c['sharp'] for c in grp[main] if abs(c['R'] / R - 1) < .1])
    for c in ok:
        if (c['w'], c['h']) != main:
            c.update(use=False, reason='%dx%d, đĩa nhỏ hơn nhóm chính' % (c['w'], c['h']))
        elif abs(c['R'] / R - 1) > .1:
            c.update(use=False, reason='cỡ đĩa khác nhóm chính')
        elif c['sharp'] < .5 * q:
            c.update(use=False, reason='quá mờ so với nhóm chính')
    U = [c for c in C if c['use']]
    W = ml.Work(a.work)
    W.save(version=ml.VERSION, clips=C, black=int(np.median([c['black'] for c in U])))
    print('%-22s %9s %6s %5s %5s | bán kính  nét  sáng99,5 cháy%% | dùng' % ('clip', 'khung', 'fps', 'giây', 'GOP'))
    f = lambda v, n: ('%' + n) % v if v is not None else '-'
    for c in C:
        print('%-22s %4dx%-4d %6.2f %5.0f %5s | %6s %6s %6s %7s | %s' % (c['id'], c['w'], c['h'], c['fps'], c['dur'],
            c['gop'], f(c['R'], '.0f'), f(c['sharp'], '.2f'), f(c['level'], '.0f'), f(c['hot'], '.3f'),
            'KHÔNG: ' + c['reason'] if not c['use'] else 'có, %.0f giây tốt' % ml.secs(c) if c.get('spans') else 'có'))
    for c in C:
        if c['use'] and c.get('spans'):
            print('  %s: chỉ dùng giây %s. Bỏ: %s' % (c['id'], ', '.join('%.0f-%.0f' % tuple(v) for v in c['spans']),
                ', '.join('%s %.0f giây' % v for v in c['lost'].items())))
    D = 2 * R
    print('\nNhóm chính %dx%d: %d clip, %.0f giây, đĩa %.0f px = %.0f%% chiều cao khung. Nền đen của video: %d' % (*main,
        len(U), sum(ml.secs(c) for c in U), D, 100 * D / main[1], U[0]['black']))
    B = [c for c in U if c.get('sky')]
    if B:
        print('NỀN TRỜI KHÔNG ĐEN ở %d clip (cao tới %.0f%% thang đo): đã trừ, %s. Bước màu sẽ bỏ qua, chỉ xuất được natural không màu hoặc mono.' % (len(B),
            100 * max(c['sky'] for c in B) / 219, 'đọc theo đường cong Log' if a.log else
            'coi là trời còn sáng (ban ngày, chạng vạng). Nếu thật ra clip quay kiểu Log thì chạy lại probe.py với --log'))
    print('\nCHẤM CÁCH QUAY (chi tiết: references/cach-quay.md)')
    G = grade(U, D, main)
    for k, n, t, tip in G:
        print('  %-6s %-18s %s%s' % (('TỐT', 'TẠM', 'THIẾU')[k], n, t, ' -> ' + tip if tip else ''))
    if max(g[0] for g in G) == 2:
        print('  Có mục THIẾU: vẫn làm tiếp được, nhưng nói trước với người dùng là ảnh sẽ kém ở điểm nào.')
    def fit_box(v, W_=384, H_=216):
        k = min(W_ / v.shape[1], H_ / v.shape[0])
        nw, nh = max(1, int(round(v.shape[1] * k))), max(1, int(round(v.shape[0] * k)))
        out = np.zeros((H_, W_), np.uint8)
        y0, x0 = (H_ - nh) // 2, (W_ - nw) // 2
        out[y0:y0 + nh, x0:x0 + nw] = cv2.resize(v, (nw, nh), interpolation=cv2.INTER_AREA)
        return out

    row = []
    for c in C:
        s = [S[c['path']][j]['thumb'] for j in np.linspace(0, len(S[c['path']]) - 1,
            3).astype(int)] if S[c['path']] else [np.zeros((216, 384), np.uint8)] * 3
        r = np.hstack([fit_box(v) for v in s])
        cv2.putText(r, c['id'] + ('' if c['use'] else '  [KHONG DUNG]'), (6, 18), cv2.FONT_HERSHEY_SIMPLEX, .5, 255, 1,
            cv2.LINE_AA)
        row.append(r)
    if len(row) % 2:
        row.append(np.zeros_like(row[0]))
    ml.imsave(W.path('probe.png'), np.vstack([np.hstack(row[i:i + 2]) for i in range(0, len(row), 2)]))
    print('Ảnh xem nhanh:', W.path('probe.png'), '| %.0f giây' % (time.time() - T))
