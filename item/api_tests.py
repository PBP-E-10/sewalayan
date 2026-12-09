from decimal import Decimal
from io import BytesIO
from unittest.mock import patch
from urllib.parse import urlsplit
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from PIL import Image
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from .grading import NOT_ELIGIBLE_GRADE
from .models import Category, Item, StoredImage


class ItemAPITest(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="owner_user",
            password="test-password-123",
        )
        self.other_user = User.objects.create_user(
            username="other_user",
            password="test-password-123",
        )
        self.owner_token = Token.objects.create(user=self.owner)
        self.other_token = Token.objects.create(user=self.other_user)

        self.category = Category.objects.create(
            name="Elektronik",
            slug="elektronik",
        )
        self.item = Item.objects.create(
            owner=self.owner,
            category=self.category,
            name="Kamera DSLR",
            description="Kamera kondisi terawat",
            price_per_day=Decimal("75000.00"),
            functional_score=4,
            physical_score=4,
            safety_score=4,
            completeness_score=4,
            hygiene_score=4,
            condition_grade="Grade A — Seperti Baru",
            is_available=True,
            location="Depok",
        )
        self.ineligible_item = Item.objects.create(
            owner=self.owner,
            category=self.category,
            name="Barang Rusak Total",
            description="Tidak layak pakai",
            price_per_day=Decimal("20000.00"),
            functional_score=1,
            physical_score=1,
            safety_score=1,
            completeness_score=1,
            hygiene_score=1,
            condition_grade=NOT_ELIGIBLE_GRADE,
            is_available=False,
            location="Depok",
        )
        self.list_url = reverse("item_api:item-list")
        self.detail_url = reverse("item_api:item-detail", args=[self.item.id])
        self.token_url = reverse("api_token_auth")
        self.payload = {
            "category": self.category.id,
            "name": "Speaker Portable",
            "description": "Suara jernih dan baterai awet",
            "price_per_day": "50000.00",
            "functional_score": 4,
            "physical_score": 3,
            "safety_score": 4,
            "completeness_score": 4,
            "hygiene_score": 4,
            "is_available": True,
            "location": "Jakarta Selatan",
        }

    @override_settings(DEBUG=False)
    @patch("item.api_views.geocode_address", return_value=(None, None))
    def test_multipart_photo_is_served_from_database_in_production(self, _geocode):
        buffer = BytesIO()
        Image.new("RGB", (2, 2)).save(buffer, format="PNG")
        contents = buffer.getvalue()
        image = SimpleUploadedFile("foto.png", contents, content_type="image/png")
        response = self.client.post(
            self.list_url,
            {**self.payload, "image": image},
            format="multipart",
            HTTP_AUTHORIZATION=f"Token {self.owner_token.key}",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        item = Item.objects.get(pk=response.data["id"])
        self.assertEqual(bytes(StoredImage.objects.get(pk=item.image.name).data), contents)
        media_path = urlsplit(response.data["image_url"]).path
        self.assertRegex(media_path, r"^/media/[a-f0-9]{32}[.]png$")
        download = self.client.get(media_path)
        self.assertEqual(download.status_code, status.HTTP_200_OK)
        self.assertEqual(download["Content-Type"], "image/png")
        self.assertEqual(b"".join(download.streaming_content), contents)
        self.assertEqual(self.client.get("/media/missing.png").status_code, status.HTTP_404_NOT_FOUND)

    def test_obtain_auth_token_endpoint(self):
        response = self.client.post(
            self.token_url,
            {
                "username": "owner_user",
                "password": "test-password-123",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["token"], self.owner_token.key)

    def test_public_list_excludes_ineligible_and_filters_search(self):
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        names = [row["name"] for row in response.data]
        self.assertIn("Kamera DSLR", names)
        self.assertNotIn("Barang Rusak Total", names)

        filtered = self.client.get(self.list_url, {"q": "Kamera"})
        self.assertEqual(filtered.status_code, status.HTTP_200_OK)
        self.assertEqual(len(filtered.data), 1)
        self.assertEqual(filtered.data[0]["name"], "Kamera DSLR")

        empty = self.client.get(self.list_url, {"q": "tidak-ada-barang-ini"})
        self.assertEqual(empty.status_code, status.HTTP_200_OK)
        self.assertEqual(empty.data, [])

    def test_public_detail_and_missing_item_404(self):
        response = self.client.get(self.detail_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["id"], self.item.id)
        self.assertEqual(response.data["owner_username"], "owner_user")

        missing_url = reverse("item_api:item-detail", args=[999999])
        missing_resp = self.client.get(missing_url)
        self.assertEqual(missing_resp.status_code, status.HTTP_404_NOT_FOUND)

    def test_guest_without_token_cannot_create_update_or_delete(self):
        self.client.credentials()
        initial_count = Item.objects.count()
        self.assertEqual(
            self.client.post(self.list_url, self.payload, format="json").status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
        self.assertEqual(
            self.client.patch(self.detail_url, {"name": "Ubah"}, format="json").status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
        self.assertEqual(
            self.client.delete(self.detail_url).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
        self.assertEqual(Item.objects.count(), initial_count)

    def test_non_owner_cannot_patch_or_delete_other_user_item(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.other_token.key}")
        self.assertEqual(
            self.client.patch(self.detail_url, {"name": "Dihack"}, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.delete(self.detail_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.item.refresh_from_db()
        self.assertEqual(self.item.name, "Kamera DSLR")

    def test_owner_can_create_patch_and_delete_item_with_token(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.owner_token.key}")

        create_resp = self.client.post(self.list_url, self.payload, format="json")
        self.assertEqual(create_resp.status_code, status.HTTP_201_CREATED)
        created_id = create_resp.data["id"]
        self.assertEqual(create_resp.data["owner"], self.owner.id)
        self.assertEqual(create_resp.data["condition_grade"], "Grade B — Sangat Baik")

        created_detail_url = reverse("item_api:item-detail", args=[created_id])
        patch_resp = self.client.patch(
            created_detail_url,
            {"name": "Speaker Portable Pro"},
            format="json",
        )
        self.assertEqual(patch_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_resp.data["name"], "Speaker Portable Pro")

        delete_resp = self.client.delete(created_detail_url)
        self.assertEqual(delete_resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Item.objects.filter(pk=created_id).exists())

    def test_validation_rejects_invalid_price_and_ineligible_score(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.owner_token.key}")

        bad_price = self.client.post(
            self.list_url,
            {**self.payload, "price_per_day": "0"},
            format="json",
        )
        self.assertEqual(bad_price.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("price_per_day", bad_price.data)

        ineligible = self.client.post(
            self.list_url,
            {**self.payload, "safety_score": 1},
            format="json",
        )
        self.assertEqual(ineligible.status_code, status.HTTP_400_BAD_REQUEST)

    def test_wrong_http_method_returns_405(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.owner_token.key}")
        resp = self.client.delete(self.list_url)
        self.assertEqual(resp.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)