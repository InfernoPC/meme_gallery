# Meme Gallery - Copilot Instructions

## 專案概述
基於 PyQt6 的本地梗圖/貼圖庫應用程式，透過 `QWebEngineView` 渲染網頁式 UI。架構採用 **Python 後端 + HTML/CSS/JS 前端** 模式，透過 `QWebChannel` 進行通訊。

## 架構
```
main.py          → PyQt6 應用程式入口，建立 QWebEngineView，渲染 template.html
util/bridge.py   → Bridge 類別：Python ↔ JavaScript 通訊，使用 @pyqtSlot 裝飾器
static/main.js   → 前端邏輯，透過 QWebChannel 呼叫 Bridge 方法
static/template.html → HTML 模板，含佔位符標籤（{{folder_tags}}、{{img_tags}} 等）
img/             → 梗圖根目錄（沙盒環境 - 使用者無法導覽至此目錄之上）
config.json      → 使用者偏好設定（如：主題選擇）
```

## 關鍵模式

### Python-JavaScript 通訊
- 後端透過 [util/bridge.py](util/bridge.py) 中的 `@pyqtSlot` 暴露方法
- 前端在 QWebChannel 初始化後透過 `bridge.methodName()` 呼叫
- 範例：`bridge.downloadLineSticker(url, curDir)` → `@pyqtSlot(str, str) def downloadLineSticker(...)`
- 使用 `showHint(msg, type, timeout)` 顯示使用者通知（透過 `runJavaScript` 注入）

### 模板渲染
- [main.py](main.py) 透過替換 [static/template.html](static/template.html) 中的佔位符產生 HTML：
  - `{{folder_tags}}` - 資料夾網格項目
  - `{{img_tags}}` - 圖片網格項目
  - `{{rel_path}}` - 麵包屑導覽
  - `{{cur_dir}}` - 目前目錄路徑
  - `{{default_theme}}` - CSS 主題類別

### 新增 Bridge 函式
1. 在 `Bridge` 類別中新增 `@pyqtSlot` 裝飾的方法
2. 在 JS 中透過 `bridge.newMethod(args)` 呼叫
3. 使用 `self.reload_func(path)` 在檔案操作後重新整理畫面
4. 使用 `self.showHint(msg, 'info'|'error')` 顯示通知

### 新增主題
1. 在 `static/theme/` 建立 CSS 檔案（參考 [base.css](static/theme/base.css) 模式）
2. 在 [static/style.css](static/style.css) 中 import
3. 在 [static/template.html](static/template.html) 設定選單中新增選項，設定 `data-value="theme-name"`

## 開發工作流程

### 執行應用程式
```bash
# Windows - 建議方式（自動處理 venv + 相依套件）
start.bat

# 手動執行
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements.txt
python main.py [可選_img_路徑]
```

### 主要相依套件
- `PyQt6`、`PyQt6-WebEngine` - GUI 框架
- `pillow` - 剪貼簿貼圖的圖片處理
- `beautifulsoup4`、`requests` - LINE 貼圖爬取

## 重要限制
- `Bridge` 中所有檔案操作必須限制在 `img/` 目錄內（安全沙盒）
- 使用 `os.path.commonpath()` 檢查以防止目錄遍歷攻擊
- 支援圖片格式：`.png`、`.apng`、`.gif`、`.jpg`、`.jpeg`、`.webp`
- LINE 貼圖網址必須符合：`https://store.line.me/stickershop/product/{id}/...`

## 已知問題
- **GIF 循環播放**：部分 GIF 檔案可能只播放一次而非循環 - 這是 QWebEngineView 的渲染特性
- **無自動化測試**：PyQt6 測試尚未實作；目前依賴手動測試

## 未來重構筆記
- **右鍵選單**：目前在 [main.js](static/main.js) 中透過 `createContextMenu()` 內嵌定義。若使用場景增加，考慮抽離為獨立模組

## 程式碼風格
- 註解與 UI 文字使用繁體中文
- 路徑處理使用 `os.path` 以確保跨平台相容性
- 非同步下載使用 `QThread` + `QObject.moveToThread()` 模式（參見 [stickerdownloader.py](util/stickerdownloader.py)）
- 因打包檔案過大，目前使用 `start.bat` 發布
