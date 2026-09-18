import unittest
from unittest.mock import patch

from jarvis.doctor import check_data_directory, check_hermes, check_package


class DoctorTests(unittest.TestCase):
    def test_package_check(self):
        ok, message = check_package()
        self.assertTrue(ok, message)

    def test_data_directory_check(self):
        ok, message = check_data_directory()
        self.assertTrue(ok, message)

    def test_hermes_non_live_check_does_not_call_provider(self):
        with patch("jarvis.doctor.HermesAdapter") as adapter_cls:
            adapter_cls.return_value.readiness.return_value = {
                "ready": True,
                "reason": "ready",
            }
            ok, message = check_hermes(live=False, timeout=1)
        self.assertTrue(ok, message)
        adapter_cls.return_value.chat.assert_not_called()


if __name__ == "__main__":
    unittest.main()
