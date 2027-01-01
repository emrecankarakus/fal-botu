import hashlib
import json
import os
from unittest import TestCase
from unittest.mock import Mock, patch

import gateway


class WebhookTests(TestCase):
    def setUp(self):
        self.queue = Mock()
        self.event = {"requestContext": {"http": {"method": "POST"}},
                      "headers": {"x-telegram-bot-api-secret-token": "test"},
                      "body": json.dumps({"update_id": 123, "message": {
                          "text": "/help", "chat": {"id": -12}, "from": {"id": 24}}})}
        self.enterContext(patch.object(gateway, "_queue", self.queue))
        self.enterContext(patch.dict(os.environ, QUEUE_URL="test",
                                     TOKEN_HASH=hashlib.sha256(b"test").hexdigest()))

    def test_authentication(self):
        self.assertEqual(gateway.handler(dict(self.event, headers={}), None)["statusCode"], 403)
        self.assertEqual(gateway.handler(dict(self.event, body="{"), None)["statusCode"], 400)
        self.queue.send_message.assert_not_called()

    def test_order_and_replay(self):
        self.assertEqual(gateway.handler(self.event, None)["statusCode"], 200)
        self.queue.send_message.assert_called_once_with(QueueUrl="test", MessageBody=self.event["body"],
            MessageGroupId="-12:24", MessageDeduplicationId="123")

    def test_queue_failure_is_not_acknowledged(self):
        self.queue.send_message.side_effect = RuntimeError()
        with self.assertRaises(RuntimeError):
            gateway.handler(self.event, None)

    def test_malformed_and_oversized_input(self):
        for body in ("{", "!", "a" * 333337):
            self.assertIn(gateway.handler(dict(self.event, body=body, isBase64Encoded=True),
                                         None)["statusCode"], (400, 413))
        self.queue.send_message.assert_not_called()
