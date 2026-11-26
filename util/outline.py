"""替透明背景貼圖補白邊（白色描邊）。

Teams 改成深色背景後，黑色線稿、黑字直接畫在透明背景上的貼圖會看不清楚。
這裡把不透明區域往外擴張一圈當成白色底，再把原圖疊在上面，效果跟
LINE 貼圖常見的「白邊」一樣。

批次腳本（tools/add_white_outline.py）與右鍵選單「補白邊」共用這個模組，
偵測條件、參數、備份與冪等（同一張不會被描兩次）都在這裡。

備份與紀錄：
- 原圖備份在 BACKUP_ROOT/originals/<相對 img/ 的路徑>，不在圖庫掃描範圍內，
  已存在的備份永遠不覆寫（內容不同時另存成帶雜湊的檔名）。
- BACKUP_ROOT/outline-manifest.json 記錄每張處理過的圖：原圖與輸出的 sha256、
  備份位置、參數。輸出的 sha256 相同就視為已處理，不會再描一次。
"""
import datetime
import hashlib
import json
import os
import shutil

from PIL import Image, ImageChops, ImageDraw, ImageFilter

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMG_ROOT = os.path.join(APP_DIR, 'img')
# 放在專案資料夾外面（與 meme-gallery 同層），不會被 git 或圖庫掃到
BACKUP_ROOT = os.environ.get(
    'MEME_GALLERY_OUTLINE_BACKUP',
    os.path.join(os.path.dirname(APP_DIR), 'meme-gallery-backup'),
)
MANIFEST_NAME = 'outline-manifest.json'

SUPPORTED_EXTS = ('.png', '.apng', '.webp')

# 白邊寬度 = 長邊 * RADIUS_RATIO（參考圖 259x224 的白邊約 5～6 px）
RADIUS_RATIO = 0.022
MIN_RADIUS = 2
MAX_RADIUS = 14
# 不透明的判定門檻（alpha 0～255）
ALPHA_SOLID = 128
# 透明像素少於這個比例就當成不透明圖片
MIN_TRANSPARENT_RATIO = 0.02
# 邊緣（貼著透明處的不透明像素）亮色比例達到這個值，就當成已經有白邊
LIGHT_EDGE_RATIO = 0.9
LIGHT_LUMA = 200
# 擴張後仍被包住的小透明洞（面積 <= HOLE_FACTOR * r^2）填成白色，大的洞保留
HOLE_FACTOR = 4
# 白邊外緣的柔化程度（GaussianBlur 半徑，px）
SOFTNESS = 0.6

STATUS_MESSAGES = {
    'ok': '已補白邊',
    'unsupported_format': '只處理 PNG／WebP，這個格式不處理',
    'animated': '動態圖片不處理',
    'opaque': '這張圖片沒有透明背景，不需要白邊',
    'already_light_edge': '這張圖片邊緣已經是白色，不需要再補',
    'already_processed': '這張圖片已經補過白邊了',
    'empty': '這張圖片幾乎全透明，不處理',
    'error': '讀取圖片失敗',
}


# ---------- 影像處理 ----------

def radius_for(size):
    r = round(max(size) * RADIUS_RATIO)
    return max(MIN_RADIUS, min(MAX_RADIUS, r))


def _luma(r, g, b):
    return (r * 299 + g * 587 + b * 114) // 1000


def edge_stats(rgba):
    """回傳 (邊緣像素數, 亮色比例, 透明比例)。邊緣 = 不透明且上下左右任一鄰居透明。"""
    w, h = rgba.size
    alpha = rgba.getchannel('A')
    solid = alpha.point(lambda v: 255 if v >= ALPHA_SOLID else 0)
    # 透明區往外擴 1 px（十字形），與不透明區的交集就是邊緣
    clear = ImageChops.invert(solid)
    pad = Image.new('L', (w + 2, h + 2), 255)  # 畫布外視為透明
    pad.paste(clear, (1, 1))
    grown = clear
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        grown = ImageChops.lighter(grown, pad.crop((1 + dx, 1 + dy, 1 + dx + w, 1 + dy + h)))
    edge = ImageChops.multiply(solid, grown)
    # 亮色像素遮罩
    luma = rgba.convert('RGB').convert('L')
    light = luma.point(lambda v: 255 if v >= LIGHT_LUMA else 0)
    edge_n = edge.histogram()[255]
    light_n = ImageChops.multiply(edge, light).histogram()[255]
    transparent_n = sum(alpha.histogram()[:ALPHA_SOLID])
    return edge_n, (light_n / edge_n if edge_n else 0.0), transparent_n / (w * h)


