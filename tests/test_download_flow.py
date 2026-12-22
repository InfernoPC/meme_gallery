import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from util import stickerdownloader as sd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

try:
    import PyQt6.QtCore  # noqa: F401
    HAS_QT = True
except ImportError:  # CI 只裝輕量相依套件
    HAS_QT = False


class TestOllamaStatus(unittest.TestCase):
    def _status(self, installed, target):
        resp = mock.Mock()
        resp.json.return_value = {"models": [{"name": n} for n in installed]}
        with mock.patch.object(sd.requests, "get", return_value=resp):
            return sd.ollama_status(target)

    def test_exact_and_latest(self):
        self.assertTrue(self._status(["qwen3.5:9b"], "qwen3.5:9b")[0])
        self.assertTrue(self._status(["qwen3.5:latest"], "qwen3.5")[0])

    def test_untagged_name_does_not_match_other_tag(self):
        ok, reason = self._status(["qwen3.5:9b"], "qwen3.5")
        self.assertFalse(ok)
        self.assertIn("qwen3.5:9b", reason)


# 在子行程執行：QThread 過早銷毀是 qFatal，會直接終止整個行程
CRASH_SCRIPT = """
from unittest.mock import MagicMock
from PyQt6.QtCore import QCoreApplication, QTimer
from util.bridge import Bridge
app = QCoreApplication([])
view = MagicMock()
b = Bridge(lambda *a: None, view)
runs = []
def step():
    if b._downloading:
        return
    if len(runs) == 3:
        app.quit()
        return
    runs.append(1)
    b.downloadLineSticker('bad', '.')
t = QTimer(); t.timeout.connect(step); t.start(10)
QTimer.singleShot(8000, lambda: app.exit(3))
code = app.exec()
calls = [c.args[0] for c in view.page().runJavaScript.call_args_list]
assert sum('onDownloadDone' in c for c in calls) == 3, calls
print('OK', code)
"""


@unittest.skipUnless(HAS_QT, "需要 PyQt6")
class TestDownloadThread(unittest.TestCase):
    def test_repeated_downloads_do_not_crash(self):
        env = dict(os.environ, PYTHONPATH=ROOT)
        r = subprocess.run([sys.executable, "-c", CRASH_SCRIPT], cwd=ROOT, env=env,
                           capture_output=True, text=True, timeout=30)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "OK 0"), r.stderr)

    def test_ai_rename_reports_paths_and_navigates_once(self):
        meta = {"title": {"en": "Pack"}, "stickers": [{"id": 1}]}

        def fake_get(url, **_):
            resp = mock.Mock(status_code=200, content=b"x")
            resp.json.return_value = meta
            return resp

        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(sd.requests, "get", side_effect=fake_get), \
                mock.patch.object(sd, "ollama_status", return_value=(True, "")), \
                mock.patch.object(sd, "ocr_chinese", return_value="收到"):
            from PyQt6.QtCore import Qt
            worker = sd.StickerDownloader("https://store.line.me/stickershop/product/1", tmp, use_ollama=True)
            finished, renamed = [], []
            worker.finished.connect(finished.append, Qt.ConnectionType.DirectConnection)
            worker.renamed.connect(lambda a, b: renamed.append((a, b)), Qt.ConnectionType.DirectConnection)
            worker.run()
            folder = os.path.join(tmp, "Pack")
            self.assertEqual(finished, [folder])
            self.assertEqual(renamed, [(os.path.join(folder, "line_sticker_01.png"),
                                        os.path.join(folder, "收到.png"))])


if __name__ == "__main__":
    unittest.main()
