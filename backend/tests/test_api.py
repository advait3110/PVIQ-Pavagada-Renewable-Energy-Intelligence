import asyncio
import unittest
import httpx
from app.main import app



class ApiSmokeTests(unittest.TestCase):
    def request(self, method, path, payload=None):
        async def run():
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                return await client.request(method, path, json=payload)
        return asyncio.run(run())

    def test_health(self):
        response = self.request("GET", "/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_site_is_pavagada(self):
        response = self.request("GET", "/api/site")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["name"], "Pavagada Solar Park")
        self.assertEqual(response.json()["timezone"], "Asia/Kolkata")

    def test_source_catalog(self):
        response = self.request("GET", "/api/sources")
        self.assertEqual(response.status_code, 200)
        ids = {source["id"] for source in response.json()["sources"]}
        self.assertIn("open-meteo-forecast", ids)
        self.assertIn("pvgis", ids)
        self.assertIn("nasa-power", ids)

    def test_generation_import_validates_and_accepts_source(self):
        response = self.request("POST", "/api/actual-generation/import", {
            "site_name": "Pavagada Solar Park",
            "records": [{"generation_date": "2026-11-17", "generation_mwh": 123.45, "original_value": 123.45, "original_unit": "MWh", "source_name": "Unit test report"}]
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)
        self.assertFalse(response.json()["stored"])

    def test_generation_import_rejects_negative_energy(self):
        response = self.request("POST", "/api/actual-generation/import", {
            "site_name": "Pavagada Solar Park",
            "records": [{"generation_date": "2026-11-17", "generation_mwh": -5, "source_name": "Invalid source"}]
        })
        self.assertEqual(response.status_code, 422)



if __name__ == "__main__":
    unittest.main()
