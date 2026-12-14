import unittest

from tests.api_client import request


class CORSTests(unittest.IsolatedAsyncioTestCase):
    async def test_preflight_allows_frontend_origins_methods_and_basic_auth_header(self) -> None:
        for origin in ("http://localhost:5173", "http://192.168.98.100:3000"):
            for method in ("GET", "POST", "PUT", "PATCH", "DELETE"):
                with self.subTest(origin=origin, method=method):
                    status, body, headers = await request(
                        "OPTIONS", "/api/products/1",
                        extra_headers={
                            "Origin": origin,
                            "Access-Control-Request-Method": method,
                            "Access-Control-Request-Headers": "authorization,content-type",
                        },
                    )
                    self.assertEqual(status, 200, body)
                    self.assertEqual(headers["access-control-allow-origin"], "*")
                    self.assertIn(method, headers["access-control-allow-methods"])
                    self.assertIn("authorization", headers["access-control-allow-headers"])

    async def test_authentication_still_required_with_origin_header(self) -> None:
        status, _, headers = await request(
            "GET", "/api/login", extra_headers={"Origin": "http://localhost:5173"}
        )
        self.assertEqual(status, 401)
        self.assertEqual(headers["access-control-allow-origin"], "*")
        self.assertNotIn("access-control-allow-credentials", headers)
