import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from threads.utilities import appear_offline
from threads.utilities.appear_offline import AppearOffline, CHAT_ME


class AppearOfflineTests(unittest.TestCase):
    def setUp(self):
        for name, value in (("get_config_option", "false"), ("set_config_option", None)):
            p = patch.object(appear_offline, name, return_value=value)
            setattr(self, name, p.start())
            self.addCleanup(p.stop)
        p = patch.object(appear_offline.riot_client_presence, "set_state", return_value=True)
        self.riot_client = p.start()
        self.addCleanup(p.stop)
        self.lcu = Mock(ok=True)
        self.lcu.get.return_value = {"availability": "chat", "puuid": "me"}
        self.lcu.put.return_value = SimpleNamespace(ok=True)
        self.state = SimpleNamespace(phase=None, stop=False)
        self.offline = AppearOffline(self.lcu, self.state)

    def test_off_leaves_the_status_alone(self):
        self.offline.check()
        self.lcu.put.assert_not_called()

    def test_on_sets_offline_and_is_remembered(self):
        self.offline.set_enabled(True)
        self.offline.check()
        self.lcu.put.assert_called_once_with(CHAT_ME, {"availability": "offline"})
        self.set_config_option.assert_called_once_with("General", "appear_offline", "true")

    def test_already_offline_is_not_set_again(self):
        self.lcu.get.return_value = {"availability": "offline"}
        self.offline.set_enabled(True)
        self.offline.check()
        self.lcu.put.assert_not_called()

    def test_a_status_the_client_sets_wakes_it_but_its_own_does_not(self):
        self.offline.enabled = True
        self.offline.on_status({"availability": "offline"})
        self.assertFalse(self.offline._wake.is_set())
        self.offline.on_status({"availability": "dnd"})
        self.assertTrue(self.offline._wake.is_set())

    def test_turning_it_off_shows_the_player_again_once(self):
        self.offline.enabled = True
        self.offline.set_enabled(False)
        self.offline.check()
        self.offline.check()
        self.lcu.put.assert_called_once_with(CHAT_ME, {"availability": "chat"})

    def test_turning_it_off_in_a_game_shows_in_game(self):
        self.offline.enabled = True
        self.state.phase = "InProgress"
        self.offline.set_enabled(False)
        self.offline.check()
        self.lcu.put.assert_called_once_with(CHAT_ME, {"availability": "dnd"})

    def test_a_refused_change_is_tried_again(self):
        self.lcu.put.return_value = None
        self.offline.enabled = True
        self.offline.set_enabled(False)
        self.offline.check()
        self.offline.check()
        self.assertEqual(self.lcu.put.call_count, 2)

    def test_the_riot_client_is_hidden_and_shown_with_league(self):
        self.lcu.get.return_value = {"availability": "offline", "puuid": "me"}
        self.offline.set_enabled(True)
        self.offline.check()
        self.riot_client.assert_called_with("me", "offline")
        self.offline.set_enabled(False)
        self.riot_client.return_value = False
        self.offline.check()
        self.assertTrue(self.offline._restore, "tried again")
        self.riot_client.return_value = True
        self.offline.check()
        self.riot_client.assert_called_with("me", "chat")
        self.assertFalse(self.offline._restore)

    def test_no_client_does_nothing(self):
        self.lcu.ok = False
        self.offline.set_enabled(True)
        self.offline.check()
        self.lcu.put.assert_not_called()


if __name__ == "__main__":
    unittest.main()
