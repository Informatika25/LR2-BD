from datetime import datetime, timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from booking.models import Equipment, Reservation


class ReservationModelTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="tester", password="Test-pass-123"
        )
        self.eq = Equipment.objects.create(
            name="Ноутбук", inventory_number="NB-001"
        )
        self.start = timezone.make_aware(datetime(2026, 11, 10, 10, 0))
        self.end = self.start + timedelta(hours=2)

    def create_reservation(self, start, end, equipment=None, confirmed=True):
        item = Reservation(
            equipment=equipment or self.eq,
            user=self.user,
            start=start,
            end=end,
            purpose="Учебное занятие",
            confirmed=confirmed,
        )
        item.full_clean()
        item.save()
        return item

    def test_valid_reservation_is_saved(self):
        self.create_reservation(self.start, self.end)
        self.assertEqual(Reservation.objects.count(), 1)

    def test_overlapping_reservation_is_rejected(self):
        self.create_reservation(self.start, self.end)
        with self.assertRaises(ValidationError):
            self.create_reservation(
                self.start + timedelta(minutes=30),
                self.end + timedelta(minutes=30),
            )
        self.assertEqual(Reservation.objects.count(), 1)

    def test_touching_intervals_are_allowed(self):
        self.create_reservation(self.start, self.end)
        self.create_reservation(self.end, self.end + timedelta(hours=1))
        self.assertEqual(Reservation.objects.count(), 2)

    def test_zero_or_reverse_interval_is_rejected(self):
        with self.assertRaises(ValidationError) as ctx_zero:
            self.create_reservation(self.start, self.start)
        self.assertIn("end", ctx_zero.exception.message_dict)

        with self.assertRaises(ValidationError) as ctx_reverse:
            self.create_reservation(self.end, self.start)
        self.assertIn("end", ctx_reverse.exception.message_dict)
        self.assertEqual(Reservation.objects.count(), 0)

    def test_inactive_equipment_reservation_is_rejected(self):
        inactive_eq = Equipment.objects.create(
            name="Старый осциллограф",
            inventory_number="OSC-009",
            is_active=False,
        )
        with self.assertRaises(ValidationError):
            self.create_reservation(self.start, self.end, equipment=inactive_eq)
        self.assertEqual(Reservation.objects.count(), 0)

    def test_same_interval_on_different_equipment_is_allowed(self):
        other_eq = Equipment.objects.create(
            name="Проектор", inventory_number="PR-002"
        )
        self.create_reservation(self.start, self.end, equipment=self.eq)
        self.create_reservation(self.start, self.end, equipment=other_eq)
        self.assertEqual(Reservation.objects.count(), 2)

    def test_editing_existing_reservation_does_not_conflict_with_itself(self):
        item = self.create_reservation(self.start, self.end)
        item.purpose = "Обновлённая цель занятия"
        item.end = self.end + timedelta(minutes=30)
        item.full_clean()
        item.save()
        item.refresh_from_db()
        self.assertEqual(item.purpose, "Обновлённая цель занятия")
        self.assertEqual(Reservation.objects.count(), 1)
