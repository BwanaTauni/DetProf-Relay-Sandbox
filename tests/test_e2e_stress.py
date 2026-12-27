"""End-to-end HTTP stress checks for SVG upload, editing, and export."""
import json
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

from src.web import server
from src.web.api import ApiState


def designs():
    """Return five independent SVG edge cases with actual drawable paths."""
    return [
        ('small.svg', '<svg width="15mm" height="15mm" viewBox="0 0 15 15">'
         '<path fill="#c22" d="M1 1 L14 1 L7 14 Z"/></svg>'),
        ('hole.svg', '<svg width="30mm" height="20mm" viewBox="0 0 30 20">'
         '<path fill="#398" fill-rule="evenodd" '
         'd="M1 1 H29 V19 H1 Z M8 6 V14 H22 V6 Z"/></svg>'),
        ('gradient.svg', '<svg width="30mm" height="20mm" viewBox="0 0 30 20">'
         '<defs><linearGradient id="g"><stop stop-color="#e22"/>'
         '<stop offset="1" stop-color="#fc2"/></linearGradient></defs>'
         '<path fill="url(#g)" d="M2 2 H28 V18 H2 Z"/></svg>'),
        ('stroke.svg', '<svg width="30mm" height="20mm" viewBox="0 0 30 20">'
         '<path fill="none" stroke="#25a" stroke-width="2" '
         'd="M2 16 C8 1 20 1 28 16"/></svg>'),
        ('background.svg', '<svg width="30mm" height="20mm" viewBox="0 0 30 20">'
         '<rect width="30" height="20" fill="#eee"/>'
         '<path fill="#183" d="M3 3 H27 V17 H3 Z"/></svg>')]


def post(url, path, body, content_type='application/json'):
    """POST one API request and decode its JSON response."""
    data = body if isinstance(body, bytes) else json.dumps(body).encode()
    req = urllib.request.Request(url+path, data=data,
                                 headers={'Content-Type': content_type})
    with urllib.request.urlopen(req, timeout=90) as response:
        return json.loads(response.read())


class SvgStressTest(unittest.TestCase):
    """Exercise the production HTTP routes for a range of SVG primitives."""
    @classmethod
    def setUpClass(cls):
        server._STATE = ApiState()
        cls.http = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        cls.thread = threading.Thread(target=cls.http.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f'http://127.0.0.1:{cls.http.server_port}'

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()
        cls.thread.join(timeout=3)

    def test_browser_assets_and_size_recalculation(self):
        """Smoke-check editor assets and high-resolution plan-to-render UX."""
        with urllib.request.urlopen(self.url+'/',timeout=10) as response:
            page=response.read().decode()
        self.assertIn('editor.js',page)
        for asset,marker in (('editor.js','bindCanvasPointer'),
                             ('app.js','renderNow')):
            with urllib.request.urlopen(self.url+'/'+asset,timeout=10) as response:
                script=response.read().decode()
            self.assertIn(marker,script)
        svg='<svg width="20mm" height="20mm" viewBox="0 0 20 20">'
        svg+='<path fill="red" d="M1 1 L19 1 L10 19 Z"/></svg>'
        loaded=self.upload('ux.svg',svg,'/api/plan')
        self.assertTrue(loaded['preview'].startswith('data:image/svg+xml'))
        for size in (20,120):
            result=post(self.url,'/api/render',{'width_mm':size,'height_mm':size})
            self.assertEqual(result['tech']['width_mm'],size)
            self.assertGreater(result['tech']['stitches'],0)

    def test_region_thumbnails_and_vector_geometry_share_one_frame(self):
        """W56: контуры региона и его векторное кольцо лежат в одной системе."""
        svg = ('<svg width="30mm" height="20mm" viewBox="0 0 30 20">'
               '<path fill="#398" fill-rule="evenodd" '
               'd="M1 1 H29 V19 H1 Z M8 6 V14 H22 V6 Z"/></svg>')
        loaded = self.upload('frame.svg', svg, '/api/plan')
        regions = loaded['regions']
        self.assertTrue(regions)
        for region in regions:
            x0, y0, x1, y1 = region['bbox']
            for ring in region['thumbnail']:
                for x, y in ring:
                    self.assertGreaterEqual(x, x0 - 0.5)
                    self.assertLessEqual(x, x1 + 0.5)
                    self.assertGreaterEqual(y, y0 - 0.5)
                    self.assertLessEqual(y, y1 + 0.5)
            vector = region['vector']
            self.assertIn('ring', vector)
            self.assertIn('area', vector)
            if vector['ring']:
                self.assertGreater(vector['area'], 0.0)

    def upload(self, name, svg, route='/api/load'):
        boundary = 'stress-boundary'
        body = (f'--{boundary}\r\nContent-Disposition: form-data; '
                f'name="file"; filename="{name}"\r\n'
                'Content-Type: image/svg+xml\r\n\r\n').encode()
        body += svg.encode()+f'\r\n--{boundary}--\r\n'.encode()
        return post(self.url, route, body,
                    f'multipart/form-data; boundary={boundary}')

    def test_five_svg_cycles(self):
        """Render, edit, inspect DST paths, and export five SVG design classes."""
        for index, (name, svg) in enumerate(designs()):
            with self.subTest(svg=name):
                route = '/api/plan' if index == 0 else '/api/load'
                loaded = self.upload(name, svg, route)
                self.assertTrue(loaded['regions'], name)
                regions = {str(r['id']): dict(r) for r in loaded['regions']}
                target = next((r for r in regions.values()
                               if not r['is_background']), None)
                self.assertIsNotNone(target, name)
                target['type'] = 'tatami'
                ring = target['thumbnail'][0]
                ring[0][0] += .1
                for region in regions.values():
                    if region['is_background']:
                        region['enabled'] = False
                dims = 120 if index == 0 else loaded['width_mm']
                payload = {'regions': regions,
                           'thumbnail_frame': {'width': loaded['width'],
                                               'height': loaded['height']},
                           'width_mm': dims,
                           'height_mm': dims if index == 0 else loaded['height_mm'],
                           'density': 1.2, 'thread_width_mm': .35}
                for final in (False, True):
                    result = post(self.url, '/api/render',
                                  {**payload, 'final_quality': final})
                    self.assertGreater(result['tech']['stitches'], 0, name)
                    self.assertTrue(result['preview'].startswith('data:image/png;base64,'))
                dst = post(self.url, '/api/dst_preview', payload)
                self.assertTrue(dst['stitches'], name)
                for kind in ('DST', 'PES', 'EXP', 'PNG', 'TXT'):
                    exported = post(self.url, '/api/export',
                                    {**payload, 'format': kind})
                    self.assertGreater(exported['bytes'], 0, (name, kind))
