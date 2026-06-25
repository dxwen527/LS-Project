import tempfile
import unittest
from pathlib import Path

from backend.app.shared.files import resolve_frontend_asset


class StaticFrontendResolutionTest(unittest.TestCase):
    def test_resolves_vue_index_and_assets_from_dist_without_hijacking_api(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            dist = Path(tmpdir)
            assets = dist / "assets"
            assets.mkdir()
            (dist / "index.html").write_text("<div id=\"app\">Vue Shell</div>", encoding="utf-8")
            (assets / "app.js").write_text("console.log('vue')", encoding="utf-8")

            self.assertEqual(resolve_frontend_asset("/", dist), (dist / "index.html", "text/html; charset=utf-8"))
            self.assertEqual(resolve_frontend_asset("/contracts/new", dist), (dist / "index.html", "text/html; charset=utf-8"))
            self.assertEqual(resolve_frontend_asset("/assets/app.js", dist), (assets / "app.js", "text/javascript; charset=utf-8"))
            self.assertIsNone(resolve_frontend_asset("/api/contracts/orders", dist))
            self.assertIsNone(resolve_frontend_asset("/downloads/order.docx", dist))


if __name__ == "__main__":
    unittest.main()
