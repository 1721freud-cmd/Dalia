import json
import unittest

from pengu.communication.message_handler import MessageHandler


class PluginLogTests(unittest.TestCase):
    def setUp(self):
        self.handler = MessageHandler.__new__(MessageHandler)

    def _send(self, message_type, **payload):
        self.handler.handle_message(json.dumps({"type": message_type, **payload}))

    def test_plugin_logs_keep_their_source_and_level(self):
        with self.assertLogs(
            "pengu.communication.message_handler", level="WARNING"
        ) as logs:
            self._send(
                "plugin-log",
                source="ClassicRandom",
                level="warn",
                message="projection delayed",
                data={"skinId": 60055029},
            )

        self.assertIn("[PLUGIN:ClassicRandom] projection delayed", logs.output[0])
        self.assertIn("60055029", logs.output[0])


if __name__ == "__main__":
    unittest.main()