def _dilate(alpha, r):
    """以半徑 r 的圓形結構元素擴張灰階 alpha（取最大值，保留原本的抗鋸齒）。
    alpha 已預先在四周留了足夠空白，不會被裁到。"""
    w, h = alpha.size
    # 先做各寬度的水平擴張 hk（k = 0..r）
    horiz = [alpha]
    cur = alpha
    for k in range(1, r + 1):
        left = Image.new('L', (w, h), 0)
        left.paste(alpha.crop((k, 0, w, h)), (0, 0))
        right = Image.new('L', (w, h), 0)
        right.paste(alpha.crop((0, 0, w - k, h)), (k, 0))
        cur = ImageChops.lighter(cur, ImageChops.lighter(left, right))
        horiz.append(cur)
    out = Image.new('L', (w, h), 0)
    for dy in range(-r, r + 1):
        half = int((r * r - dy * dy) ** 0.5 + 0.5)
        src = horiz[min(half, r)]
        shifted = Image.new('L', (w, h), 0)
        if dy >= 0:
            shifted.paste(src.crop((0, 0, w, h - dy)), (0, dy))
        else:
            shifted.paste(src.crop((0, -dy, w, h)), (0, 0))
        out = ImageChops.lighter(out, shifted)
    return out


def _fill_small_holes(mask, max_area):
    """mask 為 0/255。把沒有連到畫布邊界、面積 <= max_area 的透明洞填成 255。"""
    w, h = mask.size
    pad = Image.new('L', (w + 2, h + 2), 0)
    pad.paste(mask, (1, 1))
    ImageDraw.floodfill(pad, (0, 0), 128)  # 外部背景標成 128
    inner = pad.crop((1, 1, w + 1, h + 1))
    if inner.histogram()[0] == 0:
        return mask, 0
    # 逐一找出洞（值 0 的連通區），小的填 255，大的標回 0
    px = inner.load()
    filled = 0
    for y in range(h):
        for x in range(w):
            if px[x, y] == 0:
                before = inner.histogram()[0]
                ImageDraw.floodfill(inner, (x, y), 200)
                area = before - inner.histogram()[0]
                if area <= max_area:
                    ImageDraw.floodfill(inner, (x, y), 255)
                    filled += area
                else:
                    ImageDraw.floodfill(inner, (x, y), 64)  # 大洞，保留透明
    result = inner.point(lambda v: 255 if v == 255 else 0)
    return result, filled


def add_outline(rgba, r=None):
    """回傳 (新圖 RGBA, info)。info 含 radius、padding、filled_holes_px。"""
    w, h = rgba.size
    if r is None:
        r = radius_for((w, h))
    alpha = rgba.getchannel('A')
    bbox = alpha.point(lambda v: 255 if v >= 16 else 0).getbbox()
    # 白邊會超出畫布時，最小限度地加大畫布
    m = r + 1
    pad_l = max(0, m - bbox[0]) if bbox else 0
    pad_t = max(0, m - bbox[1]) if bbox else 0
    pad_r = max(0, m - (w - bbox[2])) if bbox else 0
    pad_b = max(0, m - (h - bbox[3])) if bbox else 0
    nw, nh = w + pad_l + pad_r, h + pad_t + pad_b
    base = Image.new('RGBA', (nw, nh), (0, 0, 0, 0))
    base.paste(rgba, (pad_l, pad_t))

    # 在比 r 更大的暫存畫布上擴張，避免邊界效應
    work = Image.new('L', (nw + 2 * m, nh + 2 * m), 0)
    work.paste(base.getchannel('A'), (m, m))
    grown = _dilate(work, r)
    # 小洞填白
    solid = grown.point(lambda v: 255 if v >= ALPHA_SOLID else 0)
    filled_mask, filled_px = _fill_small_holes(solid, HOLE_FACTOR * r * r)
    grown = ImageChops.lighter(grown, filled_mask)
    # 外緣稍微柔化，跟參考圖一樣有抗鋸齒（白底在原圖下面，只有外緣看得到）
    grown = grown.filter(ImageFilter.GaussianBlur(SOFTNESS))
    grown = grown.crop((m, m, m + nw, m + nh))

    under = Image.new('RGBA', (nw, nh), (255, 255, 255, 0))
    under.putalpha(grown)
    out = Image.alpha_composite(under, base)
    return out, {
        'radius': r,
        'padding': [pad_l, pad_t, pad_r, pad_b],
        'filled_holes_px': filled_px,
    }


# ---------- 偵測 ----------

def classify(path):
    """回傳 (status, rgba 或 None, stats)。status 為 'needs' 或 STATUS_MESSAGES 中的跳過原因。"""
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTS:
        if ext == '.gif':
            try:
                with Image.open(path) as g:
                    if getattr(g, 'n_frames', 1) > 1:
                        return 'animated', None, {}
            except Exception:
                pass
        return 'unsupported_format', None, {}
    try:
        im = Image.open(path)
        if getattr(im, 'is_animated', False) or getattr(im, 'n_frames', 1) > 1:
            return 'animated', None, {}
        im.load()
        has_alpha = im.mode in ('RGBA', 'LA', 'PA') or 'transparency' in im.info
        if not has_alpha:
            return 'opaque', None, {}
        rgba = im.convert('RGBA')  # P + tRNS、LA 等都會正確轉成 RGBA
    except Exception as e:
        return 'error', None, {'error': str(e)}
    edge_n, light, transp = edge_stats(rgba)
    stats = {'edge_px': edge_n, 'light_edge_ratio': round(light, 3), 'transparent_ratio': round(transp, 3)}
    if transp < MIN_TRANSPARENT_RATIO:
        return 'opaque', None, stats
    if edge_n == 0 or transp > 0.995:
        return 'empty', None, stats
    if light >= LIGHT_EDGE_RATIO:
        return 'already_light_edge', None, stats
    return 'needs', rgba, stats


