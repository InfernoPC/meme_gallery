# pip install PyQt6 PyQt6-WebEngine
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QUrl
from PyQt6.QtGui import QIcon
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWebChannel import QWebChannel
import sys, os, json, traceback
import pathlib
from datetime import datetime

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
ERROR_LOG_FILE = os.path.join(PROJECT_ROOT, 'error.log')
sys.path.append(PROJECT_ROOT)

from util.bridge import Bridge
from util.media import cleanup_gif_temp, is_animated_image

EXTS = ('.png', '.apng', '.gif', '.jpg', '.jpeg', '.webp')


def _excepthook(exc_type, exc_value, exc_tb):
  # 捕捉未處理例外（含 PyQt6 slot 內例外），寫入專案根目錄 error.log，避免程式直接結束
  timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
  formatted = ''.join(traceback.format_exception(exc_type, exc_value, exc_tb))
  entry = f'[{timestamp}]\n{formatted}\n'
  try:
    with open(ERROR_LOG_FILE, 'a', encoding='utf-8') as f:
      f.write(entry)
  except OSError:
    pass
  if sys.stderr is not None:
    try:
      sys.stderr.write(entry)
      sys.stderr.flush()
    except OSError:
      pass


sys.excepthook = _excepthook

def file_url_with_cache_bust(fpath):
  # QWebEngineView 會依 URL 快取已解碼的圖片資源，檔案內容被覆寫（例如去背）但路徑不變時
  # 若不帶上依 mtime 產生的查詢字串，重新整理頁面仍會顯示快取的舊圖
  try:
    mtime = int(os.path.getmtime(fpath) * 1000)
  except OSError:
    mtime = 0
  return f'{QUrl.fromLocalFile(fpath).toString()}?v={mtime}'

def _folder_ctime(path):
  try:
    st = os.stat(path)
    return getattr(st, 'st_birthtime', st.st_ctime)
  except OSError:
    return 0


def sort_folders(parent_dir, folder_names, sort_mode='name'):
  if sort_mode == 'date-desc':
    return sorted(
      folder_names,
      key=lambda n: (-_folder_ctime(os.path.join(parent_dir, n)), n.lower()),
    )
  if sort_mode == 'date-asc':
    return sorted(
      folder_names,
      key=lambda n: (_folder_ctime(os.path.join(parent_dir, n)), n.lower()),
    )
  return sorted(folder_names, key=lambda n: n.lower())


def build_folder_tree(path, depth, base_dir, current_depth=0, sort_mode='name'):
  if depth <= 0 or not os.path.isdir(path):
    return []
  result = []
  try:
    raw_items = [n for n in os.listdir(path) if os.path.isdir(os.path.join(path, n))]
    items = sort_folders(path, raw_items, sort_mode)
  except Exception:
    return []
  norm_base = os.path.normpath(base_dir)
  for name in items:
    child = os.path.abspath(os.path.join(path, name))
    try:
      if os.path.normpath(os.path.commonpath([child, norm_base])) != norm_base:
        continue
    except ValueError:
      continue
    result.append({"name": name, "path": child, "depth": current_depth})
    result.extend(build_folder_tree(child, depth - 1, base_dir, current_depth + 1, sort_mode))
  return result

