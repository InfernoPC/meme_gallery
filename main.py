# pip install PyQt6 PyQt6-WebEngine
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QUrl
from PyQt6.QtGui import QIcon
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWebChannel import QWebChannel
import sys, os
import pathlib
sys.path.append(os.path.dirname(__file__))

from util.bridge import Bridge

def main():
  app = QApplication(sys.argv)

  base_img_dir = os.path.join(os.path.dirname(__file__), 'img')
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
  view.setWindowIcon(QIcon('favicon.ico'))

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

  def show_dir():
    # 支援 png, apng, gif, jpg
    exts = ('.png', '.apng', '.gif', '.jpg', '.jpeg')
    items = os.listdir(cur_dir)
    folders = [f for f in items if os.path.isdir(os.path.join(cur_dir, f))]
    img_files = [f for f in items if f.lower().endswith(exts)]


    folder_tags = ''
    # 非最上層才顯示 ..
    if os.path.normpath(cur_dir) != os.path.normpath(base_img_dir):
      parent_path = os.path.dirname(cur_dir)
      folder_tags += f'''
        <div class="folderbox" data-folder="{parent_path}" data-up="1">
          <div class="foldericon">⬆️</div>
          <div class="foldername">回上層</div>
        </div>'''
    for folder in folders:
      folder_path = os.path.abspath(os.path.join(cur_dir, folder))
      
      try:
        sub_items = os.listdir(folder_path)
      except Exception:
        sub_items = []
      sub_imgs = [f for f in sub_items if f.lower().endswith(exts)]
      
      if sub_imgs:
        first_img = os.path.join(folder_path, sub_imgs[0])
        first_img_url = QUrl.fromLocalFile(first_img).toString()
        folder_icon_html = f'''
          <div class="foldericon">
            📁
            <img src="{first_img_url}" class="folderthumb" />
          </div>'''
      else:
        folder_icon_html = '<div class="foldericon">📁</div>'

      folder_tags += f'''
        <div class="folderbox" data-folder="{folder_path}">
          {folder_icon_html}
          <div class="foldername">{folder}</div>
        </div>'''

    img_tags = ''
    for fname in img_files:
      fpath = os.path.abspath(os.path.join(cur_dir, fname))
      furl = QUrl.fromLocalFile(fpath).toString()
      ext = os.path.splitext(fname)[1].lower()
      # 針對 gif/apng 加上 loop 屬性（雖然大多數瀏覽器會自動循環）
      loop_attr = ' loop' if ext in ['.gif', '.apng'] else ''
      img_tags += f'<div class="imgbox"><img src="{furl}" data-path="{fpath}" alt="{fname}"{loop_attr} /><div class="imgname">{fname}</div></div>'


    # 產生可點擊 breadcrumb
    rel_parts = []
    cur = cur_dir
    while True:
      if os.path.normpath(cur) == os.path.normpath(base_img_dir):
        rel_parts.append(('img', base_img_dir))
        break
      rel_parts.append((os.path.basename(cur), cur))
      cur = os.path.dirname(cur)
    rel_parts = rel_parts[::-1]
    breadcrumb = []
    for name, abspath in rel_parts:
      breadcrumb.append(f'<a href="#" class="breadcrumb" data-folder="{abspath}">{name}</a>')
    rel_path = ' / '.join(breadcrumb)

    default_theme = bridge.loadConfig('theme')
    
    # 產生 rel_path_html 與 cur_dir 給模板
    rel_path_html = rel_path
    # 讀取外部 HTML template
    template_path = pathlib.Path(__file__).parent / 'static' / 'template.html'
    with open(template_path, encoding='utf-8') as f:
      html_tpl = f.read()
    html = html_tpl.replace('{{folder_tags}}', folder_tags) \
      .replace('{{img_tags}}', img_tags) \
      .replace('{{rel_path}}', rel_path_html) \
      .replace('{{cur_dir}}', cur_dir) \
      .replace('{{default_theme}}', default_theme)
    # baseUrl 設為專案根目錄，確保 static/ 可正確載入
    project_root = pathlib.Path(__file__).parent
    base_url = QUrl.fromLocalFile(str(project_root) + os.sep)
    view.setHtml(html, baseUrl=base_url)

  channel = QWebChannel(view.page())
  bridge = Bridge(reload_dir, view)
  channel.registerObject("bridge", bridge)
  view.page().setWebChannel(channel)

  show_dir()
  view.resize(1000, 800)
  view.show()
  return app.exec()

if __name__ == "__main__":
    sys.exit(main())
