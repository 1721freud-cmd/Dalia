import unittest
from unittest.mock import Mock, patch

from utils.integration import pengu_loader, tray_manager


class TrayRepairClientTests(unittest.TestCase):
    def setUp(self):
        self.tray = tray_manager.TrayManager()
        self.tray.icon = Mock()
        logger = patch.object(tray_manager, "log")
        logger.start()
        self.addCleanup(logger.stop)

    def test_a_restarted_client_needs_no_message(self):
        with patch.object(pengu_loader, "restart_client", return_value=True) as restart:
            self.tray._repair_client()
        restart.assert_called_once_with()
        self.tray.icon.notify.assert_not_called()

    def test_the_user_is_told_when_it_cannot_restart_now(self):
        with patch.object(pengu_loader, "restart_client", return_value=False):
            self.tray._repair_client()
        self.tray.icon.notify.assert_called_once()

    def test_an_error_is_told_too(self):
        with patch.object(pengu_loader, "restart_client", side_effect=OSError("no client")):
            self.tray._repair_client()
        self.tray.icon.notify.assert_called_once()


if __name__ == "__main__":
    unittest.main()
