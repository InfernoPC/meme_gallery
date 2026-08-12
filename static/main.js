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
    if (hintTimer) clearTimeout(hintTimer);

    // 設定新的消失計時
    hintTimer = setTimeout(() => {
        hint.style.opacity = 0;
        hint.className = '';
        hintTimer = null;
    }, timeout);
};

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
            bridge.openFolder('img');
        });
    }

    const btnNewFolder = document.getElementById('btnNewFolder');
    if (btnNewFolder) {
        btnNewFolder.addEventListener('click', function () {
            let folderName = prompt('請輸入新資料夾名稱：');
            if (!folderName) return;
            folderName = folderName.trim();
            // 禁止非法字元: \/:*?"<>|
            if (!folderName || /[\\/:*?"<>|]/.test(folderName)) {
                alert('資料夾名稱不能包含以下字元：\\ / : * ? " < > |，且不能為空白');
                return;
            }
            bridge.createFolder(getCurrentDir(), folderName);
        });
    }

    const btnDownloadLineSticker = document.getElementById('btnDownloadLineSticker');
    if (btnDownloadLineSticker) {
        btnDownloadLineSticker.addEventListener('click', function () {
            const url = prompt('請輸入 Line 貼圖網址：\n例如 https://store.line.me/stickershop/product/18301599/zh-Hant');
            if (!url) return;
            bridge.downloadLineSticker(url, getCurrentDir());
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
            btn.className = 'context-menu-item';
            btn.textContent = item.label;
            btn.onclick = function () {
                item.action();
                menu.remove();
            };
            menu.appendChild(btn);
        });
        menu.style.left = x + 'px';
        menu.style.top = y + 'px';
        document.body.appendChild(menu);
        // 點擊其他地方關閉
        setTimeout(() => {
            document.addEventListener('click', function handler() {
                if (menu.parentNode) menu.remove();
                document.removeEventListener('click', handler);
            });
        }, 0);
    }

    // === 事件委派：#wrap（圖片 + 資料夾） ===

    // click — 圖片複製到剪貼簿
    wrap.addEventListener('click', function (e) {
        const img = e.target.closest('.imgbox img');
        if (img) {
            bridge.copyApngFile(img.getAttribute('data-path'));
            showHint('已複製檔案到剪貼簿');
        }
    });

    // dblclick — 資料夾導覽
    wrap.addEventListener('dblclick', function (e) {
        const box = e.target.closest('.folderbox');
        if (box) {
            bridge.openFolder(box.getAttribute('data-folder'));
        }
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
            createContextMenu([
                {
                    label: '開啟圖片',
                    action: function () { bridge.openFile(oldPath); }
                },
                {
                    label: '開啟所在位置',
                    action: function () { bridge.openInExplorer(oldPath); }
                },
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
                { separator: true },
                {
                    label: '變更名稱',
                    action: function () {
                        const input = prompt('變更檔案名稱：', base);
                        if (input && input !== base) {
                            bridge.renameFile(oldPath, input + ext);
                        }
                    }
                },
                {
                    label: '刪除圖片',
                    action: function () {
                        if (confirm('確定要刪除圖片嗎？')) {
                            bridge.deleteFile(oldPath);
                        }
                    }
                }
            ], e.clientX, e.clientY);
            return;
        }

        // 資料夾右鍵（.. 不顯示）
        const box = e.target.closest('.folderbox');
        if (box && box.dataset.up !== '1') {
            e.preventDefault();
            const oldPath = box.getAttribute('data-folder');
            const oldName = oldPath.split(/[/\\]/).pop();
            createContextMenu([
                {
                    label: '開啟所在位置',
                    action: function () { bridge.openInExplorer(oldPath); }
                },
                { separator: true },
                {
                    label: '變更名稱',
                    action: function () {
                        const input = prompt('變更資料夾名稱：', oldName);
                        if (input && input !== oldName) {
                            bridge.renameFolder(oldPath, input);
                        }
                    }
                },
                {
                    label: '刪除資料夾',
                    action: function () {
                        if (confirm('確定要刪除此資料夾及其所有內容嗎？')) {
                            bridge.deleteFolder(oldPath);
                        }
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
    wrap.addEventListener('dragover', function (e) {
        if (e.target.closest('.folderbox')) {
            e.preventDefault();
        }
    });

    // drop — 檔案/資料夾放置到目標資料夾
    wrap.addEventListener('drop', function (e) {
        const box = e.target.closest('.folderbox');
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
            const headerH = 32;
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
        item.style.paddingLeft = (16 + depth * 20) + 'px';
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
            container.appendChild(makeSidebarItem(window._baseImgDir, '🏠 img', 0, curDir));
        }
        (treeData || []).forEach(function (node) {
            container.appendChild(makeSidebarItem(node.path, '📁 ' + node.name, node.depth + 1, curDir));
        });
    }

    window.syncFolderSidebar = function () {
        renderFolderSidebar(window._folderTreeData, getCurrentDir());
    };

    renderFolderSidebar(window._folderTreeData, getCurrentDir());

    // === 搜尋功能 ===

    const searchInput = document.getElementById('searchInput');
    const clearSearch = document.getElementById('clearSearch');

    function filterImages() {
        const val = searchInput.value.trim().toLowerCase();
        document.querySelectorAll('.imgbox').forEach(function (box) {
            const img = box.querySelector('img');
            const name = img ? img.getAttribute('data-path').split(/[/\\]/).pop().toLowerCase() : '';
            if (!val || name.includes(val)) {
                box.style.display = '';
            } else {
                box.style.display = 'none';
            }
        });
    }
    if (searchInput) {
        searchInput.addEventListener('input', filterImages);
        searchInput.addEventListener('keydown', function (e) {
            if (e.key === 'Escape') {
                searchInput.value = '';
                filterImages();
            }
        });
    }
    if (clearSearch) {
        clearSearch.addEventListener('click', function () {
            searchInput.value = '';
            filterImages();
            searchInput.focus();
        });
    }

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

    // 打開設定視窗
    btnSettings.addEventListener("click", () => {
        modal.style.display = "block";
        loadConfig();
        loadDepthConfig();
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

            // 移除舊的 theme class
            document.body.className = "";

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
