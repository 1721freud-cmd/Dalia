import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from pengu.communication import message_handler


class SettingsMessagesTests(unittest.TestCase):
    def setUp(self):
        self.handler = object.__new__(message_handler.MessageHandler)
        self.handler._send_response = Mock()

    def answer(self):
        return json.loads(self.handler._send_response.call_args[0][0])

    def test_appear_offline_is_applied_and_answered(self):
        offline = SimpleNamespace(enabled=False)
        offline.set_enabled = lambda enabled: setattr(offline, "enabled", enabled)
        self.handler.shared_state = SimpleNamespace(appear_offline=offline)
        self.handler._route("appear-offline", {"enabled": True})
        self.assertEqual(self.answer(), {"type": "appear-offline", "enabled": True})

    def test_auto_accept_is_applied_and_answered(self):
        auto_accept = SimpleNamespace(enabled=False)
        auto_accept.set_enabled = lambda enabled: setattr(auto_accept, "enabled", enabled)
        self.handler.shared_state = SimpleNamespace(auto_accept=auto_accept)
        self.handler._route("auto-accept", {"enabled": True})
        self.assertEqual(self.answer(), {"type": "auto-accept", "enabled": True})

    def test_a_saved_path_that_works_is_not_searched_again(self):
        with patch.object(message_handler, "get_config_option", return_value="C:/Game"), \
                patch.object(self.handler, "_is_valid_local_league_path", return_value=True, create=True), \
                patch("injection.game.game_detector.GameDetector.detect_game_dir") as detect:
            self.handler._route("settings-request", {})
        detect.assert_not_called()
        self.assertEqual((self.answer()["gamePath"], self.answer()["gamePathValid"]), ("C:/Game", True))

    def test_a_missing_path_is_found_again_or_asked_for(self):
        for found, expected in ((Path("D:/LoL/Game"), (str(Path("D:/LoL/Game")), True)), (None, ("", False))):
            with self.subTest(found=found), \
                    patch.object(message_handler, "get_config_option", return_value=""), \
                    patch("injection.game.game_detector.GameDetector.detect_game_dir", return_value=found):
                self.handler._route("settings-request", {})
                self.assertEqual((self.answer()["gamePath"], self.answer()["gamePathValid"]), expected)

    def test_only_a_path_with_the_game_is_saved(self):
        for valid in (False, True):
            with self.subTest(valid=valid), \
                    patch.object(message_handler, "set_config_option") as save, \
                    patch.object(self.handler, "_is_valid_local_league_path", return_value=valid, create=True), \
                    patch("injection.config.config_manager.ConfigManager.infer_client_path_from_league_path",
                          return_value="C:/LoL"):
                self.handler._route("game-path-save", {"gamePath": " C:/LoL/Game "})
                self.assertEqual(self.answer(), {"type": "game-path-result", "gamePath": "C:/LoL/Game", "valid": valid})
                self.assertEqual([c.args[1:] for c in save.call_args_list],
                                 [("leaguePath", "C:/LoL/Game"), ("clientPath", "C:/LoL")] if valid else [])


if __name__ == "__main__":
    unittest.main()
