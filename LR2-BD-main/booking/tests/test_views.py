from datetime import datetime, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from booking.models import Equipment, Reservation


class BookingAccessTests(TestCase):
    """Шаг 5: проверка пользовательских представлений и разграничения доступа."""

    def setUp(self):
        User = get_user_model()
        self.owner = User.objects.create_user("owner", password="pass-12345")
        self.other = User.objects.create_user("other", password="pass-12345")
        self.eq = Equipment.objects.create(
            name="Проектор", inventory_number="PR-001"
        )
        start = timezone.make_aware(datetime(2026, 11, 12, 9, 0))
        self.item = Reservation.objects.create(
            equipment=self.eq,
            user=self.owner,
            start=start,
            end=start + timedelta(hours=1),
            purpose="Лекция",
            confirmed=True,
        )

    def test_other_user_cannot_open_edit_form(self):
        self.client.force_login(self.other)
        url = reverse("reservation_edit", args=[self.item.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 404)

    def test_owner_can_open_edit_form(self):
        self.client.force_login(self.owner)
        response = self.client.get(
            reverse("reservation_edit", args=[self.item.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Редактирование бронирования")

    def test_other_user_cannot_modify_or_delete_reservation_via_post(self):
        self.client.force_login(self.other)
        edit_resp = self.client.post(
            reverse("reservation_edit", args=[self.item.pk]),
            {
                "equipment": self.eq.pk,
                "start": "2026-11-12T10:00",
                "end": "2026-11-12T11:00",
                "purpose": "Подмена чужой записи",
            },
        )
        delete_resp = self.client.post(
            reverse("reservation_delete", args=[self.item.pk])
        )
        self.assertEqual(edit_resp.status_code, 404)
        self.assertEqual(delete_resp.status_code, 404)
        self.item.refresh_from_db()
        self.assertEqual(self.item.purpose, "Лекция")


class ReservationCancelTests(TestCase):
    """Самостоятельное задание 1: проверка отмены бронирования."""

    def setUp(self):
        User = get_user_model()
        self.owner = User.objects.create_user("cancel_owner", password="pass-12345")
        self.other = User.objects.create_user("cancel_other", password="pass-12345")
        self.eq = Equipment.objects.create(
            name="3D-принтер", inventory_number="PRN-301"
        )
        self.start = timezone.make_aware(datetime(2026, 11, 15, 10, 0))
        self.end = self.start + timedelta(hours=2)
        self.item = Reservation.objects.create(
            equipment=self.eq,
            user=self.owner,
            start=self.start,
            end=self.end,
            purpose="Печать корпуса",
            confirmed=True,
        )

    def test_owner_can_cancel_own_reservation_keeping_history(self):
        self.client.force_login(self.owner)
        response = self.client.post(
            reverse("reservation_cancel", args=[self.item.pk])
        )
        self.assertRedirects(response, reverse("reservation_list"))
        self.assertEqual(Reservation.objects.count(), 1)
        self.item.refresh_from_db()
        self.assertFalse(self.item.confirmed)

        list_response = self.client.get(reverse("reservation_list"))
        self.assertContains(list_response, "Отменено")

    def test_cancelled_interval_becomes_available_for_new_booking(self):
        self.client.force_login(self.owner)
        self.client.post(reverse("reservation_cancel", args=[self.item.pk]))

        create_response = self.client.post(
            reverse("reservation_create"),
            {
                "equipment": self.eq.pk,
                "start": "2026-11-15T10:00",
                "end": "2026-11-15T12:00",
                "purpose": "Повторная печать детали",
            },
        )
        self.assertRedirects(create_response, reverse("reservation_list"))
        self.assertEqual(Reservation.objects.count(), 2)
        self.assertEqual(
            Reservation.objects.filter(confirmed=True).count(), 1
        )
        self.assertEqual(
            Reservation.objects.filter(confirmed=False).count(), 1
        )

    def test_other_user_cannot_cancel_foreign_reservation(self):
        self.client.force_login(self.other)
        response = self.client.post(
            reverse("reservation_cancel", args=[self.item.pk])
        )
        self.assertEqual(response.status_code, 404)
        self.item.refresh_from_db()
        self.assertTrue(self.item.confirmed)


class ReservationFilterIsolationTests(TestCase):
    """Самостоятельное задание 2: проверка фильтрации и изоляции данных."""

    def setUp(self):
        User = get_user_model()
        self.owner = User.objects.create_user("filter_owner", password="pass-12345")
        self.other = User.objects.create_user("filter_other", password="pass-12345")

        self.eq_laptop = Equipment.objects.create(
            name="Ноутбук Dell", inventory_number="DL-101"
        )
        self.eq_camera = Equipment.objects.create(
            name="Камера Sony", inventory_number="SN-202"
        )
        self.eq_mic = Equipment.objects.create(
            name="Микрофон Rode", inventory_number="RD-303"
        )

        self.r1 = Reservation.objects.create(
            equipment=self.eq_laptop,
            user=self.owner,
            start=timezone.make_aware(datetime(2026, 11, 20, 9, 0)),
            end=timezone.make_aware(datetime(2026, 11, 20, 11, 0)),
            purpose="Лабораторный практикум",
            confirmed=True,
        )
        self.r2 = Reservation.objects.create(
            equipment=self.eq_camera,
            user=self.owner,
            start=timezone.make_aware(datetime(2026, 11, 21, 13, 0)),
            end=timezone.make_aware(datetime(2026, 11, 21, 15, 0)),
            purpose="Запись видеолекции",
            confirmed=True,
        )
        self.r3 = Reservation.objects.create(
            equipment=self.eq_mic,
            user=self.owner,
            start=timezone.make_aware(datetime(2026, 11, 22, 16, 0)),
            end=timezone.make_aware(datetime(2026, 11, 22, 18, 0)),
            purpose="Запись подкаста кафедры",
            confirmed=True,
        )
        self.foreign_res = Reservation.objects.create(
            equipment=self.eq_laptop,
            user=self.other,
            start=timezone.make_aware(datetime(2026, 11, 20, 14, 0)),
            end=timezone.make_aware(datetime(2026, 11, 20, 16, 0)),
            purpose="Чужая закрытая встреча",
            confirmed=True,
        )

    def test_filter_by_equipment_returns_only_matching_items(self):
        self.client.force_login(self.owner)
        response = self.client.get(
            reverse("reservation_list"), {"equipment": self.eq_camera.pk}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Запись видеолекции")
        self.assertNotContains(response, "Лабораторный практикум")
        self.assertNotContains(response, "Запись подкаста кафедры")

    def test_filter_by_date_returns_only_selected_day_items(self):
        self.client.force_login(self.owner)
        response = self.client.get(
            reverse("reservation_list"), {"date": "2026-11-22"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Запись подкаста кафедры")
        self.assertNotContains(response, "Лабораторный практикум")
        self.assertNotContains(response, "Запись видеолекции")

    def test_filter_never_exposes_other_users_reservations(self):
        self.client.force_login(self.owner)
        response = self.client.get(
            reverse("reservation_list"),
            {"equipment": self.eq_laptop.pk, "date": "2026-11-20"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Лабораторный практикум")
        self.assertNotContains(response, "Чужая закрытая встреча")
        items = list(response.context["items"])
        self.assertEqual(items, [self.r1])


class ReservationNegativeHttpTests(TestCase):
    """Самостоятельное задание 3: негативные проверки HTTP и бизнес-валидации."""

    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user("http_tester", password="pass-12345")
        self.eq = Equipment.objects.create(
            name="Серверный стенд", inventory_number="SRV-01"
        )
        self.existing = Reservation.objects.create(
            equipment=self.eq,
            user=self.user,
            start=timezone.make_aware(datetime(2026, 11, 25, 10, 0)),
            end=timezone.make_aware(datetime(2026, 11, 25, 12, 0)),
            purpose="Настройка сети",
            confirmed=True,
        )

    def test_invalid_time_interval_shows_error_and_does_not_create_record(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("reservation_create"),
            {
                "equipment": self.eq.pk,
                "start": "2026-11-26T15:00",
                "end": "2026-11-26T14:00",
                "purpose": "Некорректный слот",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Конец должен быть позже начала.")
        self.assertEqual(Reservation.objects.count(), 1)

    def test_overlapping_http_booking_shows_error_and_does_not_save(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("reservation_create"),
            {
                "equipment": self.eq.pk,
                "start": "2026-11-25T11:00",
                "end": "2026-11-25T13:00",
                "purpose": "Конфликтующая бронь",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "Выбранное оборудование уже забронировано на указанный период.",
        )
        self.assertEqual(Reservation.objects.count(), 1)

    def test_delete_via_get_is_rejected_and_record_remains(self):
        self.client.force_login(self.user)
        response = self.client.get(
            reverse("reservation_delete", args=[self.existing.pk])
        )
        self.assertEqual(response.status_code, 405)
        self.assertTrue(
            Reservation.objects.filter(pk=self.existing.pk).exists()
        )
