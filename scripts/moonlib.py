"""Lõi dùng chung: đọc video, tìm đĩa, hình học, căn chỉnh, hiệu chuẩn sáng, drizzle, rìa Mặt Trăng.

Quy ước
- canvas: lưới 1x cỡ S x S (1 px = 1 px video), tâm đĩa ở giữa, bắc Mặt Trăng ở trên. Lưới ra 2x cỡ 2S.
- nút: lưới N x N cách nhau H px trên canvas; nm[y,x] = tọa độ frame gốc của nút.
- thang chuẩn c = 165*(L/100)^(1/2.2), 0 = đen; L = ánh sáng tuyến tính.
- tần số tính bằng chu kỳ trên 1 px video.
Mọi trạng thái nằm trong thư mục làm việc (--work): project.json + các file .npz/.npy. Không có số nào gắn với một đêm chụp cụ thể."""
import os, re, sys, json, time, itertools, multiprocessing, importlib.util

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
_lack = [p for m, p in (('av', 'av'), ('cv2', 'opencv-python'), ('numpy', 'numpy'), ('PIL', 'pillow')) if importlib.util.find_spec(m) is None]
if _lack:
    raise SystemExit('Máy thiếu thư viện Python: %s. Hỏi người dùng rồi cài bằng lệnh:\n  "%s" -m pip install %s' % (', '.join(_lack), sys.executable, ' '.join(_lack)))
import numpy as np, cv2

VERSION = '1.5.0'  # phải trùng với "version" trong SKILL.md; probe.py tự so hai số này
CTX = multiprocessing.get_context('spawn')  # cùng một cách mở tiến trình trên Windows, macOS, Linux
np.set_printoptions(precision=2, suppress=True, linewidth=200)

H, K = 32, 8
NEFF = 2 * np.pi * 24 ** 2 * 2 / 12.0  # số mẫu độc lập trong cửa sổ cục bộ
D5, D1 = np.array([1, -8, 0, 8, -1], np.float32) / 12, np.array([1], np.float32)
CONST, REPL = cv2.BORDER_CONSTANT, cv2.BORDER_REPLICATE


def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)

def blur(a, s):
    return cv2.GaussianBlur(np.asarray(a, np.float32), (0, 0), s)

def G(a, q):
    k = 2 * int(np.ceil(2.6 * q)) + 1
    return cv2.GaussianBlur(a, (k, k), q)

def to_c(L):
    return (165 * (np.maximum(L, 0) / 100) ** (1 / 2.2)).astype(np.float32)

def to_L(c):
    return (100 * (np.maximum(c, 0) / 165) ** 2.2).astype(np.float32)

def imsave(p, a):
    """cv2.imwrite không ghi được đường dẫn có dấu tiếng Việt trên Windows"""
    ok, b = cv2.imencode(os.path.splitext(p)[1], a)
    assert ok
    b.tofile(p)

def short(c):
    """tên clip rút gọn để in bảng"""
    return c[-6:] if c[-6:].isdigit() else c[:14]

def imload(p, flag=cv2.IMREAD_UNCHANGED):
    return cv2.imdecode(np.fromfile(p, np.uint8), flag)


# ------------------------------------------------------------------ tài nguyên và trạng thái
def free_ram():
    try:
        import ctypes

        class M(ctypes.Structure):
            _fields_ = [('n', ctypes.c_ulong), ('load', ctypes.c_ulong)] + [(k,
                ctypes.c_ulonglong) for k in 'abcdefg']
        m = M()
        m.n = ctypes.sizeof(M)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return m.b
    except Exception:
        pass
    try:  # Linux
        for l in open('/proc/meminfo'):
            if l.startswith('MemAvailable'):
                return int(l.split()[1]) * 1024
    except OSError:
        pass
    try:  # macOS không cho biết phần còn trống, tính bằng nửa tổng RAM
        return os.sysconf('SC_PHYS_PAGES') * os.sysconf('SC_PAGE_SIZE') // 2
    except Exception:
        return 8 << 30

def workers(gb_each, want=0):
    """số tiến trình an toàn: chừa 3 luồng CPU và 30% RAM trống"""
    n = max(1, (os.cpu_count() or 4) - 3)
    n = min(n, want) if want else n
    return max(1, min(n, int(free_ram() * .7 / (gb_each * 2 ** 30))))

