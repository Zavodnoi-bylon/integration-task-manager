import re
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlsplit

from dest_miniapp.api import _versioned_index
from test_api import make_client


class AssetVersionTests(unittest.TestCase):
    def test_served_page_loads_versioned_assets_without_changing_their_content(self):
        client,_=make_client()
        response=client.get('/')
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.headers['cache-control'],'no-store')
        urls=re.findall(r'(?:src|href)="(/assets/[^"]+)"',response.text)
        self.assertEqual(len(urls),4)
        self.assertTrue(any("/creation-diagnostics.js?v=" in url for url in urls))
        for url in urls:
            self.assertRegex(url,r'\?v=[0-9a-f]{12}$')
            versioned=client.get(url);plain=client.get(urlsplit(url).path)
            self.assertEqual(versioned.status_code,200)
            self.assertEqual(versioned.content,plain.content)

    def test_changed_script_gets_a_different_url_while_unchanged_assets_keep_theirs(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'assets').mkdir()
            names=['styles.css','form-drafts.js','app.js']
            (root/'index.html').write_text(''.join(f'<script src="/assets/{name}"></script>' for name in names))
            for name in names:(root/'assets'/name).write_text('first')
            before=re.findall(r'src="([^"]+)"',_versioned_index(root))
            (root/'assets/app.js').write_text('updated')
            after=re.findall(r'src="([^"]+)"',_versioned_index(root))
            self.assertEqual(before[:2],after[:2])
            self.assertNotEqual(before[2],after[2])
