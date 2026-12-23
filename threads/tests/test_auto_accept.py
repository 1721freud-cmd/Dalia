import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from threads.utilities import auto_accept
from threads.utilities.auto_accept import READY_CHECK, AutoAccept


def check(state="InProgress", response="None"):
    return {"state": state, "playerResponse": response}


class AutoAcceptTests(unittest.TestCase):
    def setUp(self):
        for name, value in (("get_config_option", "false"), ("set_config_option", None)):
            p = patch.object(auto_accept, name, return_value=value)
            setattr(self, name, p.start())
            self.addCleanup(p.stop)
        p = patch.object(auto_accept.threading, "Timer")
        self.timer = p.start()
        self.addCleanup(p.stop)
        self.lcu = Mock()
        self.lcu.get.return_value = check()
        self.lcu.post.return_value = SimpleNamespace(ok=True)
        self.accept = AutoAccept(self.lcu)

    def fire(self):
        self.timer.call_args.args[1]()

    def test_off_by_default(self):
        self.accept.on_ready_check(check())
        self.timer.assert_not_called()

    def test_accepts_once_a_second_after_the_match_shows_up(self):
        self.accept.set_enabled(True)
        self.set_config_option.assert_called_once_with("General", "auto_accept", "true")
        self.accept.on_ready_check(check())
        self.accept.on_ready_check(check())
        self.timer.assert_called_once()
        self.assertEqual(self.timer.call_args.args[0], 1.0)
        self.lcu.post.assert_not_called()
        self.fire()
        self.lcu.post.assert_called_once_with(READY_CHECK + "/accept")

    def test_the_players_own_answer_is_kept(self):
        self.accept.enabled = True
        for answer in ("Declined", "Accepted"):
            with self.subTest(answer=answer):
                self.accept.on_ready_check(check())
                self.lcu.get.return_value = check(response=answer)
                self.fire()
                self.lcu.post.assert_not_called()

    def test_turned_off_during_the_second(self):
        self.accept.enabled = True
        self.accept.on_ready_check(check())
        self.accept.set_enabled(False)
        self.fire()
        self.lcu.post.assert_not_called()

    def test_other_events_start_nothing(self):
        self.accept.enabled = True
        for data in (None, check("Invalid"), check("EveryoneReady"), check(response="Declined")):
            self.accept.on_ready_check(data)
        self.timer.assert_not_called()

    def test_the_next_match_is_accepted_too(self):
        self.accept.enabled = True
        for _ in range(2):
            self.accept.on_ready_check(check())
            self.fire()
        self.assertEqual(self.lcu.post.call_count, 2)


if __name__ == "__main__":
    unittest.main()