class Work:
    def __init__(s, d):
        s.dir = os.path.abspath(d)
        os.makedirs(s.dir, exist_ok=True)
        os.environ['MOON_WORK'] = s.dir  # để frames() ở mọi tiến trình con biết clip nào phải trừ nền trời

    def path(s, n):
        return os.path.join(s.dir, n)

    def load(s):
        return json.load(open(s.path('project.json'), encoding='utf-8'))

    def save(s, **kw):
        p = s.path('project.json')
        J = s.load() if os.path.exists(p) else {}
        J.update(kw)
        json.dump(J, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        return J

_SC = None

def _init(work):
    global _SC
    cv2.setNumThreads(1)
    _SC = Scene(work)

def scene():
    return _SC

def pool(work, n):
    from concurrent.futures import ProcessPoolExecutor
    return ProcessPoolExecutor(n, mp_context=CTX, initializer=_init, initargs=(work,))


# ------------------------------------------------------------------ video
VIDEO = ('.mp4', '.mov', '.m4v', '.mkv', '.webm', '.avi', '.mts', '.m2ts', '.ts', '.3gp', '.3g2', '.mpg', '.mpeg', '.mxf', '.wmv', '.ser')
KEY_GAP = .8  # giây; mỗi khoảng này chỉ lấy một keyframe (cần cho file mà frame nào cũng là keyframe: SER, AVI thô, ProRes)
SPARSE = 2.5  # giây; keyframe thưa hơn mức này (file xuất lại từ phần mềm, file đã gửi qua ứng dụng nhắn tin) thì giải mã hết và tự lấy mốc
_GOP = {}


def vid(c):
    """luồng hình chính; nhiều máy ghi kèm ảnh bìa hoặc bản xem trước nhỏ trong cùng một file"""
    v = [s for s in c.streams.video if not int(getattr(s, 'disposition', 0)) & 1024] or c.streams.video  # 1024 = ảnh bìa
    if not v:
        raise ValueError('file không có hình')
    return max(v, key=lambda s: (s.codec_context.width or 0) * (s.codec_context.height or 0))


def gop(path):
    """khoảng cách trung vị giữa hai keyframe (giây), None nếu cả file chỉ có một"""
    if path not in _GOP:
        import av
        with av.open(path) as c:
            s = vid(c)
            k, n = [], max(900, int(12 * float(s.average_rate or 30)))
            for i, p in enumerate(c.demux(s)):
                if p.pts is not None and p.is_keyframe:
                    k.append(float(p.pts * s.time_base))
                if i > n:
                    break
        _GOP[path] = round(float(np.median(np.diff(k))), 3) if len(k) > 1 else None
    return _GOP[path]


def window(c):
    """độ dài một cửa sổ (giây) của clip c: khoảng cách giữa hai mốc mà frames(key=True) trả về"""
    g = c['gop'] or 99
    return KEY_GAP if g > SPARSE else max(g, KEY_GAP)


def spans(c):
    """các đoạn [từ, tới] (giây) dùng được của clip c. probe.py bỏ ra đoạn Mặt Trăng đã ra khỏi khung, đoạn cháy sáng, đoạn chữ hay ảnh chèn thêm"""
    return c.get('spans') or [[0., c['dur']]]


def secs(c):
    """số giây dùng được của clip c"""
    return sum(b - a for a, b in spans(c))


def spot(c, x):
    """giây trong file ứng với giây thứ x tính trên phần dùng được"""
    for a, b in spans(c):
        if x <= b - a:
            return a + x
        x -= b - a
    return b


def run_end(c, t):
    """giây cuối của đoạn dùng được có chứa giây t. Qua bên kia một đoạn đã bỏ thì Mặt Trăng có thể đã được chỉnh về chỗ khác, đừng nối hai bên"""
    return next((b for a, b in c['spans'] if a - 2e-3 <= t <= b + 2e-3), t) if c.get('spans') else 1e9


def _square(s):
    """chiều ngang của khung khi pixel đã vuông; băng HDV và AVCHD ghi 1440x1080 nhưng phải xem ở 1920x1080"""
    a = s.sample_aspect_ratio
    a = float(a) if a else 1.
    return s.codec_context.width if abs(a - 1) < .01 or not .3 < a < 3 else int(round(s.codec_context.width * a / 2)) * 2


def _fix(o, w, inter):
    """kéo pixel về vuông và tách khung xen kẽ dòng thành hai khung (mỗi trường một thời điểm, trộn chung thì cạnh bị răng lược)"""
    h = o[0].shape[0]
    for k in (0, 1) if inter else (0,):
        r = [np.ascontiguousarray(p[k::2]) for p in o] if inter else o
        yield [cv2.resize(p, (w >> (i > 0), h >> (i > 0)), interpolation=cv2.INTER_CUBIC) for i, p in enumerate(r)]

def _plane(p):
    return np.frombuffer(p, np.uint8).reshape(-1, p.line_size)[:p.height, :p.width]

def _yuv8(f):
    """YUV phẳng 8 tới 16 bit, 4:2:0, 4:2:2 hay 4:4:4 (máy ảnh, ProRes, HEVC 10-bit) -> 8-bit 4:2:0, giữ nguyên dải sáng của file.
    Tự hạ bit thay vì nhờ FFmpeg vì mỗi phiên bản đổi dải sáng một kiểu; rắc nhiễu dưới một nấc để cộng nhiều frame vẫn lấy lại phần lẻ"""
    n = f.format.components[0].bits - 8
    for k, p in enumerate(f.planes[:3]):
        a = np.frombuffer(p, np.uint16 if n else np.uint8).reshape(p.height, -1)[:, :p.width]
        if k:
            a = cv2.resize(a, ((f.width + 1) // 2, (f.height + 1) // 2), interpolation=cv2.INTER_AREA)
        if n:
            key = (n, a.shape)
            if key not in _DITHER:
                _DITHER[key] = np.random.default_rng(0).integers(0, 1 << n, (a.shape[0] + 32, a.shape[1] + 32), np.uint16)
            y, x = np.random.default_rng(int(a[::64, ::64].sum())).integers(0, 32, 2)  # mỗi frame một chỗ, lặp lại được
            a = np.minimum((a + _DITHER[key][y:y + a.shape[0], x:x + a.shape[1]]) >> n, 255).astype(np.uint8)
        yield a

_DITHER = {}
_PLANAR = re.compile(r'yuva?j?4(20|22|44)p((9|1[0-6])le)?$')

PQ_PEAK = 1000.  # nit ứng với mức trắng sau khi đổi; điện thoại thường ghi tới khoảng đó
_PQ = {}

def _pq(f):
    """HDR kiểu PQ (HDR10, HDR10+) nâng vùng tối rất mạnh, quầng trời lọt vào bước tìm đĩa. Đổi ngay sang gamma 2,2 8-bit dải hẹp,
    từ 10-bit và có rắc nhiễu làm tròn nên không sinh bậc sáng; màu nhân theo độ dốc của phép đổi (đủ đúng với vật gần như xám)"""
    full = int(f.color_range) == 2
    if f.format.name != 'yuv420p10le':
        f = f.reformat(format='yuv420p10le')
    Y, U, V = (np.frombuffer(p, np.uint16).reshape(p.height, -1)[:, :p.width] for p in f.planes[:3])
    k = (full, Y.shape)
    if k not in _PQ:
        e = np.clip((np.arange(1024) - (0 if full else 64)) / (1023 if full else 876), 0, 1) ** (1 / 78.84375)
        L = 1e4 * (np.maximum(e - .8359375, 0) / (18.8515625 - 18.6875 * e)) ** (1 / .1593017578125)
        v = 16 + 219 * np.minimum(L / PQ_PEAK, 1.09) ** (1 / 2.2)
        _PQ[k] = (v * 256).astype(np.uint16), (np.gradient(v) * 256).astype(np.float32), np.random.default_rng(0).integers(0,
            256, (Y.shape[0] + 32, Y.shape[1] + 32), np.uint16)
    lut, slope, noise = _PQ[k]
    i, j = (f.pts or 0) % 31, (f.pts or 0) // 31 % 31
    n = noise[i:i + Y.shape[0], j:j + Y.shape[1]]
    s = slope[Y[::2, ::2]] * (224 / 219 if full else 1)
    c = [np.clip((np.float32(u) - 512) * s + 128 * 256 + n[::2, ::2], 0, 65535).astype(np.uint16) >> 8 for u in (U, V)]
    return [(lut[Y] + n >> 8).astype(np.uint8)] + [np.ascontiguousarray(u, np.uint8) for u in c]

def _deep(path):
    """-> (hệ số đưa ảnh thô trên 8 bit về thang 0..65535, mức nền đen phần cứng cần trừ trước khi lấy căn).
    Camera 10, 12, 14 bit ghi số vào phần thấp của 16 bit, có chương trình lại dồn lên phần cao; nhiều camera thiên văn còn cộng thêm một
    độ lệch nền đen (offset/pedestal) vài trăm tới ~1000 ADU."""
    if path not in _DEEP:
        import av
        d, top, stats = 16, 0, []
        if path.lower().endswith('.ser'):
            with open(path, 'rb') as f:
                d = int.from_bytes(f.read(38)[34:38], 'little')
        with av.open(path) as c:
            s = vid(c)
            for frac in (.1, .5, .9):
                c.seek(int(frac * (s.duration or 0)), stream=s)
                for f in itertools.islice(_decode(c, s), 1):
                    arr = np.frombuffer(f.planes[0], np.uint16).reshape(f.height, -1)[:, :f.width]
                    top = max(top, int(arr.max()))
                    stats.append(tuple(float(v) for v in np.percentile(arr[::4, ::4], (1, 5, 99.5))))
        d = d if 8 < d < 16 and top < 1 << d else next((b for b in (10, 12, 14) if d < 16 and top < 1 << b), 16)
        k = 65535 / ((1 << d) - 1)
        peds = [p1 if p1 > 0 and (p5 - p1) < max(.02 * p995, 128. / k) and p5 < .15 * p995 else 0. for p1, p5, p995 in stats]
        ped = round(float(np.median(peds)), 1) if peds and all(v > 0 for v in peds) else 0.
        _DEEP[path] = (k, ped)
    return _DEEP[path]


_DEEP, _ROOT = {}, {}


def _raw16(f, dp):
    """ảnh thô trên 8 bit của camera thiên văn (gần như luôn tuyến tính) -> 8-bit 4:2:0 mã hóa căn bậc hai, để vùng tối không bị vón bậc.
    Nếu có độ lệch nền đen phần cứng (ped > 0), trừ ngay trong miền tuyến tính trước khi lấy căn để giữ đúng tỷ lệ màu R/G, B/G và dùng căn có dấu quanh mức 16."""
    k, ped = dp if isinstance(dp, tuple) else (dp, 0.)
    gray = f.format.name.startswith('gray')
    if not gray:
        f = f.reformat(format='rgb48le')
    p = f.planes[0]
    a = np.frombuffer(p, np.uint16).reshape(p.height, -1)[:, :p.width * (1 if gray else 3)]
    key = (k, ped)
    if key not in _ROOT:
        if ped > 0:
            x = (np.arange(65536, dtype=np.float32) - ped) * (k / max(65535. - ped * k, 1.))
            _ROOT[key] = (16 + 219 * np.sign(x) * np.sqrt(np.minimum(np.abs(x), 1.))).astype(np.float32)
        else:
            _ROOT[key] = (16 + 219 * np.sqrt(np.minimum(np.arange(65536) * (k / 65535), 1))).astype(np.float32)
    y, x = np.random.default_rng(int(a[::64, ::64].sum())).integers(0, 32, 2)
    if a.shape not in _DITHER:
        _DITHER[a.shape] = np.random.default_rng(0).random((a.shape[0] + 32, a.shape[1] + 32), np.float32)
    a = _ROOT[key][a] + _DITHER[a.shape][y:y + a.shape[0], x:x + a.shape[1]]
    n = (a.shape[0] // 2, p.width // 2)
    if gray:
        return [np.clip(a, 0, 255).astype(np.uint8)] + [np.full(n, 128, np.uint8)] * 2
    a = a.reshape(p.height, p.width, 3)
    y = a @ np.float32([.299, .587, .114])
    c = [cv2.resize((a[..., i] - y) * q, n[::-1], interpolation=cv2.INTER_AREA) for i, q in ((2, .5772), (0, .7295))]
    return [np.clip(y, 0, 255).astype(np.uint8)] + [np.clip(v + 128.5, 0, 255).astype(np.uint8) for v in c]


def sky_lut(black, sky, hi=0., log=False, ref=None):
    """Bảng đổi mức sáng cho video có nền trời không đen: trời còn sáng, hoặc quay kiểu Log (đen nằm ở khoảng 8-15% thang).
    Trừ nền trời trong ánh sáng tuyến tính rồi mã hóa lại gamma 2,2, nên các bước sau thấy một video bình thường trên nền đen.
    Chỗ tối hơn nền trời (do nhiễu) được ghi đối xứng xuống dưới mức đen 16 và Scene.LIN đọc lại thành số âm. Cắt cụt ở 0 thì trung bình của
    nhiễu lệch lên, phía đêm hiện thành một mảng xám.
    Log: các hãng dùng đường cong gần giống nhau, một nấc 10 lần sáng cao khoảng 26% thang; phần sai khác để calibrate.py tự đo
    ref: nền trời lúc tối nhất của clip. Thang sáng tính theo số này để mọi khung cùng một thang, kể cả khi trời sáng dần lên"""
    top = 219. if black else 255.
    y = np.clip((np.arange(256.) - black) / top, 0, None)
    f = (lambda v: 10 ** (v / .2556)) if log else (lambda v: v ** 2.2)
    a, r = f(y) - f(sky / top), f((sky if ref is None else ref) / top)
    a *= .53 / (f(hi / top) - r) if log else 1 / (1 - r)
    return np.clip(16 + 219 * np.sign(a) * np.minimum(np.abs(a), 1.1) ** (1 / 2.2) + .5, 0, 255).astype(np.uint8)


class Sky:
    """bảng trừ nền trời của một clip. at = [các giây, nền trời ở giây đó] khi trời sáng lên hay tối đi ngay trong lúc quay (chạng vạng):
    trừ một số chung thì chỉ cần trời sáng thêm 5% là phần còn lại đã đủ sáng để che mất rìa Mặt Trăng"""

    def __init__(s, black, sky, hi=0., log=False, at=None):
        s.a, s.at, s.T = (black, sky, hi, log), at, {}

    def __call__(s, t):
        b, sky, hi, log = s.a
        k, ref = (round(4 * float(np.interp(t, *s.at))) / 4, min(s.at[1])) if s.at else (sky, sky)  # thang theo lúc trời tối nhất: không vượt trần
        if k not in s.T:
            s.T[k] = sky_lut(b, k, hi, log, ref)
        return s.T[k]


_SKY = {}


def _clip_opts(path):
    """-> (bảng trừ nền trời, các đoạn dùng được) của file này theo project.json"""
    w = os.environ.get('MOON_WORK')
    if w not in _SKY:
        p = os.path.join(w or '', 'project.json')
        C = json.load(open(p, encoding='utf-8')).get('clips', []) if w and os.path.exists(p) else []
        _SKY[w] = {c['path']: (Sky(c['sky_black'], c['sky'], c.get('sky_hi', 0), c.get('log', False), c.get('sky_t')) if c.get('sky') else None,
            c.get('spans')) for c in C}
    return _SKY[w].get(path, (None, None))


def _pts(f):
    return f.pts if f.pts is not None else f.dts


def _decode(c, s):
    """như c.decode(s) nhưng bỏ qua gói dữ liệu hỏng thay vì dừng cả chuỗi: file chép lỗi vài chỗ vẫn dùng được phần còn lại"""
    import av
    it = c.demux(s)
    while True:
        try:
            p = next(it)
        except StopIteration:
            return
        except av.error.FFmpegError:
            return  # phần đuôi không đọc được nữa
        try:
            o = p.decode()
        except av.error.FFmpegError:
            continue
        yield from (f for f in o if not getattr(f, 'is_corrupt', False))


def frames(path, t0=0., t1=1e9, key=False, threads=1, lut='auto'):
    """yield (t, Y, U, V) uint8 gốc, không xoay, không đổi sang RGB (đổi RGB 8-bit cắt mất phần sáng trên 235).
    lut: bảng trừ nền trời; 'auto' = theo project.json, và khi đó cũng chỉ trả về khung nằm trong các đoạn dùng được.
    key=True chỉ giải mã keyframe, nhanh hơn hàng chục lần; file có quá ít keyframe thì giải mã hết rồi lấy cách đều."""
    import av
    with av.open(path) as c:
        s = vid(c)
        s.thread_count = threads
        s.thread_type = 'AUTO' if threads != 1 else 'NONE'
        tb = float(s.time_base)
        t_ = (s.start_time or 0) * tb  # MPEG-TS, MPEG-PS bắt đầu từ một giây bất kỳ; điện thoại chỉ lệch dưới 0,1 giây thì để nguyên
        t_ = t_ if abs(t_) > .3 else 0.
        w = _square(s)
        lut, part = _clip_opts(path) if isinstance(lut, str) else (lut, None)
        if key and (gop(path) or 99) <= SPARSE:
            s.codec_context.skip_frame = 'NONKEY'
        it, head = _decode(c, s), []
        if t0 > 0:
            for back in (0, 1, 3, 8, t0):  # với MPEG-TS (.mts, .ts) lệnh tua hay rơi vào sau chỗ xin, phải lùi thêm
                c.seek(int((max(t0 - back, 0) + t_) / tb), stream=s, backward=True, any_frame=False)
                it = _decode(c, s)
                head = [f for f in itertools.islice(it, 1)]
                if head and _pts(head[0]) is not None and _pts(head[0]) * tb - t_ <= t0 + 1e-3:
                    break
        slot = -1
        for f in itertools.chain(head, it):
            if _pts(f) is None:
                continue
            t = _pts(f) * tb - t_
            if t < t0 - 1e-6:
                continue
            if t >= t1 - 1e-6 or part and t > max(b for a, b in part) + 1e-3:
                break
            if part and not any(a - 1e-3 <= t <= b + 1e-3 for a, b in part):
                continue
            if key:
                # ô thời gian tính từ đầu file, nên đọc từ đâu cũng chọn đúng những keyframe đó
                if int(t / KEY_GAP + 1e-6) == slot:
                    continue
                slot = int(t / KEY_GAP + 1e-6)
            if int(getattr(s.codec_context, 'color_trc', 2)) == 16:
                o = _pq(f)
            elif f.format.name in ('yuv420p', 'yuvj420p'):
                o = [_plane(p) for p in f.planes[:3]]
            elif _PLANAR.match(f.format.name):
                o = list(_yuv8(f))
            elif re.match(r'(gray|bayer_.*|rgb|bgr)(1[0-6]|48)(le|be)$', f.format.name):
                o = _raw16(f, _deep(path))
            else:
                # RGB, xám, ảnh thô 8 bit
                f = f.reformat(format='yuv420p')
                o = [_plane(p) for p in f.planes[:3]]
            if lut is not None:
                o[0] = cv2.LUT(np.ascontiguousarray(o[0]), lut(t))
            inter = bool(getattr(f, 'interlaced_frame', False))
            if w == o[0].shape[1] and not inter:
                yield (t, *o)
                continue
            for k, r in enumerate(_fix(o, w, inter)):
                yield (t + k * .5 / float(s.average_rate or 30), *r)
                if key:
                    break

def ser_time(path):
    """giờ UTC trong phần đầu file SER (số khoảng 100 ns tính từ năm 1)"""
    from datetime import datetime, timedelta
    with open(path, 'rb') as f:
        h = f.read(178)
    n = int.from_bytes(h[170:178], 'little') or int.from_bytes(h[162:170], 'little')
    return (datetime(1, 1, 1) + timedelta(microseconds=n // 10)).isoformat()[:19] if h[:5] == b'LUCAM' and 6e17 < n < 7e17 else ''

def info(path):
    import av
    with av.open(path) as c:
        s = vid(c)
        cc = s.codec_context
        tb = float(s.time_base)
        return dict(w=_square(s), h=cc.height, fps=round(float(s.average_rate or 30), 2),
            dur=round(float(s.duration * tb) if s.duration else c.duration / 1e6, 2), codec=cc.name, pix=cc.pix_fmt,
            space=int(cc.colorspace), trc=int(getattr(cc, 'color_trc', 2)), prim=int(getattr(cc, 'color_primaries', 2)),
            wide=bool(_PLANAR.match(cc.pix_fmt or '')) and int(getattr(cc, 'color_trc', 2)) != 16 and ('yuvj' in cc.pix_fmt or int(getattr(cc,
                'color_range', 0)) == 2),
            mbps=round((s.bit_rate or c.bit_rate or 0) / 1e6, 1),
            raw=0 if not re.match(r'gray|bayer|rgb|bgr', cc.pix_fmt or '') else 16 if re.search(r'(1[0-6]|48)(le|be)$', cc.pix_fmt) else 8,
            utc=next((u[:19] for u in (c.metadata.get('creation_time'), s.metadata.get('creation_time'),
                ser_time(path) if path.lower().endswith('.ser') else '') if u and u[:4] > '2000'), ''))  # 1904, 1970: file không ghi giờ


# ------------------------------------------------------------------ tìm đĩa
def fit_circle(p, w=None, it=6, tol=1.):
    w = np.ones(len(p)) if w is None else w.astype(float)
    w0 = w
    for _ in range(it):
        A = np.c_[2 * p, np.ones(len(p))]
        x = np.linalg.lstsq(A * w[:, None], (p ** 2).sum(1) * w, rcond=None)[0]
        R = np.sqrt(max(x[2] + x[0] ** 2 + x[1] ** 2, 0))
        e = np.hypot(*(p - x[:2]).T) - R
        w = w0 / (1 + (e / tol) ** 2)
    return x[0], x[1], R, e

def find_disc(Y, black=16, sky=False):
    """Khớp đường tròn vào rìa sáng (RANSAC, nên terminator và chỗ tối góc không kéo lệch). -> dict(cx,cy,R,arc,full,edge) hoặc None.
    edge: phần của cung rìa mà ngay bên ngoài tối hẳn so với bên trong; cảnh không phải Mặt Trăng thì thấp
    sky: clip có nền trời sáng, có thể còn sót lại một ít sau khi trừ: tính mọi thứ từ mức của nhóm tối trong khung"""
    k = max(1, Y.shape[1] // 960)
    s = blur(cv2.resize(Y, None, fx=1 / k, fy=1 / k, interpolation=cv2.INTER_AREA).astype(np.float32) - black, 1.2)
    if sky:
        t = cv2.threshold(np.clip(s, 0, 255).astype(np.uint8), 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)[0]
        v = s[(s > 3) & (s <= t)]
        # nhóm tối phải đều: đĩa choán gần hết khung thì nhóm ấy là trời lẫn với các biển, trừ đi là mất rìa
        if v.size > .1 * s.size and np.ptp(np.percentile(v, (25, 75))) < .1 * np.percentile(s, 99.5):
            s = s - float(np.median(v))
    hi = np.percentile(s, 99.5)
    h, w = s.shape
    if hi < 25:
        return None
    n, lab, st, _ = cv2.connectedComponentsWithStats((s > max(10, .12 * hi)).astype(np.uint8))
    i = 1 + int(np.argmax(st[1:, 4])) if n > 1 else 0
    if n < 2 or st[i, 4] < .008 * s.size:
        return None
    c, _ = cv2.findContours((lab == i).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    p = max(c, key=len)[:, 0].astype(float)
    p = p[(p[:, 0] > 2) & (p[:, 1] > 2) & (p[:, 0] < w - 3) & (p[:, 1] < h - 3)]
    if len(p) < 60:
        return None
    rng = np.random.default_rng(0)
    best = (0, None)
    for _ in range(500):
        q = p[rng.choice(len(p), 3, replace=False)]
        M = np.c_[2 * q, np.ones(3)]
        if abs(np.linalg.det(M)) < 1:
            continue
        x = np.linalg.solve(M, (q ** 2).sum(1))
        R = np.sqrt(max(x[2] + x[0] ** 2 + x[1] ** 2, 0))
        if not .04 * w < R < .8 * w:
            continue
        m = (abs(np.hypot(*(p - x[:2]).T) - R) < 1.3).sum()
        if m > best[0]:
            best = (m, (x[0], x[1], R))
    if best[1] is None:
        return None
    x, y, R = best[1]
    k_ = abs(np.hypot(*(p - [x, y]).T) - R) < 2
    x, y, R, _ = fit_circle(p[k_])
    e = abs(np.hypot(*(p - [x, y]).T) - R) < 1.5
    a = np.degrees(np.arctan2(p[e, 1] - y, p[e, 0] - x)) % 360
    arc = len(np.unique((a / 3).astype(int))) * 3
    if arc < 45:
        return None
    t = np.radians(np.unique((a / 3).astype(int)) * 3 + 1.5)
    v = [cv2.remap(s, (x + q * R * np.cos(t)).astype(np.float32)[None], (y + q * R * np.sin(t)).astype(np.float32)[None], cv2.INTER_LINEAR,
        borderValue=-99)[0] for q in (.92, 1.07)]
    j = v[1] > -50
    edge = float((v[1] < .5 * v[0])[j].mean()) if j.sum() > 4 else 1.
    # kiểm tra cả vòng 1,07 R trong khung (không chỉ cung arc): ảnh cận cảnh chỉ có một mảnh rìa có thể khớp nhầm vòng tròn nhỏ nằm lọt trong mặt đất sáng
    ta = np.radians(np.arange(0, 360, 3.))
    vo = cv2.remap(s, (x + 1.07 * R * np.cos(ta)).astype(np.float32)[None], (y + 1.07 * R * np.sin(ta)).astype(np.float32)[None],
        cv2.INTER_LINEAR, borderValue=-99)[0]
    inf = vo > -50
    vin = float(np.median(v[0][j])) if j.sum() > 4 else float(np.median(v[0]))
    if inf.sum() > 10 and (vo[inf] > .4 * max(vin, 10.)).mean() > .20:
        edge = 0.
    return dict(cx=(x + .5) * k - .5, cy=(y + .5) * k - .5, R=R * k, arc=arc, edge=edge,
        full=bool(x - R > 2 and y - R > 2 and x + R < w - 3 and y + R < h - 3))

def sky_level(Y, black, d):
    """nền trời cao hơn mức đen bao nhiêu nấc, đo ở vành ngay ngoài đĩa; chưa thấy đĩa thì lấy nhóm tối trong khung"""
    s = cv2.resize(Y, None, fx=.25, fy=.25, interpolation=cv2.INTER_AREA).astype(np.float32) - black
    if d:
        y, x = np.mgrid[:s.shape[0], :s.shape[1]]
        r = np.hypot(x - d['cx'] / 4, y - d['cy'] / 4) / (d['R'] / 4)
        v = s[(r > 1.08) & (r < 1.3)]
    else:
        t, _ = cv2.threshold(np.clip(s, 0, 255).astype(np.uint8), 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
        v = s[s <= t]
    k = v > 3  # ngoài vành thị kính thì đen, chỉ tính phần thấy trời
    return float(np.median(v[k])) if k.sum() > .5 * max(k.size, 1) else 0.

def limb_points(Y, d, black=16, half=16):
    """điểm rìa ở độ phân giải đầy đủ: chỗ dốc nhất dọc tia, chỉ giữ tia có cạnh mạnh"""
    A = np.radians(np.arange(0, 360, .5))[:, None]
    r = np.arange(-half, half, .25)[None]
    X = (d['cx'] + (d['R'] + r) * np.cos(A)).astype(np.float32)
    Z = (d['cy'] + (d['R'] + r) * np.sin(A)).astype(np.float32)
    P = cv2.GaussianBlur(cv2.remap(Y.astype(np.float32) - black, X, Z, cv2.INTER_LINEAR, borderMode=CONST,
        borderValue=0), (0, 0), 3)
    g = -np.gradient(P, axis=1)
    g[:, :12] = g[:, -12:] = 0
    i = g.argmax(1)
    m = g.max(1)
    ok = m > .5 * np.percentile(m, 80)
    j = np.arange(len(A))
    return np.c_[X[j, i], Z[j, i]][ok].astype(float)


# ------------------------------------------------------------------ lưới nút và ảnh mốc
class Grid:
    def __init__(s, S):
        s.S, s.N = S, S // H
        n = np.arange(s.N) * H + (H - 1) / 2
        s.GX, s.GY = np.meshgrid(n, n)
        u, v = (s.GX / (S / 2) - 1).ravel(), (s.GY / (S / 2) - 1).ravel()
        s.POLY = np.stack([u ** i * v ** j for i in range(4) for j in range(4 - i)], 1)

    def dense(s, a, sz=0):
        sz = sz or s.S
        return cv2.resize(a.astype(np.float32), (sz, sz), interpolation=cv2.INTER_LINEAR)

    def local(s, a, sig=3.):
        n = s.S // K
        t = cv2.GaussianBlur(cv2.resize(a, (n, n), interpolation=cv2.INTER_AREA), (0, 0), sig, borderType=REPL)
        return cv2.resize(t, (s.N, s.N), interpolation=cv2.INTER_LINEAR)

    def lowpass(s, a):
        n = s.S // K
        t = cv2.GaussianBlur(cv2.resize(a, (n, n), interpolation=cv2.INTER_AREA), (0, 0), 1.5)
        return cv2.resize(t, (a.shape[1], a.shape[0]), interpolation=cv2.INTER_LINEAR)

    def polyfit(s, d, w):
        """đa thức bậc 3 có trọng số, bền vững"""
        w = w.ravel() * (w.ravel() > .5)
        dd = d.reshape(-1, 2)
        ww = w.copy()
        P = s.POLY
        for _ in range(3):
            A = P * ww[:, None]
            c = np.linalg.solve(A.T @ P + 1e-6 * np.eye(P.shape[1]), A.T @ dd)
            r = np.hypot(*(dd - P @ c).T)
            s0 = max(np.median(r[w > 0]), .05)
            ww = w / (1 + (r / (2.5 * s0)) ** 2)
        return (P @ c).reshape(d.shape)

class Level:
    """một mức phân giải của ảnh mốc (1x hoặc 1/2x), dùng cho Lucas-Kanade trên tương phản cục bộ"""

    def __init__(s, R, g, q1, q2):
        s.g, s.sz, s.q = g, R.shape[0], (q1, q2)
        s.k = g.S // s.sz
        s.low = g.lowpass(R)
        # clip quay quá tối thì hạ ngưỡng theo, nếu không nửa đĩa gần terminator không được căn
        s.ok = s.day(s.low)
        s.n = R / np.maximum(s.low, 8) * s.ok
        s.a = G(s.n, q1) - G(s.n, q2)
        # đạo hàm 5 điểm: Sobel đánh giá thấp chi tiết nhỏ
        s.gx = cv2.sepFilter2D(s.a, cv2.CV_32F, D5, D1)
        s.gy = cv2.sepFilter2D(s.a, cv2.CV_32F, D1, D5)
        s.xx, s.yy, s.xy, s.aa = g.local(s.gx ** 2), g.local(s.gy ** 2), g.local(s.gx * s.gy), g.local(s.a ** 2)

    @staticmethod
    def day(low):
        return (low > np.clip(.2 * np.percentile(low, 97), 8, 18)).astype(np.float32)

    def prep(s, F, own=False):
        """own: che phần tối theo chính khung này chứ không theo ảnh mốc. Tìm khung đang lệch xa thì phải vậy: mép của mặt nạ chung lúc nào cũng
        khớp với chính nó, kéo kết quả về chỗ không dời"""
        low = s.g.lowpass(F)
        n = F / np.maximum(low, 8) * (s.day(low) if own else s.ok)
        return n, cv2.subtract(G(n, s.q[0]), G(n, s.q[1])), low

    def lk(s, F):
        g = s.g
        n, a, low = s.prep(F)
        gain = np.clip(g.local(cv2.multiply(a, s.a)) / (s.aa + 1e-9), .3, 3)
        e = cv2.subtract(a, cv2.multiply(g.dense(gain, s.sz), s.a))
        bx, by = g.local(cv2.multiply(s.gx, e)), g.local(cv2.multiply(s.gy, e))
        # F(x)=R(x-d)
        reg = 1e-7 + .02 * (s.xx + s.yy)
        xx, yy = s.xx + reg, s.yy + reg
        det = xx * yy - s.xy ** 2
        d = -np.stack([(yy * bx - s.xy * by) / det / gain, (xx * by - s.xy * bx) / det / gain], -1) * s.k
        return np.clip(d, -4, 4), g.local(cv2.multiply(e, e)) / (NEFF * np.minimum(xx, yy) + 1e-12) * s.k ** 2, n, low

class Ref:
    def __init__(s, R, g):
        s.g = g
        S = g.S
        s.R = R.astype(np.float32)
        s.L1 = Level(s.R, g, .9, 2.4)
        s.L2 = Level(cv2.resize(s.R, (S // 2, S // 2), interpolation=cv2.INTER_AREA), g, 1., 2.6)
        s.f = G(s.L1.n, .6) - G(s.L1.n, 1.3)
        s.ff = g.local(s.f ** 2)
        s.win = cv2.createHanningWindow((S // 2, S // 2), cv2.CV_32F)
        s.L4 = Level(cv2.resize(s.R, (S // 4, S // 4), interpolation=cv2.INTER_AREA), g, .8, 3.)
        s.win4 = cv2.createHanningWindow((S // 4, S // 4), cv2.CV_32F)
        s.w = np.clip(g.local(s.L1.ok), 0, 1)
        s.lw = g.local(s.L1.low)

    # nhân cửa sổ ngoài: phaseCorrelate(a,b,win) ghi đè dữ liệu vào
    def coarse(s, F2):
        a = s.L2.prep(F2)[1]
        (dx, dy), p = cv2.phaseCorrelate(s.L2.a * s.win, a * s.win)
        # căn đúng thì đỉnh từ 0,1 tới 1; dưới mức này là bắt nhầm vào nhiễu, dời theo nó thì hỏng cả ảnh mốc
        return (2 * dx, 2 * dy) if p > .08 else (0., 0.)

    def jump(s, F4):
        """cú giật của cả đĩa (px), đo ở 1/4 độ phân giải nên bắt được tới vài chục px; 0 nếu không có đỉnh tương quan rõ"""
        a = s.L4.prep(F4, own=True)[1]
        (dx, dy), p = cv2.phaseCorrelate(s.L4.a * s.win4, a * s.win4)
        return np.array([dx, dy]) * 4 if p > .15 else np.zeros(2)

    def agree(s, F):
        """cả đĩa giống ảnh mốc tới đâu, ở 1/2 hoặc 1/4 độ phân giải: căn đúng thường từ 0,6; trượt vài px là xuống 0,2-0,3. Đĩa chỉ còn một mẩu
        trong khung thì đỉnh tương quan của jump có khi là giả, nên luôn so chỗ cũ với chỗ mới bằng hàm này rồi mới dời"""
        L = s.L4 if F.shape == s.L4.a.shape else s.L2
        a = L.prep(F)[1]
        return float((a * L.a).sum() / max(np.sqrt((a * a).sum() * (L.a ** 2).sum()), 1e-9))

    def fine(s, F):
        """-> dịch chuyển cục bộ, phương sai của nó, q = (độ nét so với mốc, nhiễu, độ sáng) tại nút"""
        d, var, n, low = s.L1.lk(F)
        f = cv2.subtract(G(n, .6), G(n, 1.3))
        q = s.g.local(cv2.multiply(f, s.f)) / (s.ff + 1e-12)
        return d, var, np.stack([q, np.sqrt(np.maximum(s.g.local(cv2.multiply(f, f)) - q * q * s.ff,
            0) / (s.ff + 1e-12)), s.g.local(low)], -1)

def shared_fit(y, J, G, B, lam=.02, it=8, k=2.5):
    """y[i] = m[J[i]] + B[i].c[G[i]]: m là giá trị của từng điểm trên Mặt Trăng (chung cho mọi frame), c là hệ số hàm trơn của từng nhóm G.
    Khử m bằng phần bù Schur rồi giải c, lặp trọng số bền vững. lam: hướng nào dữ liệu gần như không tách nổi khỏi m (phần thông tin riêng dưới lam) thì bị kéo về 0.
    -> c (nhóm, số hạng), m, sigma"""
    n, g, q = J.max() + 1, G.max() + 1, B.shape[1]
    w = np.ones(len(y))
    JG = J * g + G
    for _ in range(it):
        W = np.maximum(np.bincount(J, w, n), 1e-9)
        Y = np.bincount(J, w * y, n)
        P = np.stack([np.bincount(JG, w * B[:, a], n * g).reshape(n, g) for a in range(q)], -1).reshape(n, g * q)
        A = -(P / W[:, None]).T @ P
        b = -(P / W[:, None]).T @ Y
        F = np.zeros_like(A)
        for h in range(g):
            i = G == h
            Bw = B[i] * w[i, None]
            r = np.s_[h * q:(h + 1) * q]
            F[r, r] = Bw.T @ B[i]
            b[r] += Bw.T @ y[i]
        c = np.linalg.solve(A + (1 + lam) * F + 1e-9 * np.trace(F) * np.eye(g * q), b).reshape(g, q)
        f = (B * c[G]).sum(1)
        m = np.bincount(J, w * (y - f), n) / W
        e = y - f - m[J]
        s = max(1.48 * float(np.median(abs(e - np.median(e)))), 1e-6)
        w = 1 / (1 + (e / (k * s)) ** 2)
    return c, m, s

def compose(nm, d):
    """bản đồ mới(x) = nm(x + d(x))"""
    gy, gx = np.gradient(nm, H, axis=(0, 1))
    return nm + gx * d[..., :1] + gy * d[..., 1:]

def wiener(d, var, s2=.2 ** 2):
    """co dịch chuyển cục bộ về 0 ở nơi kết cấu yếu, nếu không nhiễu sẽ thành méo"""
    k = (s2 / (s2 + var))[..., None]
    w = cv2.GaussianBlur(k[..., 0], (0, 0), .7)[..., None]
    return cv2.GaussianBlur(d * k, (0, 0), .7) / w * np.minimum(w, 1)


# ------------------------------------------------------------------ cảnh: hình học + quang trắc của cả buổi
def fill(e, p, s, k=3):
    """mặt trơn đi qua e tại các nút p (True/False), cỡ s nút; làm k lượt để biên độ không bị hụt; chỗ không có nút thì lấy theo vùng rộng hơn"""
    b = lambda a, r: cv2.GaussianBlur(a.astype(np.float32), (0, 0), r, borderType=CONST)
    w, W, f = b(p, s), np.maximum(b(p, 3 * s), 1e-3), 0.
    for _ in range(k):
        r = np.where(p, e - f, 0)
        f = f + (b(r, s) + .05 * b(r, 3 * s) / W) / (w + .05)
    return f

class Scene:
    def __init__(s, work):
        s.work = Work(work)
        J = s.J = s.work.load()
        C = [c for c in J['clips'] if c['use']]
        s.clip = {c['id']: c for c in C}
        s.ids = [c['id'] for c in C]
        s.fw, s.fh = C[0]['w'], C[0]['h']
        s.black = J['black']
        s.rn = s.fw / 3.84
        s.g = np.array(J.get('geom') or [s.fw / 2, s.fh / 2, 0, 0, 0], float)
        p = s.work.path('poses.npz')
        s.poses = dict(np.load(p)) if os.path.exists(p) else {}
        s._ref = {}
        if J.get('canvas'):
            s.set_canvas(J['canvas'])
        s.load_photo()

    def set_canvas(s, c):
        s.canvas = c
        s.grid = Grid(c['S'])
        s.S, s.N, s.R = c['S'], c['S'] // H, c['R']
        a = np.radians(c['phi'])
        s.M = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]]) @ np.diag([c.get('mirror', 1), 1])
        s.X0 = np.array(c['X0'], float)
        g = s.grid
        s.XI = (np.stack([g.GX, g.GY], -1) - s.S / 2 + .5) @ s.M.T + s.X0
        s.on = np.hypot(g.GX - (s.S - 1) / 2, g.GY - (s.S - 1) / 2) < s.R + 10
    # méo ống kính: u = (q-tâm)(1+a1 r^2+a2 r^4+a3 r^6), r tính theo 1000 px của khung 4K
    def und(s, q, g=None):
        g = s.g if g is None else g
        d = q - g[:2]
        r = (d ** 2).sum(-1, keepdims=True) / s.rn ** 2
        return d * (1 + g[2] * r + g[3] * r ** 2 + g[4] * r ** 3)

    def distort(s, U):
        g = s.g
        # ngoài miền đơn điệu (khi a1 < 0 và bán kính lớn), kéo dài tuyến tính theo độ dốc 0,3 để góc canvas không bị gập ngược vào đĩa
        rho = np.linspace(0., 6., 1201)
        r2 = rho * rho
        du = 1 + 3 * g[2] * r2 + 5 * g[3] * r2 ** 2 + 7 * g[4] * r2 ** 3
        bad = np.nonzero(du < .3)[0]
        if len(bad):
            rc = float(rho[max(bad[0] - 1, 0)])
            rc2 = rc * rc
            uc = rc * (1 + g[2] * rc2 + g[3] * rc2 ** 2 + g[4] * rc2 ** 3)
            un = np.hypot(U[..., 0], U[..., 1]) / s.rn
            far = un > uc
        else:
            far = None
        d = U.copy()
        for _ in range(6):
            r = (d ** 2).sum(-1, keepdims=True) / s.rn ** 2
            d = U / np.maximum(1 + g[2] * r + g[3] * r ** 2 + g[4] * r ** 3, .2)
        if far is not None and far.any():
            rn_ = rc + (un[far] - uc) / .3
            d[far] = U[far] * (rn_ / np.maximum(un[far], 1e-9))[:, None]
        return d + g[:2]

    def pose(s, clip, t):
        p = s.poses[clip]
        if s.clip.get(clip, {}).get('spans'):  # chỉ nội suy trong cùng một đoạn dùng được
            e = run_end(s.clip[clip], t)
            k = np.array([run_end(s.clip[clip], v) == e for v in p[:, 0]])
            p = p[k] if k.any() else p
        T = p[:, 0]
        if len(T) == 1:
            return p[0, 1:]
        i = int(np.clip(np.searchsorted(T, t) - 1, 0, len(T) - 2))
        a = (t - T[i]) / (T[i + 1] - T[i])
        return p[i, 1:] * (1 - a) + p[i + 1, 1:] * a

    def nodes_map(s, clip, t):
        a, b, x, y = s.pose(clip, t)
        return s.distort(s.XI @ np.array([[a, -b], [b, a]]).T + np.array([x, y]))
    # quang trắc
    def load_photo(s):
        y = np.maximum(np.arange(256) - float(s.black), 0)
        p = s.work.path('photo.npz')
        s.VG, s.AE = None, 0.
        if not os.path.exists(p):
            s.CANON = y.astype(np.float32)
            s.LIN = s._signed(to_L(s.CANON))
            return
        z = np.load(p)
        kn, sk = z['kn'], z['sk']
        f = np.arange(0, 260, .25)
        v = np.interp(np.clip(f, kn[0], None), kn, sk)
        k = np.exp(-.5 * (np.arange(-60, 61) / 22.) ** 2)
        v = np.convolve(np.pad(v, 60, mode='edge'), k / k.sum(), 'valid') + np.clip(f - kn[-1], 0, None) * .007
        s.CANON = (y * np.exp(np.interp(y, f, v) / 2.2)).astype(np.float32)
        s.LIN = s._signed(to_L(s.CANON))
        ids = [str(c) for c in z['clips']]
        s.VG, s.gs, s.VE = z['v'], float(z['gs']), dict(zip(ids, z['e']))
        s.V3 = dict(zip(ids, z['v3'])) if 'v3' in z.files else {}
        # máy tự đổi phơi sáng: ln độ sáng của từng keyframe so với mức chung của clip
        s.AE = float(z['ae']) if 'ae' in z.files else 0.
        s.VD = {}
        if s.AE:
            for c in ids:
                if 'd|' + c in z.files and np.isfinite(z['d|' + c][1]).any():
                    s.VD[c] = z['d|' + c][:, np.isfinite(z['d|' + c][1])]
        # mây che lệch từng phía: phần chênh so với mức trên, từng nút của từng keyframe
        s.VF = {c: (z['d|' + c][0], z['f|' + c]) for c in s.VD if 'f|' + c in z.files}

    def _signed(s, L):
        """clip đã trừ nền trời hoặc cảm biến 16-bit đã trừ nền đen phần cứng: mức dưới đen là số âm, xem sky_lut và _raw16"""
        b = int(s.black)
        if b and any(c.get('sky') or c.get('raw', 0) > 8 for c in s.clip.values()):
            L = L.copy()
            L[:b] = -L[2 * b:b:-1]
        return L

    def haze(s, clip, t, n):
        """ln độ sáng riêng của frame ở giây t (máy tự đổi phơi sáng, mây) tại các nút n"""
        if t is None or clip not in s.VD:
            return 0.
        v = np.interp(t, *s.VD[clip])
        if clip in s.VF:
            a, f = s.VF[clip]
            i = max(min(int(np.searchsorted(a, t)) - 1, len(a) - 2), 0)
            j = min(i + 1, len(a) - 1)
            u = float(np.clip((t - a[i]) / max(a[j] - a[i], 1e-6), 0, 1))
            v = v + (f[i][n] * (1 - u) + f[j][n] * u)
        return v

    def vign(s, nm, clip, t=None, n=np.s_[:]):
        """hệ số nhân sáng tại nút: tối góc x độ sáng clip (x độ sáng của frame ở giây t, nếu máy tự đổi phơi sáng). n: nm là phần nào của lưới"""
        if s.VG is None:
            return np.ones(nm.shape[:-1])
        V = s.V3.get(clip, s.VG)
        c = np.stack([np.clip(nm[..., k] / s.gs, 0, V.shape[1 - k] - 1 - 1e-6) for k in (0, 1)], -1)
        i = c.astype(int)
        fx, fy = c[..., 0] - i[..., 0], c[..., 1] - i[..., 1]
        x, y = i[..., 0], i[..., 1]
        return np.exp((V[y, x] * (1 - fx) + V[y, x + 1] * fx) * (1 - fy) + (V[y + 1, x] * (1 - fx) + V[y + 1,
            x + 1] * fx) * fy + s.VE.get(clip, 0.) + s.haze(clip, t, n))
    # căn chỉnh
    def ref(s, name='ref.npy'):
        p = s.work.path(name)
        k = (name, os.path.getmtime(p))
        if k not in s._ref:
            s._ref = {k: Ref(np.load(p), s.grid)}
        return s._ref[k]

    def inside(s, nm, m=20):
        return (nm[..., 0] > m) & (nm[..., 0] < s.fw - m) & (nm[..., 1] > m) & (nm[..., 1] < s.fh - m)

    def mask_nodes(s, ref):
        """mặt nạ nút sáng dùng chung cho quang trắc, xếp hạng và màu; lưỡi liềm rất mỏng thì nới ngưỡng để còn đủ nút"""
        m = ref.w > .8
        return m if m.sum() >= 20 else ref.w > .5

    def frame_q(s, q, nm, m, margin=8, least=6):
        """độ nét trung vị của một frame, chỉ tính trên nút sáng nằm trong khung hình (đĩa lớn hơn khung thì nút ngoài khung có q=0)"""
        k = m & s.inside(nm, margin)
        if k.sum() < min(least, max(int(m.sum()), 1)):
            return 0.
        return float(np.median(q[k, 0]))

    @staticmethod
    def roi(Y, nm, pad=6):
        x0, y0 = np.maximum(np.floor(nm.reshape(-1, 2).min(0)).astype(int) - pad - H, 0)
        x1, y1 = np.ceil(nm.reshape(-1, 2).max(0)).astype(int) + pad + H
        return Y[y0:max(y1, y0 + 1), x0:max(x1, x0 + 1)], nm - np.array([x0, y0])

    def canon(s, Y, nm, interp=cv2.INTER_CUBIC):
        r, n = s.roi(Y, nm)
        if min(r.shape) < 8:
            return np.zeros((s.S, s.S), np.float32)
        return cv2.remap(cv2.LUT(np.ascontiguousarray(r), s.CANON), s.grid.dense(n), None, interp, borderMode=CONST,
            borderValue=0)

    def margin(s, nm, a, b):
        """cân nặng từng nút theo khoảng cách tới mép khung: 0 khi cách dưới a px, 1 khi cách trên b px"""
        return np.clip((np.minimum(nm, np.array([s.fw - 1, s.fh - 1]) - nm).min(-1) - a) / (b - a), 0, 1)

    def mosaic(s, shots):
        """ghép các khung [(Y, clip, giây)] theo tư thế đã đo thành một mặt đĩa, cho trường hợp không khung nào chứa trọn đĩa"""
        o, w = 0, 1e-6
        for Y, i, t in shots:
            nm = s.nodes_map(i, t)
            q = s.grid.dense(s.margin(nm, 12, .12 * s.fh))
            o, w = o + q * s.canon(Y, nm), w + q
        return (o / w * (w > .01)).astype(np.float32)

    def tame(s, nm, base, w):
        """Đa thức bậc 3 chỉ đúng quanh chỗ có hoa văn để căn. Ra xa chỗ ấy (phía đêm, phần đĩa ngoài khung) nó văng đi, có khi hàng trăm px; ở đó
        lấy tư thế đo bằng SIFT (base) cộng phần lệch bậc nhất đo được ở chỗ có hoa văn"""
        k = w > .5
        e, P = nm - base, s.grid.POLY[:, [0, 1, 4]]  # 1, y, x
        v = k.ravel().astype(float)
        for _ in range(3):
            c = np.linalg.solve((P * v[:, None]).T @ P + 1e-6 * np.eye(3), (P * v[:, None]).T @ e.reshape(-1, 2))
            r = np.hypot(*(e.reshape(-1, 2) - P @ c).T)
            v = k.ravel() / (1 + (r / (2.5 * max(np.median(r[k.ravel()]), .05))) ** 2)
        far = cv2.distanceTransform((~k).astype(np.uint8), cv2.DIST_L2, 3)[..., None]
        flat = base + (P @ c).reshape(e.shape)
        if k.sum() < 30:  # mười hệ số mà chỉ có hai ba chục điểm thì phần cong là bịa
            return flat
        return np.where(far < 2.1, nm, flat + np.clip((5 - far) / 3, 0, 1) * (nm - flat))

    def align(s, Y, clip, t, ref, nm=None, iters=1):
        """-> nm (phần trơn), d (phần dư cục bộ), q. nm=None: xuất phát từ tư thế đo bằng SIFT"""
        g = s.grid
        Y2 = cv2.LUT(cv2.resize(Y, (s.fw // 2, s.fh // 2), interpolation=cv2.INTER_AREA), s.CANON)
        half = lambda m: cv2.remap(Y2, (g.dense(m, g.S // 2) + .5) * .5 - .5, None, cv2.INTER_LINEAR, borderMode=CONST,
            borderValue=0)
        base = s.nodes_map(clip, t)
        if nm is None:
            nm = base
            iters = max(iters, 3)
            # tay chạm vào máy, gió giật: tư thế nội suy giữa hai mốc SIFT có khi lệch tới gần trăm px
            Y4 = cv2.LUT(cv2.resize(Y, (s.fw // 4, s.fh // 4), interpolation=cv2.INTER_AREA), s.CANON)
            v = ref.jump(cv2.remap(Y4, (g.dense(nm, g.S // 4) + .5) * .25 - .5, None, cv2.INTER_LINEAR, borderMode=CONST, borderValue=0))
            if np.hypot(*v) > 2:
                nm = max(nm, compose(nm, np.broadcast_to(v, nm.shape)), key=lambda x: ref.agree(half(x)))
            for _ in range(3):
                dx, dy = ref.coarse(half(nm))
                if abs(dx) + abs(dy) < .3:
                    break
                nm = compose(nm, np.broadcast_to(np.array([dx, dy]), nm.shape))
        for _ in range(iters):
            w = ref.w * s.inside(nm, 12)  # phần đĩa nằm ngoài khung không có gì để căn
            d, k = ref.L2.lk(half(nm))[0], w > .5
            if k.sum() < 20:  # chỉ còn một mẩu đĩa trong khung: không đủ điểm để khớp gì hơn, chỉ dời
                nm = compose(nm, np.broadcast_to(np.median(d[k], 0), nm.shape)) if k.sum() > 3 else nm
            else:
                nm = s.tame(compose(nm, g.polyfit(d, w)), base, w)
        d, var, q = ref.fine(s.canon(Y, nm))
        return nm, wiener(d, var), q

    def limb(s):
        return Limb(s.S, s.R, s.J['sun_dir'], s.J['phase'])

    def sun_alt(s, n=0, R=0.):
        """độ cao Mặt Trời (độ) tại mỗi điểm trên đĩa, lưới n x n có bán kính đĩa R px (mặc định lưới 2x)"""
        n = n or 2 * s.S
        R = R or 2 * s.R
        a = (np.arange(n) - (n - 1) / 2) / R
        x, y = np.meshgrid(a, a)
        i, u = np.radians(s.J['phase']), np.radians(s.J['sun_dir'])
        z = np.sqrt(np.clip(1 - x * x - y * y, 0, 1))
        return np.degrees(np.arcsin(np.clip(np.sin(i) * (x * np.cos(u) + y * np.sin(u)) + z * np.cos(i), -1,
            1))).astype(np.float32)

def _moon_args(utc):
    from datetime import datetime
    T = (datetime.fromisoformat(utc) - datetime(2000, 1, 1, 12)).total_seconds() / 86400 / 36525
    return 297.8501921 + 445267.1114034 * T, 357.5291092 + 35999.0502909 * T, 134.9633964 + 477198.8675055 * T

def phase_angle(utc):
    """góc pha (độ, 0 = trăng tròn) từ giờ UTC, Meeus 48.4"""
    s = lambda x: np.sin(np.radians(x))
    D, M, P = _moon_args(utc)
    i = 180 - D - 6.289 * s(P) + 2.1 * s(M) - 1.274 * s(2 * D - P) - .658 * s(2 * D) - .214 * s(2 * P) - .11 * s(D)
    return float(abs((i + 180) % 360 - 180))

def waxing(utc):
    """1 = trăng đang lên (nắng bên phải khi bắc ở trên), -1 = đang tàn"""
    return 1 if _moon_args(utc)[0] % 360 < 180 else -1

def moon_diameter(utc):
    """đường kính góc nhìn từ tâm Trái Đất (giây cung), chuỗi khoảng cách rút gọn, sai số dưới 1%; nhìn từ mặt đất lớn hơn tối đa 1,7%"""
    c = lambda x: np.cos(np.radians(x))
    D, M, P = _moon_args(utc)
    r = 385000.6 - 20905.4 * c(P) - 3699.1 * c(2 * D - P) - 2956. * c(2 * D) - 569.9 * c(2 * P) + 246.2 * c(2 * D - 2 * P) - 204.6 * c(2 * D - M) - 170.7 * c(2 * D + P)
    return float(2 * 206264.8 * np.arcsin(1737.4 / r))

def libration(utc, sun=False):
    """bình động quang học (kinh, vĩ của điểm giữa đĩa, độ) nhìn từ tâm Trái Đất (sun: điểm có nắng ở đỉnh đầu), Meeus chương 47 và 53 rút gọn.
    Đứng ở mặt đất lệch thêm tối đa 1 độ. Kiểm trên một đêm thật: vị trí 10 miệng hố lệch trung vị 0,9% bán kính đĩa."""
    from datetime import datetime
    s, c = [lambda x, f=f: f(np.radians(x)) for f in (np.sin, np.cos)]
    D, M, P = _moon_args(utc)
    T = (datetime.fromisoformat(utc) - datetime(2000, 1, 1, 12)).total_seconds() / 86400 / 36525
    F, node = 93.2720950 + 483202.0175233 * T, 125.0445479 - 1934.1362891 * T
    I = 1.54242
    lon = 218.3164477 + 481267.88123421 * T + 6.288774 * s(P) + 1.274027 * s(2 * D - P) + .658314 * s(2 * D) + .213618 * s(2 * P) - .185116 * s(M) - .114332 * s(2 * F) + .058793 * s(2 * D - 2 * P) + .057066 * s(2 * D - M - P) + .053322 * s(2 * D + P) + .045758 * s(2 * D - M) - .040923 * s(M - P) - .03472 * s(D) - .030383 * s(M + P)
    lat = 5.128122 * s(F) + .280602 * s(P + F) + .277693 * s(P - F) + .173237 * s(2 * D - F) + .055413 * s(2 * D - P + F) + .046271 * s(2 * D - P - F) + .032573 * s(2 * D + F)
    if sun:  # đứng ở Mặt Trời nhìn Mặt Trăng, Meeus 53
        q = 280.46646 + 36000.76983 * T + 1.9146 * s(M) + .02 * s(2 * M)
        lon, lat = q + 180 + 57.296 / 389 * c(lat) * s(q - lon), lat / 389
    W = lon - node
    A = np.degrees(np.arctan2(s(W) * c(lat) * c(I) - s(lat) * s(I), c(W) * c(lat)))
    return float((A - F + 180) % 360 - 180), float(np.degrees(np.arcsin(-s(W) * c(lat) * s(I) - s(lat) * c(I))))

def sun_side(utc):
    """hướng Mặt Trời trên đĩa khi bắc ở trên (độ; 0 = phải, 90 = dưới, 180 = trái), tính từ giờ quay. Đường sáng tối không đi đúng qua hai cực:
    lưỡi liềm có thể nghiêng tới gần 10 độ"""
    l, b = np.radians(libration(utc, True))
    x, y, _ = moon_axes(libration(utc)) @ np.array([np.cos(b) * np.sin(l), np.sin(b), np.cos(b) * np.cos(l)])
    return float(np.degrees(np.arctan2(-y, x)))

def moon_axes(lib):
    """ba trục (phải, bắc, về phía người nhìn) của khung nhìn có bình động lib, viết trong hệ tọa độ gắn với Mặt Trăng"""
    l, b = np.radians(lib)
    return np.array([[np.cos(l), 0, -np.sin(l)], [-np.sin(b) * np.sin(l), np.cos(b), -np.sin(b) * np.cos(l)], [np.cos(b) * np.sin(l),
        np.sin(b), np.cos(b) * np.cos(l)]])

# vĩ độ, kinh độ thật (độ) của các miệng hố mốc
CRATERS = dict(Tycho=(-43.31, -11.36), Copernicus=(9.62, -20.08), Aristarchus=(23.73, -47.49), Kepler=(8.12, -38.01), Plato=(51.62, -9.38),
    Proclus=(16.09, 46.89), Menelaus=(16.26, 15.93), Manilius=(14.45, 9.07), Dionysius=(2.77, 17.29), Grimaldi=(-5.38, -68.36),
    Langrenus=(-8.86, 61.04), Theophilus=(-11.45, 26.28))

def crater_xy(lib):
    """{tên: (x, y)} trên đĩa bán kính 1, y hướng xuống, bắc ở trên"""
    o = {}
    for k, (a, l) in CRATERS.items():
        a, l = np.radians(a), np.radians(l)
        x, y, z = moon_axes(lib) @ np.array([np.cos(a) * np.sin(l), np.sin(a), np.cos(a) * np.cos(l)])
        if z > .12:
            o[k] = (float(x), float(-y))
    return o

def turn_moon(img, R0, lib0, lib1):
    """ảnh đĩa (tâm giữa ảnh, bán kính R0 px, bình động lib0) nhìn lại ở bình động lib1; chỗ khuất ở lib0 để bằng 0"""
    n = img.shape[0]
    a = (np.arange(n) - (n - 1) / 2) / R0
    x, y = np.meshgrid(a, a)
    z = np.sqrt(np.clip(1 - x * x - y * y, 0, 1))
    p = np.stack([x, -y, z], -1) @ moon_axes(lib1) @ moon_axes(lib0).T
    o = cv2.remap(img, (p[..., 0] * R0 + (n - 1) / 2).astype(np.float32), (-p[..., 1] * R0 + (n - 1) / 2).astype(np.float32), cv2.INTER_LINEAR,
        borderMode=CONST, borderValue=0)
    return np.where((x * x + y * y < 1) & (p[..., 2] > .06), o, 0).astype(np.float32)

# ------------------------------------------------------------------ drizzle 2x
_U = (np.arange(H) - (H - 1) / 2) / H
# nội suy tuyến tính trong ô H px quanh nút
TAPS = np.stack([np.maximum(-_U, 0), 1 - abs(_U), np.maximum(_U, 0)], 1).astype(np.float32)

def bil(a, P, b, sh):
    """giá trị lưới nút a (ô b) tại các điểm P của canvas"""
    c = np.clip((P - np.array([b[2], b[0]]) * H - (H - 1) / 2) / H, 0, np.array([sh[1] - 1, sh[0] - 1]) - 1e-6)
    i = c.astype(int)
    f = c - i
    x, y = i[..., 0], i[..., 1]
    fx, fy = f[..., :1], f[..., 1:]
    return (a[y, x] * (1 - fx) + a[y, x + 1] * fx) * (1 - fy) + (a[y + 1, x] * (1 - fx) + a[y + 1, x + 1] * fx) * fy

def tiles_at(a, r, c):
    """nội suy song tuyến lưới nút a thành các ô H x H quanh nút (r, c); ngoại suy tuyến tính ở mép (kẹp mép làm dồn pixel thành vệt)"""
    p = np.pad(a, 1, mode='reflect', reflect_type='odd').astype(np.float32)
    v = np.stack([np.stack([p[r + i, c + j] for j in range(3)], -1) for i in range(3)], 1)
    return TAPS @ v @ TAPS.T

def _fade(n, a, b):
    """hệ số 0..1 cho n pixel liên tiếp: tắt dần trong 20 px ở đầu nào bị mép khung hình cắt (a: đầu, b: cuối)"""
    x = np.arange(n) + .5
    return np.clip(np.minimum(x if a else 20., n - x if b else 20.) / 20, 0, 1).astype(np.float32) * np.ones(n, np.float32)

def drizzle(acc, L, nm, b, gain, WB, S):
    """Mỗi pixel gốc rơi vào ô gần nhất của lưới 2x, không nội suy nên không nhòe. Chỉ tính những ô có trọng số.
    L: vùng ảnh tuyến tính; nm: nút (ô b=(y0,y1,x0,x1)) -> tọa độ trong L; WB {nhóm: trọng số tại nút}; acc[nhóm]: complex64 = giá trị*w + i*w"""
    M = (2 * S) ** 2
    NY, NX = nm.shape[:2]
    h0, w0 = L.shape
    ys, xs = np.nonzero(sum(WB.values()) > 1e-3)
    if len(ys) == 0:
        return
    a0, a1, b0, b1 = max(ys.min() - 1, 0), min(ys.max() + 2, NY), max(xs.min() - 1, 0), min(xs.max() + 2, NX)
    q = nm[a0:a1, b0:b1].reshape(-1, 2)
    mn = np.floor(q.min(0)).astype(int) - 2
    mx = np.ceil(q.max(0)).astype(int) + 3
    X0, Y0 = max(mn[0], 2), max(mn[1], 2)
    nx, ny = (min(mx[0], w0 - 2) - X0) // H, (min(mx[1], h0 - 2) - Y0) // H
    if nx < 2 or ny < 2:
        return
    # Mép khung cắt ngang mặt đĩa: trọng số ở nút cách nhau 32 px nên không kịp về 0 trước mép, số khung cộng vào đổi đột ngột và để lại một vạch thẳng
    fx = _fade(nx * H, mn[0] < 2, mx[0] > w0 - 2).reshape(nx, 1, H)
    fy = _fade(ny * H, mn[1] < 2, mx[1] > h0 - 2).reshape(ny, H, 1)
    qx, qy = np.meshgrid(X0 + (H - 1) / 2 + H * np.arange(nx), Y0 + (H - 1) / 2 + H * np.arange(ny))
    q = np.stack([qx, qy], -1).astype(float)
    cy, cx = NY // 2, NX // 2
    # tỷ lệ và góc xoay chung: trung vị của các nút có trọng số. Đo từ mép này tới mép kia thì chỉ cần một nút ở mép bị văng là hỏng cả khung
    gy, gx = np.gradient(nm, H, axis=(0, 1))
    J = np.stack([np.median(gx[ys, xs], 0), np.median(gy[ys, xs], 0)], -1)
    Ji = np.linalg.inv(J)
    lo = np.array([b[2], b[0]]) * H + (H - 1) / 2
    hi = lo + np.array([NX - 1, NY - 1]) * H
    # P: bản đồ ngược, pixel gốc -> canvas (lặp điểm bất động)
    P = (q - nm[cy, cx]) @ Ji.T + np.array([b[2] + cx, b[0] + cy]) * H + (H - 1) / 2
    for _ in range(6):
        c = np.clip(P, lo, hi)
        P = P + (q - (bil(nm, c, b, (NY, NX)) + (P - c) @ J.T)) @ Ji.T
    out = ((P < lo - H / 2) | (P > hi + H / 2)).any(-1)
    keys = list(WB)
    gw = bil(np.stack([gain] + [WB[k] for k in keys], -1), P, b, (NY, NX))
    gw[out, 1:] = 0
    k3 = np.ones((3, 3), np.uint8)
    act = np.stack([cv2.dilate((gw[..., k + 1] > 1e-3).astype(np.uint8), k3) for k in range(len(keys))]) > 0
    r, c = np.nonzero(act.any(0))
    if len(r) == 0:
        return
    ix, iy = [np.rint(tiles_at(2 * P[..., k] + .5, r, c)).astype(np.int32) for k in (0, 1)]
    idx = iy * (2 * S) + ix
    idx[(ix < 0) | (iy < 0) | (ix >= 2 * S) | (iy >= 2 * S)] = M
    V = L[Y0:Y0 + ny * H, X0:X0 + nx * H].reshape(ny, H, nx, H).transpose(0, 2, 1, 3)[r, c] * tiles_at(gw[..., 0], r,
        c)
    for k, key in enumerate(keys):
        n = np.nonzero(act[k][r, c])[0]
        if len(n) == 0:
            continue
        w = np.maximum(tiles_at(gw[..., k + 1], r[n], c[n]), 0) * fy[r[n]] * fx[c[n]]
        z = np.empty(w.shape, np.complex64)
        z.real = V[n] * w
        z.imag = w
        np.add.at(acc[key], idx[n].ravel(), z.ravel())

def acc_image(z, s=.45):
    """complex (giá trị*w + i*w) -> ảnh tuyến tính"""
    g = lambda a: cv2.GaussianBlur(a, (0, 0), s)
    w = g(np.ascontiguousarray(z.imag))
    return np.where(w > 1e-3, g(np.ascontiguousarray(z.real)) / np.maximum(w, 1e-3), 0).astype(np.float32)


# ------------------------------------------------------------------ rìa sáng
class Limb:
    """Điện thoại tự làm nét nên rìa sáng có một vòng sáng giả. Đo biên thật e(góc) và hồ sơ vọt sáng E(d,góc), chia bỏ nó,
    rồi phản chiếu mặt đĩa ra ngoài biên để các bộ lọc sau không gặp bậc nhảy (không sinh ringing). Biên được trả lại bằng mask ở cuối."""
    DT = .05
    NT = 7200
    RR = np.arange(-60, 40, .25)

    def __init__(s, S, R, sun_dir, phase=90.):
        s.SZ, s.C, s.R0 = 2 * S, S - .5, 2 * R
        s.TH = np.radians(np.arange(s.NT) * s.DT)
        y, x = np.mgrid[0:s.SZ, 0:s.SZ].astype(np.float32)
        s.xx, s.yy = x - s.C, y - s.C
        s.r = np.hypot(s.xx, s.yy)
        s.t = (np.degrees(np.arctan2(s.yy, s.xx)) % 360) / s.DT
        # rìa sáng luôn nằm trong ±90 độ quanh hướng Mặt Trời. Phải tắt hẳn ở 90 độ: quá đó chỉ còn vài đỉnh núi hứng nắng,
        # phản chiếu chúng ra ngoài biên sẽ hiện thành một đường viền thứ hai ở mũi trăng
        s.delta = abs((np.arange(s.NT) * s.DT - sun_dir + 180) % 360 - 180)
        s.AW = np.clip((90 - s.delta) / 10, 0, 1)
        s.near = np.zeros(s.NT)
        if phase < 25:
            # gần trăng tròn: nửa kia của rìa cũng sáng ở những góc mà đường sáng tối chỉ còn cách rìa vài pixel
            d, c = np.radians(s.delta), np.cos(np.radians(phase))
            gap = s.R0 * (1 - c / np.sqrt(np.cos(d) ** 2 + (c * np.sin(d)) ** 2))
            s.near = np.clip((14 - gap) / 6, 0, 1)
            s.AW = np.maximum(s.AW, s.near)

    def polar(s, L, off=None):
        r = s.R0 + s.RR[None] + (0 if off is None else off[:, None])
        return cv2.remap(L, (s.C + r * np.cos(s.TH)[:, None]).astype(np.float32), (s.C + r * np.sin(s.TH)[:,
            None]).astype(np.float32), cv2.INTER_CUBIC)

    @staticmethod
    def wrap(a, q):
        p = int(4 * q) + 1
        z = np.concatenate([a[-p:], a, a[:p]])
        return cv2.GaussianBlur(z.reshape(len(z), -1).astype(np.float32), (1, 0), 0, None, q)[p:-p].reshape(a.shape)

    def tab(s, a):
        return cv2.remap(np.r_[a, a[:1]].astype(np.float32)[:, None], np.zeros_like(s.t), np.clip(s.t, 0,
            s.NT).astype(np.float32), cv2.INTER_LINEAR)

    # px 2x, dương = ngoài đĩa
    def dist(s, e):
        return (s.r - s.R0 - s.tab(e)).astype(np.float32)

    def _span(s):
        """tầm tìm rìa quanh R0 (px lưới 2x): đủ rộng cho Trăng thấp bị khí quyển ép dẹt tới ~3,5%"""
        return float(np.clip(.036 * s.R0, 14., 36.))

    def contour(s, L):
        P = s.polar(L)
        RR = s.RR
        sp = s._span()
        I = np.median(P[:, (RR > -sp - 20) & (RR < -sp - 4)], 1)
        k = np.nonzero((RR > -sp) & (RR < sp))[0]
        Q = P[:, k] / np.maximum(I[:, None], 1e-3)
        e, wide = np.zeros((2, s.NT))
        ok = (I > .1 * np.percentile(I[s.AW > .9], 50)) & (s.AW > 0)
        for i in np.nonzero(ok)[0]:
            j = np.nonzero(Q[i] > .5)[0]
            if len(j) == 0 or j[-1] >= len(k) - 1:
                ok[i] = False
                continue
            j = j[-1]
            e[i] = RR[k[j]] + .25 * (Q[i, j] - .5) / max(Q[i, j] - Q[i, j + 1], 1e-6)
            wide[i] = .25 * ((Q[i, j:] > .25).argmin() or 99) + .25 * ((Q[i, j::-1] < .75).argmin() or 99)
        # Rìa thật chuyển từ sáng sang tối trong vài px. Ở mép bóng Trái Đất hay mép phần được quay thì số đo rơi vào quầng sáng thoai thoải,
        # có khi lệch hơn chục px: bỏ. Đừng bỏ theo độ lệch không thôi, Trăng thấp bị ép dẹt lệch thật tới 3,5% bán kính
        sharp = wide < 2.5 * np.median(wide[ok]) + 2
        c = s.circle(e, ok & sharp)
        ok &= sharp | (abs(e - c) < 3)
        e = s.extend(e, ok, s.circle(e, ok))
        m = cv2.medianBlur(e.astype(np.float32)[:, None], 5)[:, 0]
        w = s.wrap(m, 60)
        m = np.where(abs(m - w) > 6, w, m)
        return s.wrap(m, 3.)

    def params(s, L, e, sec=5., lvl=.86):
        """E(d,góc) = sáng / sáng bên trong, trung vị theo cung 5 độ; d1 = mép ngoài còn tin được"""
        RR = s.RR
        P = s.polar(L, e)
        I = np.median(P[:, (RR > -20) & (RR < -10)], 1, keepdims=True)
        q = np.where(I > .08 * np.percentile(I[s.AW > .9], 80), P / np.maximum(I, 1e-3), 1.)
        n = int(sec / s.DT)
        T = np.array([np.median(q[a:a + n], 0) if s.AW[a:a + n].mean() > .02 else np.ones(len(RR)) for a in range(0,
            s.NT, n)])
        T = np.stack([np.convolve(np.r_[t[:4][::-1], t, t[-4:][::-1]], np.ones(3) / 3, 'same')[4:-4] for t in T])
        f = np.clip((RR + 14) / 5, 0, 1)
        T = T * f + (1 - f)
        T = np.concatenate([T[-1:], T, T[:1]])
        c = (np.arange(-1, len(T) - 1) + .5) * n
        E = np.stack([np.interp(np.arange(s.NT), c, T[:, j]) for j in range(len(RR))], 1).astype(np.float32)
        pk = np.argmax(np.where((RR > -9) & (RR < 2), E, 0), 1)
        d1 = np.zeros(s.NT)
        for i in range(s.NT):
            k = np.nonzero(E[i, pk[i]:] < lvl)[0]
            d1[i] = RR[pk[i] + k[0]] if len(k) else 0
        return E, s.wrap(np.minimum(cv2.medianBlur(d1.astype(np.float32)[:, None], 5)[:, 0], 0), 40) - .25

    def apply(s, L, D, E, d1):
        f = lambda x: x.astype(np.float32)
        D1, W = s.tab(d1), s.tab(s.AW)
        Em = cv2.remap(np.vstack([E, E[:1]]), f(np.clip((D - s.RR[0]) / .25, 0, len(s.RR) - 1)), f(np.clip(s.t, 0,
            s.NT)), cv2.INTER_LINEAR)
        X = L / np.maximum(np.where(D <= D1 + 1.5, Em, 1), .5)
        X = f(np.where(D > -15, W * X + (1 - W) * L, L))
        q = np.maximum(D - D1, 0)
        sc = np.where(q > 0, (s.r - 2 * q) / np.maximum(s.r, 1), 1)
        M = cv2.remap(X, f(s.C + s.xx * sc), f(s.C + s.yy * sc), cv2.INTER_CUBIC)
        far = np.clip((520 - D) / 100, 0, 1)
        return f(np.where(q > 0, (W * M + (1 - W) * L) * (far * W + (1 - W)), X))

    def circle(s, e, ok=True):
        """Đường tròn khớp vào biên thật của nửa sáng: đĩa có khi nằm lệch vài px so với tâm ảnh, hoặc to nhỏ hơn R0 một chút.
        ok: những góc đo được biên. -> độ lệch của nó so với R0 ở từng góc"""
        P = np.stack([np.ones(s.NT), np.cos(s.TH), np.sin(s.TH)], 1)
        a = s.AW * ok
        w, lit = a.copy(), a > .5
        if lit.sum() < 100:
            return np.zeros(s.NT)
        for _ in range(6):  # bền vững: núi ở rìa, hoặc cung không ai quay tới, không được kéo lệch
            c = np.linalg.solve((P * w[:, None]).T @ P + 12 * np.eye(3), (P * w[:, None]).T @ e)
            r = abs(e - P @ c)
            w = a / (1 + (r / (2.5 * max(np.median(r[lit]), .3))) ** 2)
        sp = s._span()
        return np.clip(P @ c, -sp, sp)

    def extend(s, e, ok, c):
        """Điền những góc không đo được rìa (phía đêm, trong bóng Trái Đất, cung không ai quay tới): theo đường tròn c, cộng phần lệch ở đầu gần
        nhất của cung đo được rồi tắt dần trong khoảng 25 độ, nên không để lại bậc ở chỗ nối"""
        ends = np.nonzero(ok & ~(np.roll(ok, 1) & np.roll(ok, -1)))[0]
        if not len(ends):
            return e if ok.all() else c
        r = s.wrap(ok * (e - c), 40) / (s.wrap(ok.astype(float), 40) + 1e-6)
        d = abs((np.arange(s.NT)[:, None] - ends + s.NT // 2) % s.NT - s.NT // 2)
        j = d.argmin(1)
        return np.where(ok, e, c + r[ends[j]] * np.exp(-(d[np.arange(s.NT), j] * s.DT / 25) ** 2))

    def mask(s, raw, e, sig=.9):
        """bậc mềm tại biên thật, nối ra hai cực để không để lại thềm xám ngoài rìa. Mọi khoảng cách tính từ biên đo được:
        tính từ R0 thì đĩa chỉ lệch tâm 1-2 px video là một phía của rìa bị xén và nhòe đi"""
        from math import erf
        lit = (s.delta <= 86) | (s.near > .99)
        c0 = s.wrap(s.extend(e, lit, s.circle(e, lit)), 3.)
        e = e - c0
        P = s.polar(np.ascontiguousarray(raw).astype(np.float32), c0)
        RR = s.RR
        sp_m = float(np.clip(.025 * s.R0, 12., 28.))
        k = np.nonzero((RR > -sp_m - 4) & (RR < sp_m))[0]
        e2 = np.where((s.delta <= 88) | (s.near > .99), e, np.nan)
        lim = .1 * np.percentile(np.median(P[s.delta < 60][:, (RR > -sp_m - 16) & (RR < -sp_m)], 1), 50)
        for i in np.nonzero((s.delta > 88) & (s.delta <= 115) & (s.near <= .99))[0]:
            q = P[i, k]
            pk = q[RR[k] < 3].max()
            if pk < lim or pk <= 0:
                continue
            j = np.nonzero(q > .4 * pk)[0][-1]
            if j < len(k) - 1:
                e2[i] = RR[k[j]] + .25 * (q[j] - .4 * pk) / max(q[j] - q[j + 1], 1e-6)
        ok = np.isfinite(e2)
        e2 = np.interp(np.arange(s.NT), np.nonzero(ok)[0], e2[ok], period=s.NT)
        f = cv2.medianBlur(np.clip(e2, -sp_m, sp_m).astype(np.float32)[:, None], 5)
        # Hai mũi trăng toàn núi và khe tối. Đường bao phải bắc thẳng qua khe hẹp dưới 3 độ: đi theo từng khe thì gọt luôn sườn núi sáng hai bên
        f = cv2.morphologyEx(np.concatenate([f[-99:], f, f[:99]]), cv2.MORPH_CLOSE, np.ones((61, 1), np.uint8))[99:-99]
        f = s.wrap(f[:, 0], 5.)
        r = np.clip((s.delta - 86) / 4, 0, 1) * (1 - s.near)
        D = s.dist(c0 + r * f + (1 - r) * e)
        z = np.linspace(-6, 6, 2401)
        t = np.array([.5 * (1 - erf(v / np.sqrt(2))) for v in z])
        W = s.tab(np.maximum(np.clip((114 - s.delta) / 4, 0, 1), s.near))
        return (W * np.interp(D / sig, z, t) + (1 - W) * np.interp((s.dist(c0) - 3.) / 2., z, t)).astype(np.float32)


if __name__ == '__main__':  # python moonlib.py: kiểm tra máy và bản cài
    import platform, av, PIL
    print('moon-video-stacking %s | Python %s | %s %s' % (VERSION, platform.python_version(), platform.system(), platform.release()))
    print('av %s, opencv %s, numpy %s, pillow %s' % (av.__version__, cv2.__version__, np.__version__, PIL.__version__))
    print('%d luồng CPU, RAM trống %.1f GB -> stack đĩa cỡ 1160 px bằng %d tiến trình' % (os.cpu_count() or 0, free_ram() / 2 ** 30, workers(1.2)))
    d = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets')
    lack = [f for f in ('moon_template.png', 'moon_light.png', 'tone_note20_video.npz') if not os.path.exists(os.path.join(d, f))]
    print('THIẾU FILE trong assets: %s. Hãy cài lại cả thư mục skill.' % ', '.join(lack) if lack else 'Đủ file, dùng được.')
