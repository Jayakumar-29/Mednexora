"""Tests for the 143-hospital image dataset mapping and randomised hospital ratings."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.hospitals import (
    get_hospital_details,
    get_hospital_image_dataset,
    list_hospitals,
    search_hospitals_by_problem,
)
from app.database.hospital_clinical_assignment import assign_health_issues_to_all_hospitals
from app.database.hospital_directory_seed import seed_starter_hospital_directory
from app.database.session import Base
from app.schemas.hospital import HospitalSearchRequest
from app.services import hospital_assets


class TestHospitalDatasetAndRatings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite:///:memory:")
        cls.Session = sessionmaker(bind=cls.engine)
        Base.metadata.create_all(bind=cls.engine)
        db = cls.Session()
        seed_starter_hospital_directory(db)
        assign_health_issues_to_all_hospitals(db)
        db.close()

    def test_143_hospital_image_dataset_loaded_and_distinct(self):
        records = hospital_assets.load_hospital_image_dataset()
        self.assertEqual(len(records), 143)
        self.assertEqual(records[0]["hospital_id"], "H0001")
        self.assertEqual(records[0]["image_file_name"], "H0001.jpg")
        self.assertEqual(records[-1]["hospital_id"], "H0143")
        self.assertEqual(records[-1]["image_file_name"], "H0143.jpg")

        resolved_urls = set()
        for row in records:
            info = hospital_assets.resolve_hospital_image_info(
                hospital_code=row["hospital_id"],
                name=row["hospital_name"],
                city=row["city"],
                state=row["state"],
                fallback_identifier=row["hospital_id"],
            )
            self.assertEqual(info["dataset_hospital_id"], row["hospital_id"])
            self.assertEqual(info["image_file_name"], f"{row['hospital_id']}.jpg")
            self.assertTrue(info["image_url"])
            self.assertTrue(info["photo_search_url"])
            self.assertTrue(info["google_maps_photos_url"])
            resolved_urls.add(info["image_url"])

        self.assertEqual(len(resolved_urls), 143)

    def test_local_hospital_image_preferred_when_present(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            (tmp_path / "H0001.jpg").write_bytes(b"fake-jpg-bytes")
            with patch.object(hospital_assets, "_PUBLIC_IMAGE_DIR", tmp_path):
                info = hospital_assets.resolve_hospital_image_info(
                    hospital_code="KMCH-CBE-01",
                    name="Kovai Medical Center and Hospital (KMCH)",
                    city="Coimbatore",
                    state="Tamil Nadu",
                )
        self.assertEqual(info["image_url"], "/hospital-images/H0001.jpg")
        self.assertEqual(info["image_status"], "VERIFIED_LOCAL")

    def test_ratings_are_always_randomised_and_not_sequential(self):
        sample = [{"id": i, "source": "mednexora"} for i in range(1, 25)]
        hospital_assets.assign_random_directory_scores(sample)
        first_run = [h["rating"] for h in sample]

        hospital_assets.assign_random_directory_scores(sample)
        second_run = [h["rating"] for h in sample]

        self.assertEqual(len(set(first_run)), 24)
        self.assertNotEqual(first_run, sorted(first_run))
        self.assertNotEqual(first_run, sorted(first_run, reverse=True))
        self.assertNotEqual(first_run, second_run)

    def test_api_hospitals_have_dataset_images_and_random_ratings(self):
        db = self.Session()
        try:
            hospitals1 = list_hospitals(limit=50, lat=None, lon=None, city=None, db=db)
            hospitals2 = list_hospitals(limit=50, lat=None, lon=None, city=None, db=db)
            detail = get_hospital_details(hospital_id=hospitals1[0]["id"], lat=None, lon=None, db=db)
            dataset_payload = get_hospital_image_dataset()
        finally:
            db.close()

        self.assertGreaterEqual(len(hospitals1), 20)

        ratings1 = [h["rating"] for h in hospitals1]
        ratings2 = [h["rating"] for h in hospitals2]
        self.assertNotEqual(ratings1, sorted(ratings1))
        self.assertNotEqual(ratings1, sorted(ratings1, reverse=True))
        self.assertNotEqual(ratings1, ratings2)

        for h in hospitals1:
            self.assertTrue(h.get("image_url"))
            self.assertTrue(h.get("photo_search_url"))
            self.assertTrue(h.get("google_maps_photos_url"))

        beds1 = [h["total_beds"] for h in hospitals1]
        beds2 = [h["total_beds"] for h in hospitals2]
        self.assertEqual(len(set(beds1)), len(hospitals1))
        self.assertEqual(len(set(beds2)), len(hospitals2))
        self.assertNotEqual(beds1, sorted(beds1))
        self.assertNotEqual(beds1, sorted(beds1, reverse=True))
        self.assertNotEqual(beds1, beds2)

        self.assertTrue(detail.get("image_url"))
        self.assertTrue(detail.get("rating"))
        self.assertIsInstance(detail.get("total_beds"), int)
        self.assertEqual(dataset_payload["total"], 143)

    def test_clinical_engine_returns_different_hospitals_per_health_issue(self):
        db = self.Session()
        queries = [
            "Abdominal Pain & Cramps",
            "Severe Chest Pain",
            "Eye Redness & Blur",
            "Joint Pain & Knee Swelling",
            "Skin Rash & Itching",
        ]
        top_rankings = {}
        try:
            with patch("app.api.hospitals._live_hospitals_for_coordinates", return_value=([], None)):
                for query in queries:
                    resp = search_hospitals_by_problem(
                        HospitalSearchRequest(
                            query=query,
                            latitude=14.4426,
                            longitude=79.9865,
                            city="Nellore",
                        ),
                        db=db,
                    )
                    self.assertGreaterEqual(len(resp.hospitals), 5)
                    top_rankings[query] = [h.name for h in resp.hospitals[:3]]
                    bed_counts = [h.total_beds for h in resp.hospitals]
                    self.assertEqual(len(set(bed_counts)), len(bed_counts))
        finally:
            db.close()

        # Specialty facilities must rank #1 for dedicated conditions
        self.assertIn("Nethralaya", top_rankings["Eye Redness & Blur"][0])
        self.assertIn("Orthopaedic", top_rankings["Joint Pain & Knee Swelling"][0])

        # Different clinical queries must produce different hospital outputs (not identical initial list)
        unique_top_sets = {tuple(names) for names in top_rankings.values()}
        self.assertGreaterEqual(len(unique_top_sets), 4)
