# CLAUDE.md

本檔案為 Claude Code (claude.ai/code) 在此專案中工作時的指引。

## 專案概述

基於 PyQt6 的本地梗圖/貼圖庫桌面應用程式。採用混合架構：Python 後端 + HTML/CSS/JS 前端，透過 `QWebEngineView` 渲染，以 `QWebChannel` 進行通訊。

## 執行應用程式

```bash
# Windows（建議方式）- 自動處理 venv 與相依套件安裝
start.bat

# 手動執行
python -m venv .venv && .venv/Scripts/activate
pip install -r requirements.txt
python main.py [可選_img_路徑]
```

目前無自動化測試或 linting 設定。
`start.bat` 開啟時會透過 git 檢查版本差異，並詢問是否要更新 (git pull)。

## 架構

```
main.py                   → 應用程式入口。建立 QWebEngineView，以佔位符替換方式渲染 template.html
                            （{{folder_tags}}、{{img_tags}} 等）
util/bridge.py            → Bridge(QObject)：透過 QWebChannel 以 @pyqtSlot 暴露方法給 JS
util/stickerdownloader.py → QThread 工作執行緒，非同步下載 LINE 貼圖
static/template.html      → HTML 模板，含 {{placeholder}} 標籤，於渲染時替換
static/main.js            → 前端邏輯，透過 QWebChannel 呼叫 bridge.* 方法
static/style.css          → 匯入主題 CSS 檔案，定義版面配置
static/theme/*.css        → 以 CSS 自訂屬性定義的色彩主題
config.json               → 使用者偏好設定（如：主題），由 Bridge 讀寫
img/                      → 圖片儲存根目錄（安全沙盒邊界）
```

### 通訊模式

- **Python → JS**：`self.page.runJavaScript(code)` 注入通知（showHint）
- **JS → Python**：QWebChannel 初始化後透過 `bridge.methodName(args)` 呼叫
- **非同步作業**：QThread + QObject.moveToThread() 模式（參見 stickerdownloader.py），透過 progress/finished 信號回傳至 Bridge

### 模板渲染

main.py 透過替換 `static/template.html` 中的佔位符產生 HTML：
- `{{folder_tags}}` / `{{img_tags}}` - 網格內容
- `{{rel_path}}` - 麵包屑導覽
- `{{cur_dir}}` - 目前目錄路徑
- `{{default_theme}}` - CSS 主題類別

檔案操作後呼叫 `self.reload_func(path)` 重新渲染畫面。

## 關鍵模式

### 新增 Bridge 方法
1. 在 `Bridge` 類別（util/bridge.py）中新增 `@pyqtSlot(types...)` 方法
2. 在 JS 中透過 `bridge.newMethod(args)` 呼叫
3. 使用 `self.reload_func(path)` 在檔案變更後重新整理 UI
4. 使用 `self.showHint(msg, 'info'|'error', timeout)` 顯示通知

### 新增主題
1. 在 `static/theme/` 建立 CSS 檔案，定義 base.css 註解中列出的語意 token（`--bg`、`--surface`、`--accent` 等）
2. 在 `static/style.css` 中匯入
3. 在 template.html 設定選單中新增 `<li data-value="theme-name"><span class="swatch theme-name"></span>名稱</li>` 選項（色票會直接讀取該主題的 token）

## 重要限制

- Bridge 中所有檔案操作必須限制在 `img/` 目錄內（安全沙盒）
- 使用 `os.path.commonpath()` 檢查以防止目錄遍歷攻擊
- 支援圖片格式：`.png`、`.apng`、`.gif`、`.jpg`、`.jpeg`、`.webp`
- LINE 貼圖網址必須符合：`https://store.line.me/stickershop/product/{id}/...`
- 註解與 UI 文字使用繁體中文
- 路徑處理使用 `os.path` 以確保跨平台相容性

## commit 身分

- **作者用 Tim 的個人身分**：`Tim Chen <inferno6562@gmail.com>`，以 repo 本地設定（`git config --local user.name` / `user.email`）指定。這是個人 GitHub 專案（InfernoPC/meme_gallery），不使用公司的 ieiworld.com email；global 設定是公司 email，所以 commit 前請確認本地設定仍在。
- **只有實作 epic #10 的 commit 才加 Erica 為共同作者**：epic #10 是移植 Erica fork 版功能（GitHub issue #1～#9），實作這些 issue 的 commit 在訊息最後加上 trailer `Co-authored-by: Erica <ericayao@gmail.com>`（與其他 trailer，例如 Claude 的 Co-Authored-By 並列），因為那些功能是她原創的；其他 commit（例如 Tim 自己的新功能「補白邊」、文件修改）不加。（2026-12-11 Tim 更正：先前寫成「每個 commit 都要加」是錯的。）
- 已經 push 的歷史不改寫；身分或 trailer 有誤時，只能修正還沒 push 的 commit。

## 版本管理

每次 git commit 前，若有功能新增或修正，須同步更新以下兩個檔案：

- `version.py`：依 Semantic Versioning 規範調整版本號（無 `v` 前綴）
  - PATCH（1.0.**x**）：bug fix
  - MINOR（1.**x**.0）：新功能、向下相容
  - MAJOR（**x**.0.0）：破壞性變更
- `CHANGELOG.md`：在最上方新增對應版本區塊，格式參考現有條目

## 已知問題

- GIF 檔案可能只播放一次而非循環（QWebEngineView 渲染特性）
- 無自動化測試套件，目前依賴手動測試
