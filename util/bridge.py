from PyQt6.QtCore import QObject, pyqtSlot
import json, os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_FILE = os.path.join(PROJECT_ROOT, "config.json")


def _file_url(fpath, cache_bust=True):
    from PyQt6.QtCore import QUrl
    url = QUrl.fromLocalFile(fpath).toString()
    if not cache_bust:
        return url
    try:
        mtime = int(os.path.getmtime(fpath) * 1000)
    except OSError:
        mtime = 0
    return f'{url}?v={mtime}'


class Bridge(QObject):
    @pyqtSlot(result=str)
    def getAppVersion(self):
        # slot 內未處理的例外會讓 PyQt6 直接終止程式，讀不到版本時回傳提示文字
        try:
            from version import VERSION
            return VERSION
        except Exception:
            return '（無法讀取版本）'

    @pyqtSlot(result=str)
    def getChangelog(self):
        try:
            changelog_path = os.path.join(
                os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                'CHANGELOG.md'
            )
            with open(changelog_path, 'r', encoding='utf-8') as f:
                return f.read()
        except Exception:
            return '（無法讀取 CHANGELOG.md）'


    @pyqtSlot(str, str)
    def downloadLineSticker(self, url, target_folder):
        from util.stickerdownloader import StickerDownloader, DEFAULT_OLLAMA_MODEL
        from PyQt6.QtCore import QThread
        if self._downloading:
            self.showHint('[Line 貼圖] 已有下載正在進行中', 'info')
            return
        use_ollama = self.config.get('ollamaNaming') == 'true'
        ollama_model = (self.config.get('ollamaModel') or '').strip() or DEFAULT_OLLAMA_MODEL
        self._downloading = True
        self._dl_thread = QThread()
        self._dl_worker = StickerDownloader(
            url, target_folder, use_ollama=use_ollama, ollama_model=ollama_model
        )
        self._dl_worker.moveToThread(self._dl_thread)
        self._dl_thread.started.connect(self._dl_worker.run)
        self._dl_worker.progress.connect(self.showHint)
        self._dl_worker.finished.connect(self._on_download_finished)
        self._dl_worker.renamed.connect(self._on_sticker_renamed)
        self._dl_worker.done.connect(self._dl_thread.quit)
        self._dl_worker.done.connect(self._dl_worker.deleteLater)
        # 必須等執行緒真正結束才能放掉參照，否則 QThread 執行中被銷毀會讓整個程式直接終止
        self._dl_thread.finished.connect(self._on_download_done)
        self._dl_thread.start()

    @pyqtSlot()
    def cancelDownload(self):
        if self._downloading and self._dl_worker is not None:
            self._dl_worker.cancel()

    def _on_download_finished(self, save_dir):
        self.reload_func(save_dir)

    def _on_sticker_renamed(self, old_path, new_path):
        # 只更新畫面上對應的圖片，不重新導覽，避免打斷使用者正在瀏覽的位置
        if not self.view or not self.view.page():
            return
        args = ', '.join(json.dumps(a, ensure_ascii=False) for a in (
            old_path, new_path, os.path.basename(new_path),
            _file_url(old_path, cache_bust=False), _file_url(new_path),
        ))
        self.view.page().runJavaScript(f"if (window.onFileRenamed) window.onFileRenamed({args});")

    def _on_download_done(self):
        self._dl_thread.wait()
        self._dl_worker = None
        self._dl_thread = None
        self._downloading = False
        if self.view and self.view.page():
            self.view.page().runJavaScript("if (window.onDownloadDone) window.onDownloadDone();")

    @pyqtSlot(str)
    def pasteImageFromClipboard(self, target_folder):
        import os, datetime
        from PyQt6.QtGui import QGuiApplication
        from PIL import Image
        from io import BytesIO
        clipboard = QGuiApplication.clipboard()
        mime = clipboard.mimeData()
        if mime.hasImage():
            qtimg = clipboard.image()
            if qtimg.isNull():
                self.showHint('[Paste Image Error] 剪貼簿圖片為空', 'error')
                return
            buffer = BytesIO()
            pil_img = Image.fromqimage(qtimg)
            ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
            fname = f'paste_{ts}.png'
            out_path = os.path.join(target_folder, fname)
            pil_img.save(out_path)
            self.reload_func(target_folder)
            self.showHint(f'[Paste Image] 已儲存 {out_path}', 'info')
        elif mime.hasUrls():
            for url in mime.urls():
                local_path = url.toLocalFile()
                if os.path.isfile(local_path):
                    ext = os.path.splitext(local_path)[1].lower()
                    if ext in ['.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp']:
                        ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
                        fname = f'paste_{ts}{ext}'
                        out_path = os.path.join(target_folder, fname)
                        with open(local_path, 'rb') as src, open(out_path, 'wb') as dst:
                            dst.write(src.read())
                        self.reload_func(target_folder)
                        self.showHint(f'[Paste Image] 已儲存 {out_path}', 'info')
                        return
            self.showHint('[Paste Image Error] 剪貼簿沒有圖片檔案', 'error')
        else:
            self.showHint('[Paste Image Error] 剪貼簿沒有圖片', 'error')

    @pyqtSlot(str, str)
    def saveClipboardImage(self, target_folder, base64data):
        import os, base64, re, datetime
        from PIL import Image
        from io import BytesIO
        m = re.match(r'data:(image/\w+);base64,(.+)', base64data)
        if not m:
            self.showHint('[Paste Image Error] 格式錯誤', 'error')
            return
        mime, b64 = m.groups()
        ext = {
            'image/png': '.png',
            'image/jpeg': '.jpg',
            'image/gif': '.gif',
            'image/webp': '.webp',
        }.get(mime, '.png')
        try:
            imgdata = base64.b64decode(b64)
            ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
            fname = f'paste_{ts}{ext}'
            out_path = os.path.join(target_folder, fname)
            if ext == '.gif':
                with open(out_path, 'wb') as f:
                    f.write(imgdata)
            else:
                img = Image.open(BytesIO(imgdata))
                img.save(out_path)
            self.reload_func(target_folder)
            self.showHint(f'[Paste Image] 已儲存 {out_path}', 'info')
        except Exception as e:
            self.showHint(f'[Paste Image Error] {e}', 'error')

    @pyqtSlot(str, str)
    def moveFile(self, src_path, target_folder):
        import shutil, os
        src_path = os.path.abspath(src_path)
        target_folder = os.path.abspath(target_folder)
        if not os.path.isfile(src_path) or not os.path.isdir(target_folder):
            self.showHint(f"[Move File Error] 檔案或目標資料夾不存在: {src_path} -> {target_folder}", 'error')
            return
        fname = os.path.basename(src_path)
        dst_path = os.path.join(target_folder, fname)
        if os.path.exists(dst_path):
            self.showHint(f"[Move File Error] 目標已存在: {dst_path}", 'error')
            return
        try:
            shutil.move(src_path, dst_path)
            self._refresh_after_change(os.path.dirname(src_path))
        except Exception as e:
            self.showHint(f"[Move File Error] {e}", 'error')

    @pyqtSlot(str, str)
    def moveFolder(self, src_path, target_folder):
        import shutil, os
        src_path = os.path.abspath(src_path)
        target_folder = os.path.abspath(target_folder)
        if not os.path.isdir(src_path) or not os.path.isdir(target_folder):
            self.showHint(f"[Move Folder Error] 資料夾不存在: {src_path} -> {target_folder}", 'error')
            return
        if src_path == target_folder or target_folder.startswith(src_path + os.sep):
            self.showHint("[Move Folder Error] 不能移動到自己或子資料夾", 'error')
            return
        fname = os.path.basename(src_path)
        dst_path = os.path.join(target_folder, fname)
        if os.path.exists(dst_path):
            self.showHint(f"[Move Folder Error] 目標已存在: {dst_path}", 'error')
            return
        try:
            shutil.move(src_path, dst_path)
            self._refresh_after_change(os.path.dirname(src_path))
        except Exception as e:
            self.showHint(f"[Move Folder Error] {e}", 'error')

    @pyqtSlot(str, str)
    def createFolder(self, cur_path, folder_name):
        import os
        if not cur_path:
            cur_path = os.path.join(os.path.dirname(__file__), 'img')
        abs_path = os.path.abspath(cur_path)
        new_folder = os.path.join(abs_path, folder_name)
        if os.path.exists(new_folder):
            return
        try:
            os.makedirs(new_folder)
            self.reload_func(abs_path)
        except Exception as e:
            self.showHint(f"[Create Folder Error] {e}", 'error')

    @pyqtSlot(str)
    def deleteFolder(self, folder_path):
        import shutil, os
        folder_path = os.path.abspath(folder_path)
        try:
            shutil.rmtree(folder_path)
            self._refresh_after_change(os.path.dirname(folder_path))
        except Exception as e:
            self.showHint(f"[Delete Folder Error] {e}", 'error')

    @pyqtSlot(str)
    def deleteFile(self, file_path):
        import os
        file_path = os.path.abspath(file_path)
        try:
            os.remove(file_path)
            self._refresh_after_change(os.path.dirname(file_path))
        except Exception as e:
            self.showHint(f"[Delete File Error] {e}", 'error')

    @pyqtSlot(str, str)
    def renameFolder(self, old_path, new_name):
        import shutil, os
        old_path = os.path.abspath(old_path)
        new_path = os.path.join(os.path.dirname(old_path), new_name)
        if os.path.exists(new_path):
            return
        try:
            shutil.move(old_path, new_path)
            self._refresh_after_change(os.path.dirname(new_path))
        except Exception as e:
            self.showHint(f"[Rename Folder Error] {e}", 'error')

    @pyqtSlot(str, str)
    def renameFile(self, old_path, new_name):
        import shutil, os
        old_path = os.path.abspath(old_path)
        new_path = os.path.join(os.path.dirname(old_path), new_name)
        if os.path.exists(new_path):
            return
        try:
            shutil.move(old_path, new_path)
            self._refresh_after_change(os.path.dirname(new_path))
        except Exception as e:
            self.showHint(f"[Rename File Error] {e}", 'error')

    @pyqtSlot(str, result=str)
    def previewRemoveBackground(self, file_path):
        import os, json, base64
        from io import BytesIO
        from util.bgremove import compute_removal, STATUS_MESSAGES
        abs_path = os.path.abspath(file_path)
        try:
            status, im = compute_removal(abs_path)
        except Exception as e:
            return json.dumps({'status': 'error', 'message': f'[去背 Error] {e}'})
        if status != 'ok':
            return json.dumps({'status': status, 'message': STATUS_MESSAGES.get(status, '去背失敗')})
        buf = BytesIO()
        im.save(buf, format='PNG')
        b64 = base64.b64encode(buf.getvalue()).decode('ascii')
        self._pending_bg_removal[abs_path] = im
        return json.dumps({'status': 'ok', 'preview': f'data:image/png;base64,{b64}'})

    @pyqtSlot(str)
    def confirmRemoveBackground(self, file_path):
        import os
        abs_path = os.path.abspath(file_path)
        im = self._pending_bg_removal.pop(abs_path, None)
        if im is None:
            self.showHint('[去背 Error] 找不到暫存的去背結果，請重新操作', 'error')
            return
        try:
            im.save(abs_path)
        except Exception as e:
            self.showHint(f'[去背 Error] {e}', 'error')
            return
        self._refresh_after_change(os.path.dirname(abs_path))
        self.showHint('已完成去背', 'info')

    @pyqtSlot(str)
    def cancelRemoveBackground(self, file_path):
        import os
        self._pending_bg_removal.pop(os.path.abspath(file_path), None)

    def _outline_target(self, file_path):
        """回傳圖庫內的絕對路徑；不在 img/ 內或檔案不存在時回傳 None。"""
        import os
        from util import outline
        abs_path = os.path.abspath(file_path)
        root = os.path.abspath(outline.IMG_ROOT)
        try:
            if os.path.normpath(os.path.commonpath([abs_path, root])) != os.path.normpath(root):
                return None
        except ValueError:
            return None
        return abs_path if os.path.isfile(abs_path) else None

    @pyqtSlot(str)
    def addWhiteOutline(self, file_path):
        # 與批次工具 tools/add_white_outline.py 共用 util/outline.py：同樣的偵測、參數、備份與冪等
        import os
        from util import outline
        abs_path = self._outline_target(file_path)
        if not abs_path:
            self.showHint('[補白邊 Error] 只能處理圖庫內的圖片', 'error')
            return
        try:
            manifest = outline.load_manifest()
            status, info = outline.process_file(abs_path, manifest)
            if status == 'ok':
                outline.save_manifest(manifest)
        except Exception as e:
            self.showHint(f'[補白邊 Error] {e}', 'error')
            return
        if status == 'ok':
            self._refresh_after_change(os.path.dirname(abs_path))
            self.showHint('已補白邊（原圖已備份，可用右鍵「還原原圖」復原）', 'info')
        else:
            self.showHint(outline.STATUS_MESSAGES.get(status, '沒有處理這張圖片'), 'info', 3000)

    @pyqtSlot(str, result=bool)
    def hasOutlineBackup(self, file_path):
        from util import outline
        abs_path = self._outline_target(file_path)
        if not abs_path:
            return False
        try:
            return outline.backup_for(abs_path, outline.load_manifest()) is not None
        except Exception:
            return False

    @pyqtSlot(str)
    def restoreOutlineOriginal(self, file_path):
        import os
        from util import outline
        abs_path = self._outline_target(file_path)
        if not abs_path:
            self.showHint('[還原原圖 Error] 只能處理圖庫內的圖片', 'error')
            return
        try:
            manifest = outline.load_manifest()
            if not outline.restore_file(abs_path, manifest):
                self.showHint('找不到這張圖片的備份', 'error')
                return
            outline.save_manifest(manifest)
        except Exception as e:
            self.showHint(f'[還原原圖 Error] {e}', 'error')
            return
        self._refresh_after_change(os.path.dirname(abs_path))
        self.showHint('已還原原圖', 'info')

    @pyqtSlot(str, str)
    def saveConfig(self, key, value):
        self.config[key] = value
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(self.config, f, ensure_ascii=False, indent=2)

    @pyqtSlot(str, result=str)
    def loadConfig(self, key):
        return self.config.get(key, "")

    def _refresh_after_change(self, folder):
        """檔案異動後更新畫面：搜尋模式下留在搜尋結果，否則顯示異動的資料夾。"""
        def on_result(in_search):
            if in_search:
                self.refresh_func()
            else:
                self.reload_func(folder)
        self.view.page().runJavaScript("!!(window.isSearchMode && window.isSearchMode())", on_result)

    def __init__(self, reload_func, view, refresh_func=None):
        super().__init__()
        self.reload_func = reload_func
        self.refresh_func = refresh_func or (lambda: None)  # 不切換目錄，只更新側欄與搜尋結果
        self.view = view
        self.view.page().loadFinished.connect(self._on_load_finished)
        self._pending_hints = []
        self._pending_bg_removal = {}
        self._downloading = False
        self._dl_worker = None
        self._dl_thread = None
        import os
        if os.path.exists(CONFIG_FILE):
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                self.config = json.load(f)
        else:
            self.config = {}

    def _on_load_finished(self, ok):
        if ok:
            for msg, hint_type, timeout in self._pending_hints:
                js = f"showHint({msg!r}, {hint_type!r}, {timeout});"
                self.view.page().runJavaScript(js)
            self._pending_hints.clear()

    def showHint(self, msg, hint_type='info', timeout=2000):
        if not self.view or not self.view.page():
            return
        if not self.view.page().url().isValid():
            self._pending_hints.append((msg, hint_type, timeout))
        else:
            js = f"showHint({msg!r}, {hint_type!r}, {timeout});"
            self.view.page().runJavaScript(js)

    @pyqtSlot(str)
    def copyText(self, text):
        from PyQt6.QtGui import QGuiApplication
        QGuiApplication.clipboard().setText(text)

    @pyqtSlot(str)
    def copyPath(self, path):
        from PyQt6.QtGui import QGuiApplication
        from util.media import resolve_in_sandbox
        abs_path = resolve_in_sandbox(path)
        if not abs_path or not os.path.exists(abs_path):
            self.showHint('[複製路徑 Error] 只能複製圖庫內的路徑', 'error')
            return
        QGuiApplication.clipboard().setText(abs_path)
        self.showHint('已複製路徑', 'info', 1500)

    @pyqtSlot(str)
    def copyAsGif(self, file_path):
        from PyQt6.QtCore import QMimeData, QUrl
        from PyQt6.QtGui import QGuiApplication
        from util.media import resolve_in_sandbox, to_gif
        abs_path = resolve_in_sandbox(file_path)
        if not abs_path or not os.path.isfile(abs_path):
            self.showHint('[複製為 GIF Error] 只能處理圖庫內的圖片', 'error')
            return
        try:
            gif_path = to_gif(abs_path)
            mime = QMimeData()
            mime.setUrls([QUrl.fromLocalFile(gif_path)])
            QGuiApplication.clipboard().setMimeData(mime)
            self.showHint('已複製為 GIF（貼到 Teams／LINE 也會動）', 'info', 2000)
        except Exception as e:
            self.showHint(f'[複製為 GIF Error] {e}', 'error')

    @pyqtSlot(str, result=str)
    def searchImages(self, keyword):
        from util.media import IMG_ROOT, is_animated_image

        q = (keyword or '').strip().lower()
        if not q:
            return json.dumps({'folders': [], 'images': [], 'truncated': False}, ensure_ascii=False)

        exts = ('.png', '.apng', '.gif', '.jpg', '.jpeg', '.webp')
        limit = 500
        folders = []
        images = []
        truncated = False
        base_root = os.path.abspath(IMG_ROOT)

        for dirpath, dirnames, filenames in os.walk(base_root):
            dirnames.sort()
            filenames.sort()

            for dname in dirnames:
                if q in dname.lower():
                    if len(folders) + len(images) >= limit:
                        truncated = True
                        break
                    full_dir = os.path.abspath(os.path.join(dirpath, dname))
                    rel_dir = os.path.relpath(full_dir, base_root).replace('\\', '/')
                    thumb = ''
                    try:
                        for sub in sorted(os.listdir(full_dir)):
                            if sub.lower().endswith(exts):
                                thumb = _file_url(os.path.join(full_dir, sub))
                                break
                    except OSError:
                        pass
                    folders.append({
                        'name': dname,
                        'path': full_dir,
                        'rel': rel_dir,
                        'thumb': thumb,
                    })

            if truncated:
                break

            rel_parent = os.path.relpath(dirpath, base_root).replace('\\', '/')
            folder_display = '圖庫' if rel_parent == '.' else os.path.basename(dirpath)
            rel_display = '圖庫' if rel_parent == '.' else rel_parent

            for fname in filenames:
                if not fname.lower().endswith(exts):
                    continue
                if q in fname.lower():
                    if len(folders) + len(images) >= limit:
                        truncated = True
                        break
                    full_img = os.path.abspath(os.path.join(dirpath, fname))
                    images.append({
                        'name': fname,
                        'path': full_img,
                        'url': _file_url(full_img),
                        'folder': os.path.abspath(dirpath),
                        'folderName': folder_display,
                        'relFolder': rel_display,
                        'animated': is_animated_image(full_img),
                    })

            if truncated:
                break

        return json.dumps({'folders': folders, 'images': images, 'truncated': truncated}, ensure_ascii=False)

    @pyqtSlot(result=str)
    def getClipboardText(self):
        from PyQt6.QtGui import QGuiApplication
        return QGuiApplication.clipboard().text() or ""

    @pyqtSlot(str)
    def copyApngFile(self, img_path):
        from PyQt6.QtCore import QMimeData, QUrl
        from PyQt6.QtGui import QGuiApplication
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(img_path)])
        QGuiApplication.clipboard().setMimeData(mime)

    @pyqtSlot(str)
    def openFolder(self, folder_path):
        self.reload_func(folder_path)

    @pyqtSlot(str)
    def openFile(self, file_path):
        import os
        abs_path = os.path.abspath(file_path)
        try:
            os.startfile(abs_path)
        except Exception as e:
            self.showHint(f'[Open File Error] {e}', 'error')

    @pyqtSlot(str)
    def openInExplorer(self, path):
        import os, subprocess
        abs_path = os.path.abspath(path)
        try:
            if os.path.isfile(abs_path):
                subprocess.Popen(['explorer', '/select,', abs_path])
            else:
                subprocess.Popen(['explorer', abs_path])
        except Exception as e:
            self.showHint(f'[Open Explorer Error] {e}', 'error')
