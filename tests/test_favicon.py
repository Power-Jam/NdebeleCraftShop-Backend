import unittest
import xml.etree.ElementTree as ET

from tests.api_client import request


class FaviconTests(unittest.IsolatedAsyncioTestCase):
    async def test_favicon_is_vector_svg_with_transparent_background(self) -> None:
        status, body, headers = await request("GET", "/api/favicon.svg")
        self.assertEqual(status, 200)
        self.assertEqual(headers["content-type"], "image/svg+xml")
        root = ET.fromstring(body)
        namespace = {"svg": "http://www.w3.org/2000/svg"}
        self.assertTrue(root.findall("svg:path", namespace))
        self.assertFalse(root.findall(".//svg:image", namespace))
        self.assertFalse(root.findall(".//svg:rect", namespace))

    async def test_redoc_uses_custom_favicon_and_browser_fallback_redirects(self) -> None:
        status, body, _ = await request("GET", "/api/redoc")
        self.assertEqual(status, 200)
        self.assertIn(b'href="/api/favicon.svg"', body)
        self.assertNotIn(b"fastapi.tiangolo.com/img/favicon.png", body)
        status, _, headers = await request("GET", "/favicon.ico")
        self.assertEqual(status, 307)
        self.assertEqual(headers["location"], "/api/favicon.svg")
