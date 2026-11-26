"""批次替圖庫（img/）裡缺白邊的透明貼圖補白邊。

用法（在專案根目錄，用 .venv 的 python）：
  python tools/add_white_outline.py dry-run                 只統計，不改任何檔案
  python tools/add_white_outline.py samples OUT_DIR FILE... 處理指定檔案輸出到 OUT_DIR，並產生前後對照圖
  python tools/add_white_outline.py run                     先備份全部要改的檔案並驗證，再改寫
  python tools/add_white_outline.py sheet OUT.png [N]       隨機挑 N 張已處理的圖做前後對照圖
  python tools/add_white_outline.py restore [相對路徑...]   用備份還原（不給路徑 = 全部還原）

偵測與處理邏輯在 util/outline.py，右鍵選單「補白邊」用的是同一份。
備份位置：util/outline.py 的 BACKUP_ROOT（可用環境變數 MEME_GALLERY_OUTLINE_BACKUP 改）。
"""
import collections
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from util import outline  # noqa: E402

DARK_BG = (0x2b, 0x2b, 0x2b)


def iter_library(root=outline.IMG_ROOT):
    for dirpath, _dirs, files in os.walk(root):
        for f in sorted(files):
            yield os.path.join(dirpath, f)


def is_image_name(path):
    return path.lower().endswith(('.png', '.apng', '.gif', '.jpg', '.jpeg', '.webp'))


def scan():
    manifest = outline.load_manifest()
    result = collections.defaultdict(list)
    for p in iter_library():
        if not is_image_name(p):
            result['not_image'].append(p)
            continue
        if outline.is_processed(p, manifest):
            result['already_processed'].append(p)
            continue
        status, _rgba, _stats = outline.classify(p)
        result[status].append(p)
    return result, manifest


def print_counts(result):
    total = sum(len(v) for k, v in result.items() if k != 'not_image')
    print(f'圖片總數: {total}（另有非圖片檔 {len(result.get("not_image", []))} 個，不處理）')
    labels = [
        ('needs', '需要補白邊'),
        ('already_light_edge', '已有白邊'),
        ('already_processed', '先前已補過'),
        ('opaque', '不透明（JPEG／無透明 PNG）'),
        ('animated', '動態圖（GIF／APNG／WebP），跳過'),
        ('unsupported_format', '格式不處理（GIF 靜態、JPEG 等）'),
        ('empty', '幾乎全透明'),
        ('error', '讀取失敗'),
    ]
    for key, label in labels:
        print(f'  {label}: {len(result.get(key, []))}')


