"""圖片媒體工具：沙盒路徑檢查、APNG 偵測、APNG/GIF 轉暫存 GIF 與清理。"""
from __future__ import annotations  # 讓 `str | None` 註記相容 Python 3.8／3.9

import os
import struct
import tempfile

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMG_ROOT = os.path.join(PROJECT_ROOT, "img")
GIF_TEMP_DIR = os.path.join(tempfile.gettempdir(), "meme_gallery_gif")

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def resolve_in_sandbox(path: str, root: str = IMG_ROOT) -> str | None:
    """檢查 path 是否位於 root（預設 img/）內；合法回傳絕對路徑，否則回傳 None。"""
    if not path:
        return None
    abs_root = os.path.normpath(os.path.abspath(root))
    abs_path = os.path.normpath(os.path.abspath(path))
    try:
        if os.path.normpath(os.path.commonpath([abs_path, abs_root])) != abs_root:
            return None
    except ValueError:
        return None
    return abs_path


def is_apng(file_path: str) -> bool:
    """掃描 PNG chunk 標頭，在第一個 IDAT 之前出現 acTL 即為 APNG（不需解碼圖片）。"""
    try:
        with open(file_path, "rb") as f:
            if f.read(8) != PNG_SIGNATURE:
                return False
            while True:
                header = f.read(8)
                if len(header) < 8:
                    return False
                length, chunk_type = struct.unpack(">I4s", header)
                if chunk_type == b"acTL":
                    return True
                if chunk_type in (b"IDAT", b"IEND"):
                    return False
                f.seek(length + 4, os.SEEK_CUR)
    except OSError:
        return False


def is_animated_image(file_path: str) -> bool:
    """判斷檔案是否為動圖（.gif、.apng，或實際含 acTL chunk 的 .png）。"""
    ext = os.path.splitext(file_path)[1].lower()
    if ext in (".gif", ".apng"):
        return True
    if ext == ".png":
        return is_apng(file_path)
    return False


def to_gif(src_path: str, out_dir: str = GIF_TEMP_DIR) -> str:
    """將動圖轉成暫存 GIF 並回傳輸出路徑，保留每格時間與循環設定。"""
    from PIL import Image, ImageSequence

    os.makedirs(out_dir, exist_ok=True)
    stem = os.path.splitext(os.path.basename(src_path))[0]
    out_path = os.path.join(out_dir, f"{stem}.gif")

    with Image.open(src_path) as im:
        frames = []
        durations = []
        for frame in ImageSequence.Iterator(im):
            durations.append(int(frame.info.get("duration", 100) or 100))
            rgba = frame.convert("RGBA")
            alpha = rgba.getchannel("A")
            # 轉成 255 色調色盤，保留索引 255 作為透明色
            pal = rgba.convert("RGB").convert("P", palette=Image.Palette.ADAPTIVE, colors=255)
            mask = Image.eval(alpha, lambda a: 255 if a <= 128 else 0)
            pal.paste(255, mask)
            frames.append(pal)

        if not frames:
            raise ValueError("無法讀取任何影格")

        frames[0].save(
            out_path,
            format="GIF",
            save_all=True,
            append_images=frames[1:],
            duration=durations,
            loop=0,
            disposal=2,
            transparency=255,
        )
    return out_path


def cleanup_gif_temp(out_dir: str = GIF_TEMP_DIR) -> None:
    """App 啟動時清理暫存目錄中的舊 GIF 檔案。"""
    if not os.path.isdir(out_dir):
        return
    try:
        for name in os.listdir(out_dir):
            if name.lower().endswith(".gif"):
                try:
                    os.remove(os.path.join(out_dir, name))
                except OSError:
                    pass
    except OSError:
        pass
