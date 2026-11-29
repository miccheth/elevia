"""Tests for the default storage location."""

from __future__ import annotations

import unittest
from pathlib import Path

from elevia_core.infrastructure.paths import (
    default_data_directory,
    default_database_path,
)


class DefaultLocationTests(unittest.TestCase):
    def test_macos_uses_application_support(self) -> None:
        directory = default_data_directory(
            platform="darwin",
            environ={"HOME": "/Users/ada"},
        )

        self.assertEqual(
            directory,
            Path("/Users/ada/Library/Application Support/Elevia"),
        )

    def test_windows_uses_local_app_data(self) -> None:
        directory = default_data_directory(
            platform="win32",
            environ={
                "HOME": r"C:\Users\ada",
                "LOCALAPPDATA": r"C:\Users\ada\AppData\Local",
            },
        )

        self.assertEqual(
            directory,
            Path(r"C:\Users\ada\AppData\Local") / "Elevia",
        )

    def test_windows_falls_back_without_local_app_data(self) -> None:
        directory = default_data_directory(
            platform="win32",
            environ={"HOME": r"C:\Users\ada"},
        )

        self.assertEqual(
            directory,
            Path(r"C:\Users\ada") / "AppData" / "Local" / "Elevia",
        )

    def test_linux_honours_xdg_data_home(self) -> None:
        directory = default_data_directory(
            platform="linux",
            environ={"HOME": "/home/ada", "XDG_DATA_HOME": "/data/ada"},
        )

        self.assertEqual(directory, Path("/data/ada/elevia"))

    def test_linux_falls_back_to_local_share(self) -> None:
        directory = default_data_directory(
            platform="linux",
            environ={"HOME": "/home/ada"},
        )

        self.assertEqual(directory, Path("/home/ada/.local/share/elevia"))

    def test_database_path_is_inside_the_data_directory(self) -> None:
        path = default_database_path(
            platform="linux",
            environ={"HOME": "/home/ada"},
        )

        self.assertEqual(
            path,
            Path("/home/ada/.local/share/elevia/elevia.duckdb"),
        )


if __name__ == "__main__":
    unittest.main()
