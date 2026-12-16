from datetime import datetime, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from booking.models import Equipment, Reservation


class ReservationAPITests(TestCase):
    """Шаг 7 и самостоятельное задание 4: проверки REST API."""

    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(
            "api-user", password="pass-12345"
        )
        self.other = User.objects.create_user(
            "other-api-user", password="pass-12345"
        )
        self.eq = Equipment.objects.create(
            name="Спектрометр", inventory_number="SP-100"
        )

    def test_authenticated_user_gets_json_array(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("reservation_api"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def test_unauthenticated_request_is_rejected_with_403(self):
        # По умолчанию в DRF первым классом стоит SessionAuthentication,
        # не выставляющий заголовок WWW-Authenticate, поэтому возвращается 403 Forbidden.
        response = self.client.get(reverse("reservation_api"))
        self.assertEqual(response.status_code, 403)
        data = response.json()
        self.assertIn("detail", data)

    def test_authenticated_user_receives_expected_json_structure_and_fields(self):
        start = timezone.make_aware(datetime(2026, 11, 28, 10, 0))
        first = Reservation.objects.create(
            equipment=self.eq,
            user=self.user,
            start=start,
            end=start + timedelta(hours=2),
            purpose="Калибровка датчика",
            confirmed=True,
        )
        second = Reservation.objects.create(
            equipment=self.eq,
            user=self.user,
            start=start + timedelta(hours=3),
            end=start + timedelta(hours=4),
            purpose="Отменённый замер",
            confirmed=False,
        )

        self.client.force_login(self.user)
        response = self.client.get(reverse("reservation_api"))

        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            response["Content-Type"].startswith("application/json")
        )
        payload = response.json()
        self.assertIsInstance(payload, list)
        self.assertEqual(len(payload), 2)
        self.assertEqual(
            set(payload[0].keys()), {"id", "purpose", "confirmed"}
        )
        self.assertEqual(
            payload[0],
            {
                "id": first.pk,
                "purpose": "Калибровка датчика",
                "confirmed": True,
            },
        )
        self.assertEqual(
            payload[1],
            {
                "id": second.pk,
                "purpose": "Отменённый замер",
                "confirmed": False,
            },
        )

    def test_api_does_not_return_other_users_records_and_forbids_post(self):
        start = timezone.make_aware(datetime(2026, 11, 29, 9, 0))
        own = Reservation.objects.create(
            equipment=self.eq,
            user=self.user,
            start=start,
            end=start + timedelta(hours=1),
            purpose="Своя запись пользователя",
            confirmed=True,
        )
        Reservation.objects.create(
            equipment=self.eq,
            user=self.other,
            start=start + timedelta(hours=2),
            end=start + timedelta(hours=3),
            purpose="Чужая запись другого пользователя",
            confirmed=True,
        )

        self.client.force_login(self.user)
        response = self.client.get(reverse("reservation_api"))
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(len(payload), 1)
        self.assertEqual(payload[0]["id"], own.pk)
        self.assertEqual(payload[0]["purpose"], "Своя запись пользователя")

        post_response = self.client.post(
            reverse("reservation_api"),
            {"purpose": "Попытка записи в read-only API"},
        )
        self.assertEqual(post_response.status_code, 405)
