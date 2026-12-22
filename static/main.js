// 全域 timer
let hintTimer = null;

window.showHint = function (msg, type = 'info', timeout = 2000) {
    const hint = document.getElementById('hint');
    if (!hint) return;

    hint.textContent = msg;

    // 移除舊的 type class
    hint.classList.remove('hint-error', 'hint-info');

    // 加上新的 type class
    hint.classList.add(`hint-${type}`);

    // 立即顯示
    hint.style.opacity = 1;

    // 如果前一次定時還沒結束，先清掉
    if (hintTimer) {
        clearTimeout(hintTimer);
        hintTimer = null;
    }

    // timeout <= 0 代表常駐顯示，直到下一次 showHint 覆蓋
    if (timeout > 0) {
        hintTimer = setTimeout(() => {
            hint.style.opacity = 0;
            hint.className = '';
            hintTimer = null;
        }, timeout);
    }
};

// === 通用對話框（取代 prompt / confirm / alert） ===

const ILLEGAL_NAME_CHARS = /[\\/:*?"<>|]/;

// 檔名 / 資料夾名稱共用的檢查，回傳錯誤訊息或空字串
function validateName(name) {
    if (!name) return '名稱不能是空白';
    if (ILLEGAL_NAME_CHARS.test(name)) return '名稱不能包含 \\ / : * ? " < > |';
    return '';
}

let _dialogResolve = null;

function _escapeHtml(s) {
    return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

// opts: { title, message(html), value, placeholder, suffix, okText, danger, image, validate, confirmOnly }
// 輸入模式 resolve 修剪過的字串、取消時 resolve null；確認模式 resolve true / false
function openDialog(opts) {
    const modal = document.getElementById('dialogModal');
    const form = document.getElementById('dialogForm');
    const input = document.getElementById('dialogInput');
    const field = document.getElementById('dialogField');
    const error = document.getElementById('dialogError');
    const preview = document.getElementById('dialogPreview');

    if (_dialogResolve) _closeDialog(opts.confirmOnly ? false : null);

    document.getElementById('dialogTitle').textContent = opts.title || '';
    document.getElementById('dialogMessage').innerHTML = opts.message || '';
    document.getElementById('dialogSuffix').textContent = opts.suffix || '';
    document.getElementById('dialogOk').textContent = opts.okText || '確定';
    form.classList.toggle('is-confirm', !!opts.confirmOnly);
    form.classList.toggle('is-danger', !!opts.danger);
    form._validate = opts.validate || null;
    form._confirmOnly = !!opts.confirmOnly;

    preview.hidden = !opts.image;
    preview.querySelector('img').src = opts.image || '';

    input.value = opts.value || '';
    input.placeholder = opts.placeholder || '';
    field.classList.remove('invalid');
    error.textContent = '';

    modal.style.display = 'block';
    modal.classList.add('open');
    // 確認模式聚焦在主要按鈕，輸入模式全選預設值方便直接改
    setTimeout(function () {
        if (opts.confirmOnly) {
            document.getElementById(opts.danger ? 'dialogCancel' : 'dialogOk').focus();
        } else {
            input.focus();
            input.select();
        }
    }, 0);

    return new Promise(function (resolve) { _dialogResolve = resolve; });
}

function _closeDialog(result) {
    const modal = document.getElementById('dialogModal');
    modal.style.display = 'none';
    modal.classList.remove('open');
    document.getElementById('dialogPreview').querySelector('img').src = '';
    const resolve = _dialogResolve;
    _dialogResolve = null;
    if (resolve) resolve(result);
}

function showPrompt(opts) {
    return openDialog(Object.assign({}, opts, { confirmOnly: false }));
}

function showConfirm(opts) {
    return openDialog(Object.assign({}, opts, { confirmOnly: true }));
}

document.addEventListener('DOMContentLoaded', function () {
    const modal = document.getElementById('dialogModal');
    const form = document.getElementById('dialogForm');
    const input = document.getElementById('dialogInput');
    const field = document.getElementById('dialogField');
    const error = document.getElementById('dialogError');

    form.addEventListener('submit', function (e) {
        e.preventDefault();
        if (form._confirmOnly) {
            _closeDialog(true);
            return;
        }
        const value = input.value.trim();
        const msg = form._validate ? form._validate(value) : '';
        if (msg) {
            error.textContent = msg;
            field.classList.add('invalid');
            input.focus();
            return;
        }
        _closeDialog(value);
    });

    // 輸入時即時清除錯誤
    input.addEventListener('input', function () {
        if (!field.classList.contains('invalid')) return;
        const msg = form._validate ? form._validate(input.value.trim()) : '';
        if (!msg) {
            error.textContent = '';
            field.classList.remove('invalid');
        }
    });

    document.getElementById('dialogCancel').addEventListener('click', function () {
        _closeDialog(form._confirmOnly ? false : null);
    });

    modal.addEventListener('click', function (e) {
        if (e.target === modal) _closeDialog(form._confirmOnly ? false : null);
    });

    modal.addEventListener('keydown', function (e) {
        if (e.key === 'Escape') {
            e.stopPropagation();
            _closeDialog(form._confirmOnly ? false : null);
        }
    });
});

// 初始化 WebChannel
new QWebChannel(qt.webChannelTransport, function (channel) {
    const bridge = channel.objects.bridge;
    const wrap = document.getElementById('wrap');
    const navbox = document.getElementById('navbox');

    // === 工具函式 ===

    function getCurrentDir() {
        const pathSpan = document.querySelector('.path');
        return pathSpan ? (pathSpan.getAttribute('data-curr-dir') || '') : '';
    }

    // === 工具列按鈕（固定元素，直接綁定） ===

    const btnReloadAll = document.getElementById('btnReloadAll');
    if (btnReloadAll) {
        btnReloadAll.addEventListener('click', function () {
            bridge.openFolder(getCurrentDir());
        });
    }

    const btnNewFolder = document.getElementById('btnNewFolder');
    if (btnNewFolder) {
        btnNewFolder.addEventListener('click', async function () {
            const crumbs = document.querySelectorAll('.path .breadcrumb');
            const here = crumbs.length ? crumbs[crumbs.length - 1].textContent : '圖庫';
            const folderName = await showPrompt({
                title: '新增資料夾',
                message: `建立在「<em>${_escapeHtml(here)}</em>」裡。`,
                placeholder: '資料夾名稱',
                okText: '建立',
                validate: validateName
            });
            if (folderName) bridge.createFolder(getCurrentDir(), folderName);
        });
    }

    const LINE_PRODUCT_URL_RE = /^https:\/\/store\.line\.me\/stickershop\/product\/\d+/;
    const LINE_STORE_HOME = 'https://store.line.me/home/zh-Hant';
    let isDownloading = false;

    const btnDownloadLineSticker = document.getElementById('btnDownloadLineSticker');
    function setDownloadBtnState(state) {
        if (!btnDownloadLineSticker) return;
        const label = btnDownloadLineSticker.querySelector('span');
        if (state === 'downloading') {
            isDownloading = true;
            btnDownloadLineSticker.disabled = false;
            btnDownloadLineSticker.classList.add('is-downloading');
            btnDownloadLineSticker.title = '中斷目前的 LINE 貼圖下載';
            if (label) label.textContent = '中斷下載';
        } else if (state === 'stopping') {
            btnDownloadLineSticker.disabled = true;
            if (label) label.textContent = '正在停止…';
        } else {
            isDownloading = false;
            btnDownloadLineSticker.disabled = false;
            btnDownloadLineSticker.classList.remove('is-downloading');
            btnDownloadLineSticker.title = '輸入 LINE 貼圖商店網址，下載整組貼圖';
            if (label) label.textContent = 'LINE 貼圖';
        }
    }

    window.onDownloadDone = function () {
        setDownloadBtnState('idle');
    };

    if (btnDownloadLineSticker) {
        btnDownloadLineSticker.addEventListener('click', function () {
            if (isDownloading) {
                setDownloadBtnState('stopping');
                bridge.cancelDownload();
                return;
            }
            bridge.getClipboardText(async function (clipText) {
                const trimmed = (clipText || '').trim();
                const hasStickerUrl = LINE_PRODUCT_URL_RE.test(trimmed);
                let message = '貼上 LINE 貼圖商店的網址，整組貼圖會下載到目前資料夾。';
                if (hasStickerUrl) {
                    message = '已自動帶入剪貼簿中的 LINE 貼圖網址，按下「下載」即可開始。';
                } else {
                    bridge.copyText(LINE_STORE_HOME);
                    message = '已將 LINE 貼圖商店網址複製到剪貼簿，可貼到瀏覽器挑選貼圖後再將網址貼回此處。';
                }
                const url = await showPrompt({
                    title: '下載 LINE 貼圖',
                    message: message,
                    value: hasStickerUrl ? trimmed : '',
                    placeholder: 'https://store.line.me/stickershop/product/…',
                    okText: '下載',
                    validate: function (v) {
                        if (!v) return '請貼上貼圖網址';
                        if (!LINE_PRODUCT_URL_RE.test(v)) {
                            return '網址需符合 https://store.line.me/stickershop/product/數字';
                        }
                        return '';
                    }
                });
                if (url) {
                    setDownloadBtnState('downloading');
                    bridge.downloadLineSticker(url, getCurrentDir());
                }
            });
        });
    }

    const btnPasteImage = document.getElementById('btnPasteImage');
    if (btnPasteImage) {
        btnPasteImage.addEventListener('click', function () {
            bridge.pasteImageFromClipboard(getCurrentDir());
        });
    }

    // Ctrl+V 支援
    document.addEventListener('paste', function (e) {
        if (e.target.closest('input, textarea')) return;
        bridge.pasteImageFromClipboard(getCurrentDir());
        e.preventDefault();
    });

    // === 右鍵選單 ===

    function createContextMenu(items, x, y) {
        // 先移除現有 context-menu
        document.querySelectorAll('.context-menu').forEach(menu => menu.remove());
        let menu = document.createElement('div');
        menu.className = 'context-menu';
        items.forEach(item => {
            if (item.separator) {
                let sep = document.createElement('div');
                sep.className = 'context-menu-sep';
                menu.appendChild(sep);
                return;
            }
            let btn = document.createElement('div');
            btn.className = 'context-menu-item' + (item.danger ? ' danger' : '');
            btn.textContent = item.label;
            btn.onclick = function () {
                item.action();
                menu.remove();
            };
            menu.appendChild(btn);
        });
        document.body.appendChild(menu);
        // 靠近視窗邊緣時往內移，避免選單被裁切
        menu.style.left = Math.max(4, Math.min(x, window.innerWidth - menu.offsetWidth - 4)) + 'px';
        menu.style.top = Math.max(4, Math.min(y, window.innerHeight - menu.offsetHeight - 4)) + 'px';
        // 點擊其他地方關閉
        setTimeout(() => {
            document.addEventListener('click', function handler() {
                if (menu.parentNode) menu.remove();
                document.removeEventListener('click', handler);
            });
        }, 0);
    }

    // === 點擊行為設定與放大檢視 ===
    let imgClickAction = 'copy';          // 'copy' | 'zoom-copy' | 'copy-zoom'
    let folderClickAction = 'dblclick';   // 'dblclick' | 'click'
    let _imgClickTimer = null;

    const zoomOverlay = document.getElementById('zoomOverlay');
    const zoomImg = document.getElementById('zoomImg');
    const zoomCaption = document.getElementById('zoomCaption');

    function openZoom(img) {
        if (!zoomOverlay || !zoomImg) return;
        zoomImg.src = img.src;
        if (zoomCaption) zoomCaption.textContent = img.getAttribute('alt') || '';
        zoomOverlay.hidden = false;
    }

    function closeZoom() {
        if (!zoomOverlay) return;
        zoomOverlay.hidden = true;
        if (zoomImg) zoomImg.src = '';
    }

    if (zoomOverlay) {
        zoomOverlay.addEventListener('click', closeZoom);
    }

    function copyImageEl(img) {
        bridge.copyApngFile(img.getAttribute('data-path'));
        stampCopied(img.closest('.imgbox'));
    }

    // 啟動時先載入點擊行為設定
    bridge.loadConfig('imgClickAction', function (val) {
        if (val === 'copy' || val === 'zoom-copy' || val === 'copy-zoom') imgClickAction = val;
    });
    bridge.loadConfig('folderClickAction', function (val) {
        if (val === 'dblclick' || val === 'click') folderClickAction = val;
    });

    // === 事件委派：#wrap（圖片 + 資料夾） ===

    // click — 圖片複製／放大 & 資料夾單擊導覽
    wrap.addEventListener('click', function (e) {
        const img = e.target.closest('.imgbox img');
        if (img) {
            if (imgClickAction === 'copy') {
                copyImageEl(img);
            } else {
                clearTimeout(_imgClickTimer);
                _imgClickTimer = setTimeout(function () {
                    _imgClickTimer = null;
                    if (imgClickAction === 'zoom-copy') {
                        openZoom(img);
                    } else {
                        copyImageEl(img);
                    }
                }, 250);
            }
            return;
        }
        if (folderClickAction === 'click') {
            const box = e.target.closest('.folderbox');
            if (box) {
                if (_isSearchMode && _lastSearchQuery) _navigatingFromSearch = true;
                bridge.openFolder(box.getAttribute('data-folder'));
            }
        }
    });

    // 在被複製的圖片格蓋上「已複製」印章（重複點擊時重新播放）
    function stampCopied(box) {
        box.classList.remove('copied');
        void box.offsetWidth;
        box.classList.add('copied');
        clearTimeout(box._stampTimer);
        box._stampTimer = setTimeout(() => box.classList.remove('copied'), 900);
    }

    // dblclick — 圖片雙擊動作 & 資料夾導覽
    wrap.addEventListener('dblclick', function (e) {
        const img = e.target.closest('.imgbox img');
        if (img && imgClickAction !== 'copy') {
            clearTimeout(_imgClickTimer);
            _imgClickTimer = null;
            if (imgClickAction === 'zoom-copy') {
                copyImageEl(img);
            } else if (imgClickAction === 'copy-zoom') {
                openZoom(img);
            }
            return;
        }
        if (folderClickAction === 'dblclick') {
            const box = e.target.closest('.folderbox');
            if (box) {
                if (_isSearchMode && _lastSearchQuery) _navigatingFromSearch = true;
                bridge.openFolder(box.getAttribute('data-folder'));
            }
        }
    });

    // mouseover — 動圖（APNG / GIF）滑過重播，保留原本的 ?v=mtime 參數
    wrap.addEventListener('mouseover', function (e) {
        const img = e.target.closest('.imgbox img[data-animated="1"]');
        if (!img) return;
        if (e.relatedTarget && img.contains(e.relatedTarget)) return;
        const src = img.getAttribute('src') || '';
        if (!src) return;
        const cleaned = src.replace(/([?&])r=\d+(&?)/, function (_, p1, p2) {
            return p2 ? p1 : '';
        });
        const sep = cleaned.includes('?') ? '&' : '?';
        img.setAttribute('src', cleaned + sep + 'r=' + Date.now());
    });

    // contextmenu — 圖片/資料夾右鍵選單
    wrap.addEventListener('contextmenu', function (e) {
        // 圖片右鍵
        const img = e.target.closest('.imgbox img');
        if (img) {
            e.preventDefault();
            const oldPath = img.getAttribute('data-path');
            const oldName = oldPath.split(/[/\\]/).pop();
            const dotIdx = oldName.lastIndexOf('.');
            const base = dotIdx > 0 ? oldName.slice(0, dotIdx) : oldName;
            const ext = dotIdx > 0 ? oldName.slice(dotIdx) : '';
            // 先問 Python 這張有沒有補白邊前的備份，有才顯示「還原原圖」
            bridge.hasOutlineBackup(oldPath, function (hasBackup) {
                const outlineItems = [
                    {
                        label: '補白邊',
                        action: function () { bridge.addWhiteOutline(oldPath); }
                    }
                ];
                if (hasBackup) {
                    outlineItems.push({
                        label: '還原原圖',
                        action: async function () {
                            const ok = await showConfirm({
                                title: '還原原圖',
                                message: `「<em>${_escapeHtml(oldName)}</em>」會換回補白邊之前的原圖。`,
                                okText: '還原',
                                image: img.src
                            });
                            if (ok) bridge.restoreOutlineOriginal(oldPath);
                        }
                    });
                }
                const isAnimated = img.getAttribute('data-animated') === '1';
                const openGroup = [
                    {
                        label: '開啟圖片',
                        action: function () { bridge.openFile(oldPath); }
                    },
                    {
                        label: '在檔案總管中顯示',
                        action: function () { bridge.openInExplorer(oldPath); }
                    },
                    {
                        label: '複製路徑',
                        action: function () { bridge.copyPath(oldPath); }
                    }
                ];
                if (isAnimated) {
                    openGroup.push({
                        label: '複製為 GIF（貼到 Teams／LINE 也會動）',
                        action: function () { bridge.copyAsGif(oldPath); }
                    });
                }
                if (_isSearchMode) {
                    const folderPath = img.getAttribute('data-folder');
                    if (folderPath) {
                        openGroup.push({
                            label: '跳到所在資料夾（App 內）',
                            action: function () {
                                _navigatingFromSearch = true;
                                bridge.openFolder(folderPath);
                            }
                        });
                    }
                }
                createContextMenu([
                    ...openGroup,
                    { separator: true },
                    {
                        label: '去背',
                        action: function () {
                            bridge.previewRemoveBackground(oldPath, function (resultStr) {
                                let result = null;
                                try { result = JSON.parse(resultStr); } catch (e) { /* noop */ }
                                if (!result) {
                                    showHint('去背失敗', 'error');
                                    return;
                                }
                                if (result.status === 'ok') {
                                    openBgRemovePreview(oldPath, result.preview);
                                } else {
                                    showHint(result.message || '去背失敗', 'error');
                                }
                            });
                        }
                    },
                    ...outlineItems,
                    { separator: true },
                    {
                        label: '變更名稱',
                        action: async function () {
                            const input = await showPrompt({
                                title: '變更名稱',
                                value: base,
                                suffix: ext,
                                okText: '變更名稱',
                                image: img.src,
                                validate: validateName
                            });
                            if (input && input !== base) {
                                bridge.renameFile(oldPath, input + ext);
                            }
                        }
                    },
                    {
                        label: '刪除圖片',
                        danger: true,
                        action: async function () {
                            const ok = await showConfirm({
                                title: '刪除圖片',
                                message: `「<em>${_escapeHtml(oldName)}</em>」會被永久刪除，無法復原。`,
                                okText: '刪除',
                                image: img.src,
                                danger: true
                            });
                            if (ok) bridge.deleteFile(oldPath);
                        }
                    }
                ], e.clientX, e.clientY);
            });
            return;
        }

        // 資料夾右鍵（.. 不顯示）
        const box = e.target.closest('.folderbox');
        if (box && box.dataset.up !== '1') {
            e.preventDefault();
            const oldPath = box.getAttribute('data-folder');
            const oldName = oldPath.split(/[/\\]/).pop();
            const thumbImg = box.querySelector('.folderthumb');
            const thumb = thumbImg ? thumbImg.src : '';
            createContextMenu([
                {
                    label: '在檔案總管中顯示',
                    action: function () { bridge.openInExplorer(oldPath); }
                },
                {
                    label: '複製路徑',
                    action: function () { bridge.copyPath(oldPath); }
                },
                { separator: true },
                {
                    label: '變更名稱',
                    action: async function () {
                        const input = await showPrompt({
                            title: '變更資料夾名稱',
                            value: oldName,
                            okText: '變更名稱',
                            image: thumb,
                            validate: validateName
                        });
                        if (input && input !== oldName) {
                            bridge.renameFolder(oldPath, input);
                        }
                    }
                },
                {
                    label: '刪除資料夾',
                    danger: true,
                    action: async function () {
                        const ok = await showConfirm({
                            title: '刪除資料夾',
                            message: `「<em>${_escapeHtml(oldName)}</em>」和裡面所有的圖片、子資料夾都會被永久刪除，無法復原。`,
                            okText: '刪除資料夾',
                            image: thumb,
                            danger: true
                        });
                        if (ok) bridge.deleteFolder(oldPath);
                    }
                }
            ], e.clientX, e.clientY);
        }
    });

    // dragstart — 圖片/資料夾拖曳開始
    wrap.addEventListener('dragstart', function (e) {
        const img = e.target.closest('.imgbox img');
        if (img) {
            e.dataTransfer.setData('type', 'file');
            e.dataTransfer.setData('path', img.getAttribute('data-path'));
        } else {
            const box = e.target.closest('.folderbox');
            if (box && !box.dataset.up) {
                e.dataTransfer.setData('type', 'folder');
                e.dataTransfer.setData('path', box.getAttribute('data-folder'));
            } else {
                return;
            }
        }
        const sidebar = document.getElementById('folder-sidebar');
        if (sidebar && !sidebar.classList.contains('pinned')) sidebar.classList.add('visible');
        document.body.classList.add('drag-active');
    });

    // dragover — 資料夾可接收拖曳
    let _dragOverBox = null;
    function _setDragOverBox(box) {
        if (_dragOverBox === box) return;
        if (_dragOverBox) _dragOverBox.classList.remove('drag-over');
        _dragOverBox = box;
        if (box) box.classList.add('drag-over');
    }

    wrap.addEventListener('dragover', function (e) {
        const box = e.target.closest('.folderbox');
        _setDragOverBox(box);
        if (box) {
            e.preventDefault();
        }
    });

    // drop — 檔案/資料夾放置到目標資料夾
    wrap.addEventListener('drop', function (e) {
        const box = e.target.closest('.folderbox');
        _setDragOverBox(null);
        if (box) {
            e.preventDefault();
            const srcType = e.dataTransfer.getData('type');
            const srcPath = e.dataTransfer.getData('path');
            const targetPath = box.getAttribute('data-folder');
            if (srcType === 'file') {
                bridge.moveFile(srcPath, targetPath);
            } else if (srcType === 'folder') {
                if (srcPath !== targetPath && !targetPath.startsWith(srcPath + '\\')) {
                    bridge.moveFolder(srcPath, targetPath);
                }
            }
        }
    });

    // 拖曳邊緣自動捲動 + 提示
    const DRAG_SCROLL_MARGIN = 80;
    const SIDEBAR_SCROLL_MARGIN = 50;
    const DRAG_SCROLL_MAX = 12;

    let _mainScrollSpeed = 0;
    let _sidebarScrollSpeed = 0;
    let _dragScrollFrame = null;

    function _dragScrollStep() {
        if (_mainScrollSpeed !== 0) window.scrollBy(0, _mainScrollSpeed);
        if (_sidebarScrollSpeed !== 0) {
            const st = document.getElementById('sidebar-tree');
            if (st) st.scrollTop += _sidebarScrollSpeed;
        }
        if (_mainScrollSpeed !== 0 || _sidebarScrollSpeed !== 0) {
            _dragScrollFrame = requestAnimationFrame(_dragScrollStep);
        } else {
            _dragScrollFrame = null;
        }
    }

    function _setHint(id, active) {
        const el = document.getElementById(id);
        if (el) el.classList.toggle('active', active);
    }

    document.addEventListener('dragover', function (e) {
        const sidebarEl = document.getElementById('folder-sidebar');
        const inSidebar = sidebarEl && sidebarEl.classList.contains('visible') &&
            (function () {
                const r = sidebarEl.getBoundingClientRect();
                return e.clientX >= r.left && e.clientX <= r.right &&
                       e.clientY >= r.top  && e.clientY <= r.bottom;
            }());

        if (inSidebar) {
            _mainScrollSpeed = 0;
            _setHint('drag-hint-top', false);
            _setHint('drag-hint-bottom', false);

            const r = sidebarEl.getBoundingClientRect();
            const headerH = document.getElementById('sidebar-header').offsetHeight;
            const relY = e.clientY - r.top - headerH;
            const h = r.height - headerH;
            if (relY < SIDEBAR_SCROLL_MARGIN) {
                _sidebarScrollSpeed = -DRAG_SCROLL_MAX * (1 - Math.max(0, relY) / SIDEBAR_SCROLL_MARGIN);
                _setHint('sidebar-hint-top', true);
                _setHint('sidebar-hint-bottom', false);
            } else if (relY > h - SIDEBAR_SCROLL_MARGIN) {
                _sidebarScrollSpeed = DRAG_SCROLL_MAX * (1 - Math.max(0, h - relY) / SIDEBAR_SCROLL_MARGIN);
                _setHint('sidebar-hint-bottom', true);
                _setHint('sidebar-hint-top', false);
            } else {
                _sidebarScrollSpeed = 0;
                _setHint('sidebar-hint-top', false);
                _setHint('sidebar-hint-bottom', false);
            }
        } else {
            _sidebarScrollSpeed = 0;
            _setHint('sidebar-hint-top', false);
            _setHint('sidebar-hint-bottom', false);

            const y = e.clientY;
            const h = window.innerHeight;
            if (y < DRAG_SCROLL_MARGIN) {
                _mainScrollSpeed = -DRAG_SCROLL_MAX * (1 - y / DRAG_SCROLL_MARGIN);
                _setHint('drag-hint-top', true);
                _setHint('drag-hint-bottom', false);
            } else if (y > h - DRAG_SCROLL_MARGIN) {
                _mainScrollSpeed = DRAG_SCROLL_MAX * (1 - (h - y) / DRAG_SCROLL_MARGIN);
                _setHint('drag-hint-bottom', true);
                _setHint('drag-hint-top', false);
            } else {
                _mainScrollSpeed = 0;
                _setHint('drag-hint-top', false);
                _setHint('drag-hint-bottom', false);
            }
        }

        if ((_mainScrollSpeed !== 0 || _sidebarScrollSpeed !== 0) && !_dragScrollFrame) {
            _dragScrollFrame = requestAnimationFrame(_dragScrollStep);
        }
    });

    function _stopDragScroll() {
        _mainScrollSpeed = 0;
        _sidebarScrollSpeed = 0;
        if (_dragScrollFrame) {
            cancelAnimationFrame(_dragScrollFrame);
            _dragScrollFrame = null;
        }
        ['drag-hint-top', 'drag-hint-bottom', 'sidebar-hint-top', 'sidebar-hint-bottom']
            .forEach(function (id) { _setHint(id, false); });
        _setDragOverBox(null);
        document.body.classList.remove('drag-active');
    }

    // toggle sidebar 按鈕
    const btnToggleSidebar = document.getElementById('btnToggleSidebar');
    const sidebarEl = document.getElementById('folder-sidebar');

    function isSidebarPinned() {
        return sidebarEl && sidebarEl.classList.contains('pinned');
    }

    if (btnToggleSidebar) {
        btnToggleSidebar.addEventListener('click', function () {
            if (!sidebarEl) return;
            const pinned = isSidebarPinned();
            sidebarEl.classList.toggle('pinned', !pinned);
            sidebarEl.classList.toggle('visible', !pinned);
            btnToggleSidebar.classList.toggle('active', !pinned);
            document.body.classList.toggle('sidebar-pinned', !pinned);
        });
    }

    // dragend — 拖曳結束，收起 sidebar（已 pinned 則保留）
    wrap.addEventListener('dragend', function () {
        _stopDragScroll();
        if (!isSidebarPinned()) {
            const sidebar = document.getElementById('folder-sidebar');
            if (sidebar) sidebar.classList.remove('visible');
        }
    });

    // 安全網：滑鼠移出視窗時也收起（QWebEngineView 有時不觸發 dragend）
    document.addEventListener('dragleave', function (e) {
        if (e.clientX <= 0 || e.clientY <= 0 ||
            e.clientX >= window.innerWidth || e.clientY >= window.innerHeight) {
            _stopDragScroll();
            if (!isSidebarPinned()) {
                const sidebar = document.getElementById('folder-sidebar');
                if (sidebar) sidebar.classList.remove('visible');
            }
        }
    });

    // === 事件委派：#navbox（breadcrumb） ===

    navbox.addEventListener('click', function (e) {
        const bc = e.target.closest('.breadcrumb');
        if (bc) {
            e.preventDefault();
            bridge.openFolder(bc.getAttribute('data-folder'));
        }
    });

    navbox.addEventListener('dragover', function (e) {
        if (e.target.closest('.breadcrumb')) {
            e.preventDefault();
        }
    });

    navbox.addEventListener('drop', function (e) {
        const bc = e.target.closest('.breadcrumb');
        if (bc) {
            e.preventDefault();
            const srcType = e.dataTransfer.getData('type');
            const srcPath = e.dataTransfer.getData('path');
            const targetPath = bc.getAttribute('data-folder');
            if (srcType === 'file' && srcPath && targetPath) {
                bridge.moveFile(srcPath, targetPath);
            }
        }
    });

    // === 資料夾 Sidebar ===

    function makeSidebarItem(path, label, depth, curDir) {
        const item = document.createElement('div');
        item.className = 'tree-node';
        item.setAttribute('data-folder', path);
        item.style.paddingLeft = (12 + depth * 16) + 'px';
        item.title = label;
        if (path === curDir) item.classList.add('current');
        item.textContent = label;
        item.addEventListener('click', function () { bridge.openFolder(path); });
        item.addEventListener('dragover', function (e) { e.preventDefault(); });
        item.addEventListener('dragenter', function () { item.classList.add('drag-over'); });
        item.addEventListener('dragleave', function () { item.classList.remove('drag-over'); });
        item.addEventListener('drop', function (e) {
            e.preventDefault();
            item.classList.remove('drag-over');
            const srcType = e.dataTransfer.getData('type');
            const srcPath = e.dataTransfer.getData('path');
            if (srcType === 'file') {
                bridge.moveFile(srcPath, path);
            } else if (srcType === 'folder') {
                if (srcPath !== path && !path.startsWith(srcPath + '\\')) {
                    bridge.moveFolder(srcPath, path);
                }
            }
        });
        return item;
    }

    function renderFolderSidebar(treeData, curDir) {
        const container = document.getElementById('sidebar-tree');
        if (!container) return;
        container.innerHTML = '';
        // 根目錄固定在最頂端
        if (window._baseImgDir) {
            container.appendChild(makeSidebarItem(window._baseImgDir, '圖庫', 0, curDir));
        }
        (treeData || []).forEach(function (node) {
            container.appendChild(makeSidebarItem(node.path, node.name, node.depth + 1, curDir));
        });
    }

    // === 頁面標題、數量與空資料夾提示 ===

    function updatePageHead() {
        const crumbs = document.querySelectorAll('.path .breadcrumb');
        const last = crumbs[crumbs.length - 1];
        const title = last ? last.textContent : '圖庫';
        document.getElementById('page-title').textContent = title;
        document.title = title + ' - Meme Gallery';

        const folderCount = wrap.querySelectorAll('.folderbox:not([data-up])').length;
        const imgCount = wrap.querySelectorAll('.imgbox').length;
        const parts = [];
        if (folderCount) parts.push(folderCount + ' 個資料夾');
        if (imgCount) parts.push(imgCount + ' 張圖片');
        document.getElementById('page-meta').textContent = parts.join('，');

        if (!folderCount && !imgCount) {
            const empty = document.createElement('div');
            empty.className = 'empty-state';
            empty.innerHTML = '<p><strong>這個資料夾還沒有圖片。</strong></p>' +
                '<p>按 Ctrl+V 貼上剪貼簿裡的圖片，或用「LINE 貼圖」下載整組貼圖。</p>';
            wrap.appendChild(empty);
        }
        document.getElementById('search-empty').hidden = true;
    }

    window.syncFolderSidebar = function () {
        renderFolderSidebar(window._folderTreeData, getCurrentDir());
        updatePageHead();
    };

    renderFolderSidebar(window._folderTreeData, getCurrentDir());
    updatePageHead();

    // === 跨資料夾搜尋功能 ===

    const searchInput = document.getElementById('searchInput');
    const clearSearch = document.getElementById('clearSearch');
    const btnBackToSearch = document.getElementById('btnBackToSearch');
    let _isSearchMode = false;
    let _lastSearchQuery = '';
    let _navigatingFromSearch = false;
    let _searchSeq = 0;
    let _searchTimer = null;

    function _escapeAttr(s) {
        return _escapeHtml(s).replace(/"/g, '&quot;');
    }

    function renderSearchResults(query, data) {
        const folders = data.folders || [];
        const images = data.images || [];
        const truncated = !!data.truncated;

        let html = '';
        if (folders.length) {
            let fHtml = '';
            folders.forEach(function (f) {
                const iconHtml = f.thumb
                    ? `<div class="foldericon"><img src="${_escapeAttr(f.thumb)}" class="folderthumb" loading="lazy" draggable="false" /></div>`
                    : '<div class="foldericon is-empty"></div>';
                fHtml += `<div class="folderbox" data-folder="${_escapeAttr(f.path)}" draggable="true">${iconHtml}<div class="foldername" title="${_escapeAttr(f.rel)}">${_escapeHtml(f.name)}</div></div>`;
            });
            html += `<section class="folder-shelf">${fHtml}</section>`;
        }
        if (images.length) {
            let iHtml = '';
            images.forEach(function (img) {
                const animAttr = img.animated ? ' loop data-animated="1"' : '';
                iHtml += `<div class="imgbox"><span class="img-folder-badge" title="${_escapeAttr(img.relFolder)}">${_escapeHtml(img.folderName)}</span><img src="${_escapeAttr(img.url)}" data-path="${_escapeAttr(img.path)}" data-folder="${_escapeAttr(img.folder)}" alt="${_escapeAttr(img.name)}"${animAttr} loading="lazy" draggable="true" /><div class="imgname" title="${_escapeAttr(img.name)}">${_escapeHtml(img.name)}</div></div>`;
            });
            html += `<section class="img-grid">${iHtml}</section>`;
        }

        wrap.innerHTML = html;
        document.getElementById('page-title').textContent = `搜尋「${query}」`;
        document.title = `搜尋「${query}」 - Meme Gallery`;
        const parts = [];
        if (folders.length) parts.push(folders.length + ' 個資料夾');
        if (images.length) parts.push(images.length + ' 張圖片');
        let meta = parts.join('，');
        if (truncated) meta += (meta ? '（僅顯示前 500 筆）' : '僅顯示前 500 筆');
        document.getElementById('page-meta').textContent = meta;
        document.getElementById('search-empty').hidden = (folders.length + images.length) > 0;
        if (btnBackToSearch) btnBackToSearch.hidden = true;
    }

    function runSearch(immediate) {
        const val = searchInput.value.trim();
        if (_searchTimer) {
            clearTimeout(_searchTimer);
            _searchTimer = null;
        }
        if (!val) {
            _lastSearchQuery = '';
            if (btnBackToSearch) btnBackToSearch.hidden = true;
            if (_isSearchMode) {
                _isSearchMode = false;
                bridge.openFolder(getCurrentDir());
            }
            return;
        }
        if (immediate) {
            execSearch(val);
        } else {
            _searchTimer = setTimeout(function () { execSearch(val); }, 250);
        }
    }

    function execSearch(val) {
        const seq = ++_searchSeq;
        _isSearchMode = true;
        _lastSearchQuery = val;
        bridge.searchImages(val, function (jsonStr) {
            if (seq !== _searchSeq) return;
            let data = { folders: [], images: [], truncated: false };
            try { data = JSON.parse(jsonStr); } catch (e) { /* noop */ }
            renderSearchResults(val, data);
        });
    }

    window.isSearchMode = function () { return _isSearchMode; };

    // 檔案異動後以原關鍵字重新搜尋，讓使用者留在搜尋結果
    window.refreshSearch = function () {
        if (_isSearchMode && _lastSearchQuery) execSearch(_lastSearchQuery);
    };

    // AI 命名改檔名後，就地更新畫面上指向舊檔名的圖片與資料夾縮圖
    window.onFileRenamed = function (oldPath, newPath, newName, oldUrl, newUrl) {
        wrap.querySelectorAll('.imgbox img').forEach(function (img) {
            if (img.getAttribute('data-path') !== oldPath) return;
            img.setAttribute('data-path', newPath);
            img.setAttribute('alt', newName);
            img.setAttribute('src', newUrl);
            const label = img.closest('.imgbox').querySelector('.imgname');
            if (label) {
                label.textContent = newName;
                label.title = newName;
            }
        });
        wrap.querySelectorAll('img.folderthumb').forEach(function (img) {
            if ((img.getAttribute('src') || '').split('?')[0] === oldUrl) img.setAttribute('src', newUrl);
        });
    };

    function returnToSearch() {
        if (!_lastSearchQuery || _isSearchMode) return;
        searchInput.value = _lastSearchQuery;
        if (btnBackToSearch) btnBackToSearch.hidden = true;
        runSearch(true);
    }

    window.onFolderLoaded = function () {
        // 取消尚未觸發或進行中的搜尋，避免稍後蓋掉剛開啟的資料夾
        clearTimeout(_searchTimer);
        _searchTimer = null;
        _searchSeq++;
        if (_navigatingFromSearch && _lastSearchQuery) {
            _navigatingFromSearch = false;
            _isSearchMode = false;
            if (searchInput) searchInput.value = '';
            if (btnBackToSearch) btnBackToSearch.hidden = false;
        } else {
            _navigatingFromSearch = false;
            _isSearchMode = false;
            _lastSearchQuery = '';
            if (searchInput) searchInput.value = '';
            if (btnBackToSearch) btnBackToSearch.hidden = true;
        }
    };

    if (searchInput) {
        searchInput.addEventListener('input', function () { runSearch(false); });
        searchInput.addEventListener('keydown', function (e) {
            if (e.key === 'Escape') {
                searchInput.value = '';
                runSearch(true);
            }
        });
    }
    if (clearSearch) {
        clearSearch.addEventListener('click', function () {
            searchInput.value = '';
            runSearch(true);
            searchInput.focus();
        });
    }
    if (btnBackToSearch) {
        btnBackToSearch.addEventListener('click', returnToSearch);
    }
    document.addEventListener('keydown', function (e) {
        if (e.altKey && e.key === 'ArrowLeft' && _lastSearchQuery && !_isSearchMode) {
            e.preventDefault();
            returnToSearch();
        }
    });
    document.addEventListener('mouseup', function (e) {
        if (e.button === 3 && _lastSearchQuery && !_isSearchMode) {
            e.preventDefault();
            returnToSearch();
        }
    });

    // === 設定視窗 ===

    const modal = document.getElementById("configsMenu");
    const btnSettings = document.getElementById("btnSettings");
    const closeBtn = document.getElementById("closeSettings");

    function loadDepthConfig() {
        bridge.loadConfig('folderTreeDepth', function (val) {
            const depth = val || '3';
            document.querySelectorAll('#depthOptions li').forEach(function (li) {
                li.classList.toggle('active', li.dataset.value === depth);
            });
        });
    }

    function loadOllamaConfig() {
        bridge.loadConfig('ollamaNaming', function (val) {
            const enabled = val === 'true' ? 'true' : 'false';
            document.querySelectorAll('#ollamaNamingOptions li').forEach(function (li) {
                li.classList.toggle('active', li.dataset.value === enabled);
            });
            const row = document.getElementById('ollamaModelRow');
            if (row) row.hidden = enabled !== 'true';
        });
        bridge.loadConfig('ollamaModel', function (val) {
            const input = document.getElementById('ollamaModelInput');
            if (input) input.value = val || 'qwen3.5:9b';
        });
    }

    function loadClickConfig() {
        bridge.loadConfig('imgClickAction', function (val) {
            const cur = (val === 'zoom-copy' || val === 'copy-zoom') ? val : 'copy';
            imgClickAction = cur;
            document.querySelectorAll('#imgClickOptions li').forEach(function (li) {
                li.classList.toggle('active', li.dataset.value === cur);
            });
        });
        bridge.loadConfig('folderClickAction', function (val) {
            const cur = val === 'click' ? 'click' : 'dblclick';
            folderClickAction = cur;
            document.querySelectorAll('#folderClickOptions li').forEach(function (li) {
                li.classList.toggle('active', li.dataset.value === cur);
            });
        });
    }

    function loadFolderSortConfig() {
        bridge.loadConfig('folderSort', function (val) {
            const cur = (val === 'date-desc' || val === 'date-asc') ? val : 'name';
            document.querySelectorAll('#folderSortOptions li').forEach(function (li) {
                li.classList.toggle('active', li.dataset.value === cur);
            });
        });
    }

    function loadFontSizeConfig() {
        bridge.loadConfig('fontSize', function (val) {
            const cur = (val === '18' || val === '20') ? val : '16';
            document.querySelectorAll('#fontSizeOptions li').forEach(function (li) {
                li.classList.toggle('active', li.dataset.value === cur);
            });
        });
    }

    // 打開設定視窗
    btnSettings.addEventListener("click", () => {
        modal.style.display = "block";
        loadConfig();
        loadDepthConfig();
        loadOllamaConfig();
        loadClickConfig();
        loadFolderSortConfig();
        loadFontSizeConfig();
    });

    function loadConfig() {
        bridge.loadConfig("theme", (theme) => {
            // 先清掉所有 active
            document.querySelectorAll('#themeOptions li')
                .forEach(opt => opt.classList.remove('active'));

            // 設定目前主題為 active
            const activeOpt = document.querySelector(`#themeOptions li[data-value="${theme}"]`);
            if (activeOpt) {
                activeOpt.classList.add('active');
            }
        });
    }

    // 關閉設定視窗
    closeBtn.addEventListener("click", () => {
        modal.style.display = "none";
    });

    // 點背景也能關閉
    window.addEventListener("click", (event) => {
        if (event.target === modal) {
            modal.style.display = "none";
        }
    });

    document.querySelectorAll('#themeOptions li').forEach(li => {
        li.addEventListener('click', () => {
            // 先清掉所有 active
            document.querySelectorAll('#themeOptions li')
                .forEach(opt => opt.classList.remove('active'));

            // 設定目前被點的為 active
            li.classList.add('active');

            // 取出 data-value
            const themeClass = li.dataset.value;

            // 移除舊的 theme class（保留側欄釘選等其他狀態）
            [...document.body.classList]
                .filter(c => c.startsWith('theme-'))
                .forEach(c => document.body.classList.remove(c));

            // 如果不是預設，就套用新主題
            if (themeClass) {
                document.body.classList.add(themeClass);
            }
            bridge.saveConfig("theme", themeClass);
        });
    });

    document.querySelectorAll('#depthOptions li').forEach(function (li) {
        li.addEventListener('click', function () {
            document.querySelectorAll('#depthOptions li').forEach(l => l.classList.remove('active'));
            li.classList.add('active');
            bridge.saveConfig('folderTreeDepth', li.dataset.value);
            bridge.openFolder(getCurrentDir());
        });
    });

    document.querySelectorAll('#ollamaNamingOptions li').forEach(function (li) {
        li.addEventListener('click', function () {
            document.querySelectorAll('#ollamaNamingOptions li').forEach(l => l.classList.remove('active'));
            li.classList.add('active');
            bridge.saveConfig('ollamaNaming', li.dataset.value);
            const row = document.getElementById('ollamaModelRow');
            if (row) row.hidden = li.dataset.value !== 'true';
        });
    });

    const ollamaModelInput = document.getElementById('ollamaModelInput');
    if (ollamaModelInput) {
        ollamaModelInput.addEventListener('change', function () {
            const val = ollamaModelInput.value.trim() || 'qwen3.5:9b';
            ollamaModelInput.value = val;
            bridge.saveConfig('ollamaModel', val);
        });
    }

    document.querySelectorAll('#imgClickOptions li').forEach(function (li) {
        li.addEventListener('click', function () {
            document.querySelectorAll('#imgClickOptions li').forEach(l => l.classList.remove('active'));
            li.classList.add('active');
            imgClickAction = li.dataset.value;
            bridge.saveConfig('imgClickAction', imgClickAction);
        });
    });

    document.querySelectorAll('#folderClickOptions li').forEach(function (li) {
        li.addEventListener('click', function () {
            document.querySelectorAll('#folderClickOptions li').forEach(l => l.classList.remove('active'));
            li.classList.add('active');
            folderClickAction = li.dataset.value;
            bridge.saveConfig('folderClickAction', folderClickAction);
        });
    });

    document.querySelectorAll('#folderSortOptions li').forEach(function (li) {
        li.addEventListener('click', function () {
            document.querySelectorAll('#folderSortOptions li').forEach(l => l.classList.remove('active'));
            li.classList.add('active');
            bridge.saveConfig('folderSort', li.dataset.value);
            bridge.openFolder(getCurrentDir());
        });
    });

    document.querySelectorAll('#fontSizeOptions li').forEach(function (li) {
        li.addEventListener('click', function () {
            document.querySelectorAll('#fontSizeOptions li').forEach(l => l.classList.remove('active'));
            li.classList.add('active');
            const sz = li.dataset.value;
            document.documentElement.style.fontSize = sz + 'px';
            bridge.saveConfig('fontSize', sz);
        });
    });

    // === 去背預覽視窗 ===
    const bgRemoveModal = document.getElementById('bgRemoveModal');
    const bgRemovePreviewImg = document.getElementById('bgRemovePreviewImg');
    const bgRemoveOkBtn = document.getElementById('bgRemoveOkBtn');
    const bgRemoveCancelBtn = document.getElementById('bgRemoveCancelBtn');
    const closeBgRemove = document.getElementById('closeBgRemove');
    let bgRemoveTargetPath = null;

    function openBgRemovePreview(path, previewDataUrl) {
        bgRemoveTargetPath = path;
        bgRemovePreviewImg.src = previewDataUrl;
        bgRemoveModal.style.display = 'block';
    }

    function closeBgRemoveModal(shouldCancelOnBackend) {
        if (shouldCancelOnBackend && bgRemoveTargetPath) {
            bridge.cancelRemoveBackground(bgRemoveTargetPath);
        }
        bgRemoveModal.style.display = 'none';
        bgRemovePreviewImg.src = '';
        bgRemoveTargetPath = null;
    }

    bgRemoveOkBtn.addEventListener('click', () => {
        if (!bgRemoveTargetPath) return;
        bridge.confirmRemoveBackground(bgRemoveTargetPath);
        bgRemoveModal.style.display = 'none';
        bgRemovePreviewImg.src = '';
        bgRemoveTargetPath = null;
    });

    bgRemoveCancelBtn.addEventListener('click', () => closeBgRemoveModal(true));
    closeBgRemove.addEventListener('click', () => closeBgRemoveModal(true));
    window.addEventListener('click', (event) => {
        if (event.target === bgRemoveModal) closeBgRemoveModal(true);
    });

    // Esc 關閉開啟中的視窗
    document.addEventListener('keydown', function (e) {
        if (e.key !== 'Escape') return;
        if (zoomOverlay && !zoomOverlay.hidden) {
            closeZoom();
            return;
        }
        if (bgRemoveModal.style.display === 'block') closeBgRemoveModal(true);
        [modal, document.getElementById('aboutModal')].forEach(function (m) {
            if (m.style.display === 'block') m.style.display = 'none';
        });
    });

    // === 關於視窗 ===
    const aboutModal = document.getElementById('aboutModal');
    const btnAbout = document.getElementById('btnAbout');
    const closeAbout = document.getElementById('closeAbout');

    function renderChangelog(md) {
        const esc = s => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
        let html = '';
        let inList = false;
        let firstH2 = true;
        for (const line of md.split('\n')) {
            if (line.startsWith('## ')) {
                if (inList) { html += '</ul>'; inList = false; }
                if (!firstH2) html += '<hr class="cl-sep">';
                firstH2 = false;
                html += `<h2>${esc(line.slice(3))}</h2>`;
            } else if (line.startsWith('### ')) {
                if (inList) { html += '</ul>'; inList = false; }
                html += `<h3>${esc(line.slice(4))}</h3>`;
            } else if (line.startsWith('# ')) {
                if (inList) { html += '</ul>'; inList = false; }
                html += `<h1>${esc(line.slice(2))}</h1>`;
            } else if (line.startsWith('- ')) {
                if (!inList) { html += '<ul>'; inList = true; }
                html += `<li>${esc(line.slice(2))}</li>`;
            } else {
                if (inList) { html += '</ul>'; inList = false; }
            }
        }
        if (inList) html += '</ul>';
        return html;
    }

    btnAbout.addEventListener('click', () => {
        bridge.getAppVersion((version) => {
            document.getElementById('aboutVersion').textContent = `版本 ${version}`;
        });
        bridge.getChangelog((content) => {
            document.getElementById('changelogContent').innerHTML = renderChangelog(content);
        });
        aboutModal.style.display = 'block';
    });

    closeAbout.addEventListener('click', () => {
        aboutModal.style.display = 'none';
    });

    window.addEventListener('click', (event) => {
        if (event.target === aboutModal) {
            aboutModal.style.display = 'none';
        }
    });

});