def contact_sheet(pairs, out_path, cell=200, cols=4):
    """pairs: [(標題, 處理前 RGBA, 處理後 RGBA)]，在深色底上左右並排。"""
    pad = 10
    pair_w = cell * 2 + pad * 3
    rows = (len(pairs) + cols - 1) // cols
    W = cols * pair_w + pad
    H = rows * (cell + 30 + pad) + pad
    sheet = Image.new('RGB', (W, H), DARK_BG)
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype('msjh.ttc', 13)
    except OSError:
        font = ImageFont.load_default()
    for i, (title, before, after) in enumerate(pairs):
        cx = (i % cols) * pair_w + pad
        cy = (i // cols) * (cell + 30 + pad) + pad
        for j, im in enumerate((before, after)):
            im = im.copy()
            im.thumbnail((cell, cell), Image.LANCZOS)
            x = cx + j * (cell + pad) + (cell - im.width) // 2
            y = cy + (cell - im.height) // 2
            sheet.paste(im, (x, y), im)
        draw.text((cx, cy + cell + 6), title[-40:], fill=(200, 200, 200), font=font)
    sheet.save(out_path)


def cmd_dry_run():
    result, _ = scan()
    print_counts(result)
    for key in ('animated', 'error'):
        for p in result.get(key, []):
            print(f'  [{key}] {outline.rel_key(p)}')


def cmd_samples(out_dir, files):
    os.makedirs(out_dir, exist_ok=True)
    pairs = []
    for p in files:
        status, rgba, stats = outline.classify(p)
        print(f'{status:20s} {stats} {p}')
        if status == 'needs':
            out, info = outline.add_outline(rgba)
            print('   ', info)
            out.save(os.path.join(out_dir, os.path.basename(os.path.dirname(p)) + '__' + os.path.basename(p)))
            pairs.append((os.path.basename(p), rgba, out))
        elif status == 'already_light_edge':
            im = Image.open(p).convert('RGBA')
            pairs.append(('(已有白邊) ' + os.path.basename(p), im, im))
    contact_sheet(pairs, os.path.join(out_dir, 'samples-before-after.png'))
    print('對照圖:', os.path.join(out_dir, 'samples-before-after.png'))


def cmd_run():
    result, manifest = scan()
    print_counts(result)
    targets = result.get('needs', [])
    if not targets:
        print('沒有需要處理的檔案')
        return
    # 1. 先備份全部要改的檔案
    print(f'備份 {len(targets)} 個檔案到 {outline.BACKUP_ROOT} ...')
    shas = {}
    for p in targets:
        sha = outline.sha256_file(p)
        outline.backup_file(p, sha)
        shas[p] = sha
    # 2. 驗證備份（數量 + 大小）
    ok = 0
    total_bytes = 0
    for p in targets:
        rel = 'originals/' + outline.rel_key(p)
        b = os.path.join(outline.BACKUP_ROOT, rel)
        if not os.path.exists(b) or os.path.getsize(b) != os.path.getsize(p):
            # 可能因同名舊備份而改存帶雜湊的檔名
            stem, ext = os.path.splitext(rel)
            b = f'{os.path.join(outline.BACKUP_ROOT, stem)}.{shas[p][:8]}{ext}'
        if os.path.exists(b) and os.path.getsize(b) == os.path.getsize(p):
            ok += 1
            total_bytes += os.path.getsize(b)
    print(f'備份驗證: {ok}/{len(targets)} 個檔案大小相符，共 {total_bytes} bytes')
    if ok != len(targets):
        print('備份驗證失敗，停止，未改寫任何檔案')
        sys.exit(2)
    # 3. 改寫
    done = collections.Counter()
    padded = []
    for i, p in enumerate(targets, 1):
        try:
            status, info = outline.process_file(p, manifest)
        except Exception as e:  # 單張失敗不影響其他張
            status, info = 'error', {'error': str(e)}
            print(f'  [error] {outline.rel_key(p)}: {e}')
        done[status] += 1
        if status == 'ok' and any(info.get('padding', [])):
            padded.append((outline.rel_key(p), info['padding']))
        if i % 200 == 0:
            outline.save_manifest(manifest)
            print(f'  {i}/{len(targets)}')
    outline.save_manifest(manifest)
    print('結果:', dict(done))
    print(f'畫布有加大（白邊會被裁到）: {len(padded)} 張')
    for rel, pad in padded[:20]:
        print(f'  {rel} 左上右下 +{pad}')


def cmd_sheet(out_path, n=20):
    manifest = outline.load_manifest()
    keys = list(manifest['files'])
    random.seed(20261126)
    pick = random.sample(keys, min(n, len(keys)))
    pairs = []
    for rel in pick:
        entry = manifest['files'][rel]
        before = Image.open(os.path.join(outline.BACKUP_ROOT, entry['backup'])).convert('RGBA')
        after = Image.open(os.path.join(outline.IMG_ROOT, rel)).convert('RGBA')
        pairs.append((rel, before, after))
    contact_sheet(pairs, out_path)
    print('對照圖:', out_path)


def cmd_restore(rels):
    manifest = outline.load_manifest()
    keys = rels or list(manifest['files'])
    n = 0
    for rel in keys:
        if outline.restore_file(os.path.join(outline.IMG_ROOT, rel), manifest):
            n += 1
        else:
            print(f'  找不到備份: {rel}')
    outline.save_manifest(manifest)
    print(f'已還原 {n} 個檔案')


def main(argv):
    if not argv:
        print(__doc__)
        return
    cmd, args = argv[0], argv[1:]
    if cmd == 'dry-run':
        cmd_dry_run()
    elif cmd == 'samples':
        cmd_samples(args[0], args[1:])
    elif cmd == 'run':
        cmd_run()
    elif cmd == 'sheet':
        cmd_sheet(args[0], int(args[1]) if len(args) > 1 else 20)
    elif cmd == 'restore':
        cmd_restore(args)
    else:
        print(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