def main():
  cleanup_gif_temp()
  # Windows 工作列顯示自訂圖示，需在建立 QApplication 前設定 AppUserModelID
  if sys.platform == 'win32':
    try:
      import ctypes
      ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('InfernoPC.MemeGallery')
    except Exception:
      pass

  app = QApplication(sys.argv)
  icon_path = os.path.join(PROJECT_ROOT, 'favicon.ico')
  app_icon = QIcon(icon_path)
  app.setWindowIcon(app_icon)

  base_img_dir = os.path.join(PROJECT_ROOT, 'img')
  cur_dir = base_img_dir
  if len(sys.argv) > 1:
    arg_path = sys.argv[1]
    if os.path.isabs(arg_path):
      cur_dir = arg_path
    else:
      cur_dir = os.path.abspath(arg_path)
  if not os.path.isdir(cur_dir):
    cur_dir = base_img_dir

  view = QWebEngineView()
  view.setWindowTitle("Meme Gallery")
  view.setWindowIcon(app_icon)

  # 快取模板（只讀一次）
  template_path = pathlib.Path(__file__).parent / 'static' / 'template.html'
  with open(template_path, encoding='utf-8') as f:
    html_tpl = f.read()

  first_load = True

  def build_folder_tags(sort_mode='name'):
    folder_tags = ''
    # 非最上層才顯示 ..
    if os.path.normpath(cur_dir) != os.path.normpath(base_img_dir):
      parent_path = os.path.dirname(cur_dir)
      folder_tags += f'''
        <div class="folderbox" data-folder="{parent_path}" data-up="1">
          <div class="foldericon is-up"></div>
          <div class="foldername">回上一層</div>
        </div>'''

    items = os.listdir(cur_dir)
    folders = sort_folders(cur_dir, [f for f in items if os.path.isdir(os.path.join(cur_dir, f))], sort_mode)
    for folder in folders:
      folder_path = os.path.abspath(os.path.join(cur_dir, folder))
      try:
        sub_items = os.listdir(folder_path)
      except Exception:
        sub_items = []
      sub_imgs = [f for f in sub_items if f.lower().endswith(EXTS)]

      if sub_imgs:
        first_img = os.path.join(folder_path, sub_imgs[0])
        first_img_url = file_url_with_cache_bust(first_img)
        folder_icon_html = f'''
          <div class="foldericon">
            <img src="{first_img_url}" class="folderthumb" loading="lazy" draggable="false" />
          </div>'''
      else:
        folder_icon_html = '<div class="foldericon is-empty"></div>'

      folder_tags += f'''
        <div class="folderbox" data-folder="{folder_path}" draggable="true">
          {folder_icon_html}
          <div class="foldername" title="{folder}">{folder}</div>
        </div>'''
    if not folder_tags:
      return ''
    return f'<section class="folder-shelf">{folder_tags}</section>'

  def build_img_tags():
    items = os.listdir(cur_dir)
    img_files = [f for f in items if f.lower().endswith(EXTS)]

    img_tags = ''
    for fname in img_files:
      fpath = os.path.abspath(os.path.join(cur_dir, fname))
      furl = file_url_with_cache_bust(fpath)
      ext = os.path.splitext(fname)[1].lower()
      animated = is_animated_image(fpath)
      loop_attr = ' loop' if animated else ''
      anim_attr = ' data-animated="1"' if animated else ''
      img_tags += f'<div class="imgbox"><img src="{furl}" data-path="{fpath}" alt="{fname}"{loop_attr}{anim_attr} loading="lazy" draggable="true" /><div class="imgname" title="{fname}">{fname}</div></div>'
    if not img_tags:
      return ''
    return f'<section class="img-grid">{img_tags}</section>'

  def build_breadcrumb():
    rel_parts = []
    cur = cur_dir
    while True:
      if os.path.normpath(cur) == os.path.normpath(base_img_dir):
        rel_parts.append(('圖庫', base_img_dir))
        break
      rel_parts.append((os.path.basename(cur), cur))
      cur = os.path.dirname(cur)
    rel_parts = rel_parts[::-1]
    breadcrumb = []
    for name, abspath in rel_parts:
      breadcrumb.append(f'<a href="#" class="breadcrumb" data-folder="{abspath}">{name}</a>')
    return ' / '.join(breadcrumb)

  def reload_dir(target_dir):
    nonlocal cur_dir
    if target_dir == '..':
      parent = os.path.dirname(cur_dir)
      # 不可超過 base_img_dir
      if os.path.commonpath([parent, base_img_dir]) == base_img_dir:
        cur_dir = parent
    else:
      if os.path.isdir(target_dir):
        # 防止跳出 base_img_dir
        if os.path.commonpath([os.path.abspath(target_dir), base_img_dir]) == base_img_dir:
          cur_dir = os.path.abspath(target_dir)
    show_dir()

  def refresh_view():
    # 搜尋模式下檔案異動後使用：保留目前目錄；若目前目錄已被移動或刪除，退回最近的上層
    nonlocal cur_dir
    while not os.path.isdir(cur_dir) and os.path.normpath(cur_dir) != os.path.normpath(base_img_dir):
      cur_dir = os.path.dirname(cur_dir)
    show_dir(keep_search=True)

  def show_dir(keep_search=False):
    nonlocal first_load
    folder_sort = bridge.loadConfig('folderSort') or 'name'
    folder_tags = build_folder_tags(folder_sort)
    img_tags = build_img_tags()
    breadcrumb = build_breadcrumb()
    default_theme = bridge.loadConfig('theme')

    try:
      tree_depth = int(bridge.loadConfig('folderTreeDepth') or '3')
    except ValueError:
      tree_depth = 3
    tree_data = build_folder_tree(base_img_dir, tree_depth, os.path.abspath(base_img_dir), sort_mode=folder_sort)
    tree_json = json.dumps(tree_data, ensure_ascii=False)
    base_img_dir_json = json.dumps(os.path.abspath(base_img_dir), ensure_ascii=False)

    if first_load:
      first_load = False
      font_size = bridge.loadConfig('fontSize')
      if font_size not in ('16', '18', '20'):
        font_size = '16'
      html = html_tpl.replace('{{folder_tags}}', folder_tags) \
        .replace('{{img_tags}}', img_tags) \
        .replace('{{rel_path}}', breadcrumb) \
        .replace('{{cur_dir}}', os.path.abspath(cur_dir)) \
        .replace('{{default_theme}}', default_theme) \
        .replace('{{font_size}}', font_size) \
        .replace('{{folder_tree_json}}', tree_json) \
        .replace('{{base_img_dir_json}}', base_img_dir_json)
      project_root = pathlib.Path(__file__).parent
      base_url = QUrl.fromLocalFile(str(project_root) + os.sep)
      view.setHtml(html, baseUrl=base_url)
    else:
      # 局部更新：只替換內容，不重建整個頁面
      wrap_content = folder_tags + img_tags
      js = (
        # 留在搜尋時由 refreshSearch 重繪，不先放資料夾內容以免閃爍
        ('' if keep_search else f"document.getElementById('wrap').innerHTML = {json.dumps(wrap_content)};")
        + f"document.querySelector('.path').innerHTML = {json.dumps(breadcrumb)};"
        f"document.querySelector('.path').setAttribute('data-curr-dir', {json.dumps(os.path.abspath(cur_dir))});"
        f"window._folderTreeData = {tree_json};"
        f"window._baseImgDir = {base_img_dir_json};"
        f"if (window.syncFolderSidebar) window.syncFolderSidebar();"
        + (
          "if (window.refreshSearch) window.refreshSearch();" if keep_search
          else "if (window.onFolderLoaded) window.onFolderLoaded();"
        )
      )
      view.page().runJavaScript(js)

  channel = QWebChannel(view.page())
  bridge = Bridge(reload_dir, view, refresh_view)
  channel.registerObject("bridge", bridge)
  view.page().setWebChannel(channel)

  show_dir()
  view.resize(1000, 800)
  view.show()
  return app.exec()

if __name__ == "__main__":
    sys.exit(main())
