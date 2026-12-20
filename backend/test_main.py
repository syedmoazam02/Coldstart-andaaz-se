import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

import main


class RecipeTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(main.app)
        self.env = patch.dict(os.environ, {"S3_BUCKET_NAME": ""})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.credentials = patch.object(main, "_has_aws_credentials", return_value=False)
        self.credentials.start()
        self.addCleanup(self.credentials.stop)

    def test_health(self):
        self.assertEqual(self.client.get("/health").json()["status"], "ok")

    def test_samples_scale_and_preserve_phrases(self):
        for sample in main.SAMPLES.values():
            with self.subTest(sample=sample["dishName"]):
                response = self.client.post("/api/translate-recipe", json={
                    "dish_name": sample["dishName"],
                    "transcript": sample["transcript"],
                    "servings": 8,
                })
                self.assertEqual(response.status_code, 200)
                recipe = response.json()
                self.assertEqual(recipe["servings"], 8)
                self.assertIsNone(recipe["saved_s3_key"])
                self.assertIn("local demo fallback", recipe["engine_used"])
                for ingredient in recipe["ingredients"]:
                    self.assertIn(ingredient["raw_phrase"], sample["transcript"])
                for step in recipe["steps"]:
                    self.assertIn(step["original_cue"], sample["transcript"])
                    self.assertGreater(step["duration_minutes"], 0)
        self.assertEqual(main._build_gajar_halwa_fallback("Gajar ka Halwa", 8).ingredients[0].estimated_amount, "2 kg")

    def test_unknown_transcript_does_not_return_a_canned_recipe(self):
        response = self.client.post("/api/translate-recipe", json={
            "dish_name": "Gajar ka Halwa",
            "transcript": "A completely different spoken recipe.",
            "servings": 4,
        })
        self.assertEqual(response.status_code, 503)

    def test_invalid_input(self):
        for changes in ({"servings": 0}, {"dish_name": "  "}, {"transcript": " " * 20}):
            payload = {"dish_name": "Soup", "transcript": "Cook the vegetables.", "servings": 4, **changes}
            self.assertEqual(self.client.post("/api/translate-recipe", json=payload).status_code, 422)

    def test_invalid_live_cue_does_not_escape_validation(self):
        sample = main.SAMPLES["gazar"]
        bad = main._build_gajar_halwa_fallback(sample["dishName"], 4)
        bad.steps[0].original_cue = "invented phrase"
        with patch.object(main, "STRANDS_AVAILABLE", True), \
             patch.object(main, "_has_aws_credentials", return_value=True), \
             patch.object(main, "Agent", return_value=lambda *a, **kw: SimpleNamespace(structured_output=bad)):
            response = self.client.post("/api/translate-recipe", json={
                "dish_name": sample["dishName"], "transcript": sample["transcript"], "servings": 4,
            })
        self.assertEqual(response.status_code, 200)
        self.assertIn("local demo fallback", response.json()["engine_used"])

    def test_live_result_uses_requested_name_and_servings(self):
        recipe = main._build_gajar_halwa_fallback("Generated name", 4)
        with patch.object(main, "STRANDS_AVAILABLE", True), \
             patch.object(main, "_has_aws_credentials", return_value=True), \
             patch.dict(os.environ, {"AWS_REGION": ""}), \
             patch.object(main, "Agent", return_value=lambda *a, **kw: SimpleNamespace(structured_output=recipe)):
            response = self.client.post("/api/translate-recipe", json={
                "dish_name": "Carrot pudding", "transcript": main.SAMPLES["gazar"]["transcript"], "servings": 8,
            })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["dish_name"], "Carrot pudding")
        self.assertEqual(response.json()["servings"], 8)
        self.assertEqual(response.json()["engine_used"], "AWS Strands Agents + Amazon Bedrock")

    def test_snapshot_contains_its_unique_key(self):
        with patch.dict(os.environ, {"S3_BUCKET_NAME": "test-bucket"}), patch("boto3.client") as client:
            first = main.save_recipe_snapshot_to_s3({"dish_name": "Test"})
            second = main.save_recipe_snapshot_to_s3({"dish_name": "Test"})
            self.assertNotEqual(first, second)
            body = client.return_value.put_object.call_args.kwargs["Body"]
            self.assertEqual(json.loads(body)["saved_s3_key"], second)


if __name__ == "__main__":
    unittest.main()
