"""Tests for the object domain model."""

from __future__ import annotations

import unittest
from pathlib import Path
from uuid import UUID

from elevia_core.domain.objects import Object, OSFileObject
from elevia_core.errors import ObjectNameMissingError


class ObjectTests(unittest.TestCase):
    def test_object_requires_non_blank_name(self) -> None:
        for name in ("", "   ", "\t"):
            with self.subTest(name=name), self.assertRaises(ObjectNameMissingError):
                Object(name=name)

    def test_object_allows_any_non_blank_name(self) -> None:
        obj = Object(name=' Model car. "Agreement" *2026* ')
        self.assertEqual(obj.name, ' Model car. "Agreement" *2026* ')

    def test_rename_preserves_identity(self) -> None:
        obj = Object(name="Before")
        original_id = obj.id
        obj.rename("After")
        self.assertEqual(obj.name, "After")
        self.assertEqual(obj.id, original_id)


class OSFileObjectTests(unittest.TestCase):
    def test_import_requires_a_path(self) -> None:
        with self.assertRaises(TypeError):
            OSFileObject(name="Photo")

    def test_string_path_is_normalised(self) -> None:
        obj = OSFileObject(name="Photo", path="/tmp/photo.jpg")
        self.assertEqual(obj.path, Path("/tmp/photo.jpg"))

    def test_update_path_preserves_identity(self) -> None:
        obj = OSFileObject(name="Photo", path="/tmp/photo.jpg")
        original_id = obj.id
        obj.update_path("/tmp/moved.jpg")
        self.assertEqual(obj.path, Path("/tmp/moved.jpg"))
        self.assertEqual(obj.id, original_id)

    def test_availability_transitions(self) -> None:
        obj = OSFileObject(name="Photo", path="/tmp/photo.jpg")
        self.assertTrue(obj.is_available)

        self.assertTrue(obj.mark_unavailable())
        self.assertFalse(obj.is_available)
        self.assertFalse(obj.mark_unavailable())

        self.assertTrue(obj.mark_available())
        self.assertTrue(obj.is_available)
        self.assertFalse(obj.mark_available())

    def test_identity_is_generated(self) -> None:
        self.assertIsInstance(OSFileObject(name="Photo", path="a").id, UUID)


if __name__ == "__main__":
    unittest.main()