# ---------- 備份、紀錄、存檔 ----------

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def rel_key(path, img_root=IMG_ROOT):
    rel = os.path.relpath(os.path.abspath(path), os.path.abspath(img_root))
    if rel.startswith('..'):
        raise ValueError(f'不在圖庫內：{path}')
    return rel.replace('\\', '/')


def manifest_path(backup_root=BACKUP_ROOT):
    return os.path.join(backup_root, MANIFEST_NAME)


def load_manifest(backup_root=BACKUP_ROOT):
    p = manifest_path(backup_root)
    if not os.path.exists(p):
        return {'version': 1, 'files': {}}
    with open(p, encoding='utf-8') as f:
        return json.load(f)


def save_manifest(manifest, backup_root=BACKUP_ROOT):
    os.makedirs(backup_root, exist_ok=True)
    p = manifest_path(backup_root)
    tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def is_processed(path, manifest, img_root=IMG_ROOT):
    entry = manifest['files'].get(rel_key(path, img_root))
    return bool(entry) and os.path.exists(path) and sha256_file(path) == entry.get('out_sha256')


def backup_file(path, orig_sha, backup_root=BACKUP_ROOT, img_root=IMG_ROOT):
    """複製原圖到備份區並驗證，回傳備份的相對路徑（相對 backup_root）。
    已存在且內容相同的備份直接沿用；內容不同時另存成帶雜湊的檔名，永不覆寫。"""
    rel = rel_key(path, img_root)
    dst_rel = 'originals/' + rel
    dst = os.path.join(backup_root, dst_rel)
    if os.path.exists(dst):
        if sha256_file(dst) == orig_sha:
            return dst_rel
        stem, ext = os.path.splitext(rel)
        dst_rel = f'originals/{stem}.{orig_sha[:8]}{ext}'
        dst = os.path.join(backup_root, dst_rel)
        if os.path.exists(dst) and sha256_file(dst) == orig_sha:
            return dst_rel
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(path, dst)
    if os.path.getsize(dst) != os.path.getsize(path) or sha256_file(dst) != orig_sha:
        raise IOError(f'備份驗證失敗：{dst}')
    return dst_rel


def _save_like(out, path, src_format):
    """保留檔名與格式（PNG 存成 RGBA PNG；WebP 存無損 WebP）。先寫暫存檔再取代。"""
    fmt = (src_format or 'PNG').upper()
    tmp = path + '.outline-tmp'
    if fmt == 'WEBP':
        out.save(tmp, format='WEBP', lossless=True)
    else:
        out.save(tmp, format='PNG', optimize=True)
    os.replace(tmp, path)


def process_file(path, manifest, backup_root=BACKUP_ROOT, img_root=IMG_ROOT, write=True):
    """處理單一檔案。回傳 (status, info)。status == 'ok' 表示已改寫（write=False 時只算不寫）。
    呼叫端負責在之後呼叫 save_manifest。"""
    path = os.path.abspath(path)
    if is_processed(path, manifest, img_root):
        return 'already_processed', {}
    status, rgba, stats = classify(path)
    if status != 'needs':
        return status, stats
    with Image.open(path) as im:
        src_format = im.format
    out, info = add_outline(rgba)
    info.update(stats)
    if not write:
        return 'ok', info
    orig_sha = sha256_file(path)
    backup_rel = backup_file(path, orig_sha, backup_root, img_root)
    _save_like(out, path, src_format)
    manifest['files'][rel_key(path, img_root)] = {
        'backup': backup_rel,
        'orig_sha256': orig_sha,
        'out_sha256': sha256_file(path),
        'radius': info['radius'],
        'padding': info['padding'],
        'filled_holes_px': info['filled_holes_px'],
        'time': datetime.datetime.now().isoformat(timespec='seconds'),
    }
    info['backup'] = os.path.join(backup_root, backup_rel)
    return 'ok', info


def backup_for(path, manifest, backup_root=BACKUP_ROOT, img_root=IMG_ROOT):
    """有可還原的備份時回傳備份的絕對路徑，否則 None。"""
    try:
        entry = manifest['files'].get(rel_key(path, img_root))
    except ValueError:
        return None
    if not entry:
        return None
    p = os.path.join(backup_root, entry['backup'])
    return p if os.path.exists(p) else None


def restore_file(path, manifest, backup_root=BACKUP_ROOT, img_root=IMG_ROOT):
    """用備份蓋回原圖並移除紀錄（備份檔保留）。回傳 True/False。"""
    src = backup_for(path, manifest, backup_root, img_root)
    if not src:
        return False
    tmp = os.path.abspath(path) + '.restore-tmp'
    shutil.copyfile(src, tmp)
    os.replace(tmp, path)
    manifest['files'].pop(rel_key(path, img_root), None)
    return True
