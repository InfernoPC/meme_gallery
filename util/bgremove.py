"""邊界連通同色 flood-fill 去背。

只挖除與畫布邊界相連、顏色落在容差內的背景區域，被包圍在角色內部的
同色像素（例如白色毛髮、眼白）不會被誤刪。若邊界顏色本身不夠一致
（照片、漸層、動畫截圖等複雜背景），則拒絕處理，避免破壞圖片。
"""
from collections import Counter, deque
from PIL import Image

TOLERANCE = 24
MIN_BORDER_UNIFORMITY = 0.85
ALREADY_TRANSPARENT_RATIO = 0.5
MAX_REMOVED_RATIO = 0.98


def _color_dist(a, b):
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2) ** 0.5


def _border_coords(w, h):
    for x in range(w):
        yield (x, 0)
        yield (x, h - 1)
    for y in range(1, h - 1):
        yield (0, y)
        yield (w - 1, y)


STATUS_MESSAGES = {
    'already_transparent': '這張圖片已經去背過了',
    'not_solid_background': '背景不是純色，無法自動去背',
    'no_background_found': '找不到可去背的邊界背景色',
    'too_much_removed': '去背範圍過大，可能誤判整張圖片，已取消',
    'unsupported_animation': '動態圖片（GIF/APNG）不支援去背',
}


def compute_removal(path, tolerance=TOLERANCE):
    """回傳 (status, im)。im 為去背後尚未落地存檔的 PIL Image (RGBA)，
    status 非 'ok' 時 im 為 None。status 為以下之一：
    ok / already_transparent / not_solid_background / no_background_found /
    too_much_removed / unsupported_animation
    """
    im = Image.open(path)
    if getattr(im, "n_frames", 1) > 1:
        return "unsupported_animation", None

    im = im.convert("RGBA")
    w, h = im.size
    px = im.load()
    border = list(_border_coords(w, h))
    if not border:
        return "no_background_found", None

    transparent = sum(1 for (x, y) in border if px[x, y][3] < 10)
    if transparent / len(border) >= ALREADY_TRANSPARENT_RATIO:
        return "already_transparent", None

    buckets = Counter()
    samples = {}
    for (x, y) in border:
        r, g, b, _ = px[x, y]
        key = (r // 8, g // 8, b // 8)
        buckets[key] += 1
        samples.setdefault(key, (r, g, b))
    top_key, _ = buckets.most_common(1)[0]
    bg_color = samples[top_key]

    matches = sum(1 for (x, y) in border if _color_dist(px[x, y][:3], bg_color) <= tolerance)
    if matches / len(border) < MIN_BORDER_UNIFORMITY:
        return "not_solid_background", None

    visited = bytearray(w * h)
    q = deque()
    for (x, y) in border:
        idx = y * w + x
        if not visited[idx] and _color_dist(px[x, y][:3], bg_color) <= tolerance:
            visited[idx] = 1
            q.append((x, y))

    removed = 0
    while q:
        x, y = q.popleft()
        removed += 1
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = x + dx, y + dy
            if 0 <= nx < w and 0 <= ny < h:
                nidx = ny * w + nx
                if not visited[nidx]:
                    r, g, b, _ = px[nx, ny]
                    if _color_dist((r, g, b), bg_color) <= tolerance:
                        visited[nidx] = 1
                        q.append((nx, ny))

    if removed == 0:
        return "no_background_found", None
    total = w * h
    if removed / total > MAX_REMOVED_RATIO:
        return "too_much_removed", None

    for y in range(h):
        for x in range(w):
            if visited[y * w + x]:
                r, g, b, _ = px[x, y]
                px[x, y] = (r, g, b, 0)

    return "ok", im
