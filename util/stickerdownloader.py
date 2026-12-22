# stickerdownloader.py
from __future__ import annotations  # 讓 `str | None` 註記相容 Python 3.8／3.9

try:
    from PyQt6.QtCore import QObject, pyqtSignal
except ImportError:  # 允許在無 PyQt6 的純邏輯單元測試環境匯入 helper
    class QObject:
        def __init__(self, *args, **kwargs):
            pass

    def pyqtSignal(*args, **kwargs):
        return None

import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
import os
import re
import threading
import requests
from urllib.parse import urlparse

LINE_PRODUCT_RE = re.compile(r"^https://store\.line\.me/stickershop/product/(\d+)")
META_URL_TEMPLATE = "https://stickershop.line-scdn.net/stickershop/v1/product/{product_id}/android/productInfo.meta"
STICKER_URL_TEMPLATE = "https://stickershop.line-scdn.net/stickershop/v1/sticker/{sticker_id}/android/{filename}"
USER_AGENT = "Mozilla/5.0"

DEFAULT_OLLAMA_MODEL = "qwen3.5:9b"
OLLAMA_BASE_URL = "http://localhost:11434"
WINDOWS_RESERVED_NAMES = frozenset({
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
})
OCR_PROMPT = (
    "請辨識這張貼圖圖片上的主要文字（包含直排或手寫字），"
    "只回覆辨識到的文字本身，不要加任何標點符號、引號或解釋；"
    "若圖片中沒有文字，請回覆空白。"
)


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


def sanitize_sticker_name(text: str, max_len: int = 15) -> str:
    """只保留中文與英數並取前 max_len 字；若為空白或 Windows 保留檔名則回傳空字串。"""
    if not text:
        return ""
    cleaned = "".join(re.findall(r"[\u4e00-\u9fffA-Za-z0-9]+", str(text)))[:max_len]
    if not cleaned or cleaned.upper() in WINDOWS_RESERVED_NAMES:
        return ""
    return cleaned


def ollama_status(model: str = DEFAULT_OLLAMA_MODEL, base_url: str = OLLAMA_BASE_URL) -> tuple[bool, str]:
    """檢查本機 Ollama 服務與指定模型是否就緒。"""
    try:
        resp = requests.get(f"{base_url.rstrip('/')}/api/tags", timeout=3)
        resp.raise_for_status()
        data = resp.json()
    except Exception:
        return False, "無法連線到本機 Ollama (localhost:11434)"

    models = [m.get("name", "") for m in (data.get("models") or []) if isinstance(m, dict)]
    target = (model or DEFAULT_OLLAMA_MODEL).strip()
    # Ollama 會把沒寫 tag 的名稱視為 :latest，同系列的其他 tag 不能算就緒
    if target in models or f"{target}:latest" in models:
        return True, ""
    similar = [m for m in models if m.split(":")[0] == target]
    if similar:
        return False, f"找不到模型 {target}，請填完整名稱，例如 {similar[0]}"
    return False, f"找不到模型 {target}"


