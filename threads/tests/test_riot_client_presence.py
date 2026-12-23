import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import requests

from threads.utilities import riot_client_presence as presence


class RiotClientPresenceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.lockfile = Path(folder.name) / "lockfile"
        self.lockfile.write_text("Riot Client:1:5000:secret:https", encoding="utf-8")
        for target, kwargs in ((presence, {"attribute": "_lockfile", "return_value": self.lockfile}),
                               (presence.requests, {"attribute": "request"})):
            p = patch.object(target, **kwargs)
            self.request = p.start()
            self.addCleanup(p.stop)
        self.request.return_value.json.return_value = {"presences": [
            {"puuid": "friend", "product": "riot_client", "state": "chat"},
            {"puuid": "me", "product": "league_of_legends", "state": "chat"},
            {"puuid": "me", "product": "riot_client", "state": "chat", "packedData": "x", "time": 7},
        ]}

    def test_only_the_state_of_the_players_own_riot_client_changes(self):
        self.assertTrue(presence.set_state("me", "offline"))
        method, url = self.request.call_args.args
        body = self.request.call_args.kwargs["json"]
        self.assertEqual((method, url), ("PUT", "https://127.0.0.1:5000/chat/v3/me"))
        self.assertEqual((body["state"], body["packedData"]), ("offline", "x"))
        self.assertEqual((body["shared"]["product"], body["shared"]["time"]), ("riot_client", 7))

    def test_nothing_is_sent_when_it_is_already_so(self):
        self.assertTrue(presence.set_state("me", "chat"))
        self.request.assert_called_once()

    def test_a_refusal_is_told(self):
        self.request.return_value = Mock(raise_for_status=Mock(side_effect=requests.HTTPError()))
        self.assertFalse(presence.set_state("me", "offline"))

    def test_no_riot_client_is_nothing_to_hide(self):
        self.lockfile.unlink()
        self.assertTrue(presence.set_state("me", "offline"))
        self.request.assert_not_called()


if __name__ == "__main__":
    unittest.main()
