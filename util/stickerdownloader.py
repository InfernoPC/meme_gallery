# stickerdownloader.py
try:
    from PyQt6.QtCore import QObject, pyqtSignal
except ImportError:  # 允許在無 PyQt6 的純邏輯單元測試環境匯入 helper
    class QObject:
        def __init__(self, *args, **kwargs):
            pass

    def pyqtSignal(*args, **kwargs):
        return None
import os
import re
import requests
from urllib.parse import urlparse

LINE_PRODUCT_RE = re.compile(r"^https://store\.line\.me/stickershop/product/(\d+)")
META_URL_TEMPLATE = "https://stickershop.line-scdn.net/stickershop/v1/product/{product_id}/android/productInfo.meta"
STICKER_URL_TEMPLATE = "https://stickershop.line-scdn.net/stickershop/v1/sticker/{sticker_id}/android/{filename}"
USER_AGENT = "Mozilla/5.0"


def extract_product_id(url: str) -> str | None:
    """從 LINE 貼圖商店網址取出數字 product id，不符合格式時回傳 None。"""
    if not url:
        return None
    m = LINE_PRODUCT_RE.match(url.strip())
    return m.group(1) if m else None


def parse_product_meta(meta: dict) -> tuple[str, list[str]]:
    """解析 productInfo.meta，回傳 (標題, 依序排列的貼圖圖片網址清單)。"""
    titles = meta.get("title") or {}
    if isinstance(titles, dict):
        title = (titles.get("zh_TW") or titles.get("en") or "").strip() or "LineSticker"
    else:
        title = str(titles).strip() or "LineSticker"

    res_type = str(meta.get("stickerResourceType") or "").upper()
    has_anim = bool(meta.get("hasAnimation"))

    if res_type.startswith("POPUP"):
        filename = "sticker_popup.png"
    elif has_anim:
        filename = "sticker_animation.png"
    else:
        filename = "sticker.png"

    urls: list[str] = []
    for item in meta.get("stickers") or []:
        sid = item.get("id") if isinstance(item, dict) else None
        if sid is None:
            continue
        urls.append(STICKER_URL_TEMPLATE.format(sticker_id=sid, filename=filename))
    return title, urls


class StickerDownloader(QObject):
    progress = pyqtSignal(str, str, int)   # (msg, type, timeout)
    finished = pyqtSignal(str)             # emit 存放資料夾路徑
    done = pyqtSignal()                    # 無論成功、中斷、失敗都觸發，供 UI 恢復按鈕狀態

    def __init__(self, url, target_folder):
        super().__init__()
        self.url = url
        self.target_folder = target_folder
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def run(self):
        try:
            product_id = extract_product_id(self.url)
            if not product_id:
                self.progress.emit('[Line 貼圖] 請輸入正確的 Line 貼圖網址', 'error', 2000)
                return

            meta_url = META_URL_TEMPLATE.format(product_id=product_id)
            resp = requests.get(meta_url, headers={"User-Agent": USER_AGENT}, timeout=15)
            if resp.status_code != 200:
                self.progress.emit(f'[Line 貼圖] 下載貼圖資訊失敗: {resp.status_code}', 'error', 2000)
                return

            meta = resp.json()
            title, img_urls = parse_product_meta(meta)
            if not img_urls:
                self.progress.emit('[Line 貼圖] 找不到貼圖圖片', 'error', 2000)
                return

            safe_title = re.sub(r'[\\/:*?"<>|]', '_', title).strip() or "LineSticker"
            save_dir = os.path.join(self.target_folder, safe_title)
            os.makedirs(save_dir, exist_ok=True)

            total = len(img_urls)
            downloaded = 0
            for i, img_url in enumerate(img_urls, 1):
                if self._cancelled:
                    self.progress.emit(f'[Line 貼圖] 已中斷，已下載 {downloaded}/{total} 張', 'info', 5000)
                    if downloaded > 0:
                        self.finished.emit(save_dir)
                    return

                ext = os.path.splitext(urlparse(img_url).path)[1] or '.png'
                fname = f'line_sticker_{i:02d}{ext}'
                out_path = os.path.join(save_dir, fname)

                try:
                    self.progress.emit(f'[Line 貼圖] {safe_title} 處理中 {i}/{total}', 'info', 0)
                    img_resp = requests.get(img_url, headers={"User-Agent": USER_AGENT}, timeout=15)
                    img_resp.raise_for_status()
                    with open(out_path, 'wb') as f:
                        f.write(img_resp.content)
                    downloaded += 1
                except Exception as e:
                    self.progress.emit(f'[Line 貼圖] 下載失敗: {img_url} {e}', 'error', 2000)

            lnk_path = os.path.join(save_dir, f'{safe_title}.lnk')
            try:
                with open(lnk_path, 'w', encoding='utf-8') as f:
                    for url in img_urls:
                        f.write(url + '\n')
            except Exception as e:
                self.progress.emit(f'[Line 貼圖] .lnk 檔案儲存失敗: {e}', 'error', 2000)

            self.progress.emit(f'[Line 貼圖] {safe_title} 下載完成，共 {downloaded} 張', 'info', 5000)
            self.finished.emit(save_dir)

        except Exception as e:
            self.progress.emit(f'[Line 貼圖] 發生錯誤: {e}', 'error', 2000)
        finally:
            self.done.emit()