def ocr_chinese(image_path: str, model: str = DEFAULT_OLLAMA_MODEL, base_url: str = OLLAMA_BASE_URL) -> str:
    """將貼圖送給本機 Ollama 視覺模型辨識文字，回傳清理後的檔名（不含副檔名）。"""
    try:
        with open(image_path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("ascii")
        resp = requests.post(
            f"{base_url.rstrip('/')}/api/generate",
            json={
                "model": model,
                "prompt": OCR_PROMPT,
                "images": [b64],
                "stream": False,
            },
            timeout=60,
        )
        resp.raise_for_status()
        raw = (resp.json() or {}).get("response", "")
        return sanitize_sticker_name(raw)
    except Exception:
        return ""


class StickerDownloader(QObject):
    progress = pyqtSignal(str, str, int)   # (msg, type, timeout)
    finished = pyqtSignal(str)             # emit 存放資料夾路徑
    renamed = pyqtSignal(str, str)         # AI 命名改檔名後觸發 (舊路徑, 新路徑)，供 UI 就地更新
    done = pyqtSignal()                    # 無論成功、中斷、失敗都觸發，供 UI 恢復按鈕狀態

    def __init__(self, url, target_folder, use_ollama=False, ollama_model=DEFAULT_OLLAMA_MODEL):
        super().__init__()
        self.url = url
        self.target_folder = target_folder
        self.use_ollama = bool(use_ollama)
        self.ollama_model = (ollama_model or DEFAULT_OLLAMA_MODEL).strip() or DEFAULT_OLLAMA_MODEL
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def run(self):
        try:
            product_id = extract_product_id(self.url)
            if not product_id:
                self.progress.emit('[Line 貼圖] 請輸入正確的 Line 貼圖網址', 'error', 2000)
                return

            ocr_active = False
            if self.use_ollama:
                ok, reason = ollama_status(self.ollama_model)
                if ok:
                    ocr_active = True
                else:
                    self.progress.emit(f'[Line 貼圖] Ollama 未就緒（{reason}），改用流水號命名', 'info', 4000)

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
            rename_lock = threading.Lock()
            used_names: set[str] = set()
            ocr_futures = []

            def _rename_task(src_path: str, ext: str) -> bool:
                if self._cancelled or not os.path.isfile(src_path):
                    return False
                label = ocr_chinese(src_path, self.ollama_model)
                if not label or self._cancelled:
                    return False
                with rename_lock:
                    key = label.lower()
                    if key in used_names:
                        return False
                    dst_path = os.path.join(save_dir, f"{label}{ext}")
                    if os.path.exists(dst_path) or not os.path.isfile(src_path):
                        return False
                    try:
                        os.rename(src_path, dst_path)
                        used_names.add(key)
                    except OSError:
                        return False
                self.renamed.emit(src_path, dst_path)
                return True

            executor = ThreadPoolExecutor(max_workers=2) if ocr_active else None
            try:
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
                        self.progress.emit(f'[Line 貼圖] {safe_title} 下載中 {i}/{total}', 'info', 0)
                        img_resp = requests.get(img_url, headers={"User-Agent": USER_AGENT}, timeout=15)
                        img_resp.raise_for_status()
                        with open(out_path, 'wb') as f:
                            f.write(img_resp.content)
                        downloaded += 1
                        if executor is not None:
                            ocr_futures.append(executor.submit(_rename_task, out_path, ext))
                    except Exception as e:
                        self.progress.emit(f'[Line 貼圖] 下載失敗: {img_url} {e}', 'error', 2000)

                lnk_path = os.path.join(save_dir, f'{safe_title}.lnk')
                try:
                    with open(lnk_path, 'w', encoding='utf-8') as f:
                        for url in img_urls:
                            f.write(url + '\n')
                except Exception as e:
                    self.progress.emit(f'[Line 貼圖] .lnk 檔案儲存失敗: {e}', 'error', 2000)

                # 先刷新讓使用者立刻看到已下載的貼圖（流水號／臨時檔名）
                if downloaded > 0:
                    self.finished.emit(save_dir)

                if ocr_futures:
                    renamed = 0
                    done_ocr = 0
                    total_ocr = len(ocr_futures)
                    for fut in as_completed(ocr_futures):
                        done_ocr += 1
                        try:
                            if fut.result():
                                renamed += 1
                        except Exception:
                            pass
                        if not self._cancelled:
                            self.progress.emit(
                                f'[Line 貼圖] {safe_title} AI 命名中 {done_ocr}/{total_ocr}',
                                'info',
                                0,
                            )
                    if self._cancelled:
                        self.progress.emit(
                            f'[Line 貼圖] 已中斷 AI 命名（已下載 {downloaded} 張，已命名 {renamed} 張）',
                            'info',
                            5000,
                        )
                    else:
                        self.progress.emit(
                            f'[Line 貼圖] {safe_title} 完成，共 {downloaded} 張（AI 命名 {renamed} 張）',
                            'info',
                            5000,
                        )
                else:
                    self.progress.emit(f'[Line 貼圖] {safe_title} 下載完成，共 {downloaded} 張', 'info', 5000)
            finally:
                if executor is not None:
                    executor.shutdown(wait=False, cancel_futures=True)

        except Exception as e:
            self.progress.emit(f'[Line 貼圖] 發生錯誤: {e}', 'error', 2000)
        finally:
            self.done.emit()
