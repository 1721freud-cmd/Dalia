import json
import unittest
from unittest.mock import Mock, patch

from pengu.communication.message_handler import MessageHandler


class MessageIsolationTests(unittest.TestCase):
    """An error in one message used to escape to the WebSocket server, which
    closed the bridge: the plugins lost Dalia until they reconnected"""

    def setUp(self):
        self.handler = MessageHandler.__new__(MessageHandler)

    def test_a_failing_handler_does_not_raise_to_the_connection(self):
        with patch.object(MessageHandler, "_handle_request_local_preview", side_effect=KeyError("skinId")), \
                self.assertLogs(level="ERROR"):
            self.handler.handle_message(json.dumps({"type": "request-local-preview"}))

    def test_the_next_message_is_still_handled(self):
        handled = []
        with patch.object(MessageHandler, "_handle_request_local_preview",
                          side_effect=[KeyError("skinId"), None]) as request_local_preview, \
                self.assertLogs(level="ERROR"):
            self.handler.handle_message(json.dumps({"type": "request-local-preview"}))
            self.handler.handle_message(json.dumps({"type": "request-local-preview", "skinId": 1}))
            handled.append(request_local_preview.call_count)
        self.assertEqual(handled, [2])

    def test_a_handler_that_keeps_failing_is_reported_once(self):
        with patch.object(MessageHandler, "_handle_request_local_preview", side_effect=KeyError("skinId")),                 self.assertLogs(level="ERROR") as logs:
            for _ in range(20):
                self.handler.handle_message(json.dumps({"type": "request-local-preview"}))
        self.assertEqual(len(logs.output), 1)

    def test_json_that_is_not_an_object_is_ignored(self):
        for message in ("[1, 2]", "42", '"text"', "null"):
            with self.subTest(message=message), self.assertLogs(level="WARNING"):
                self.handler.handle_message(message)


if __name__ == "__main__":
    unittest.main()
