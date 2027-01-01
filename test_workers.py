import json
import unittest
from unittest.mock import Mock, patch

import workers


class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.queue = Mock()
        self.queue.create_queue.side_effect = lambda QueueName: {"QueueUrl": QueueName}
        self.queue.get_queue_attributes.return_value = {"Attributes": {"QueueArn": "local-dlq"}}
        self.queue.receive_message.return_value = {"Messages": [{"Body": "42", "ReceiptHandle": "receipt"}]}

    @patch("workers.process", side_effect=ValueError("Invalid edition"))
    def test_failed_import_is_left_for_redelivery(self, process):
        with self.assertRaises(ValueError):
            workers.consume(self.queue)
        process.assert_called_once_with(42)
        self.queue.delete_message.assert_not_called()
        self.queue.get_queue_attributes.assert_called_once_with(
            QueueUrl=workers.DEAD_LETTER, AttributeNames=["QueueArn"])
        config = self.queue.set_queue_attributes.call_args.kwargs
        self.assertEqual(config["QueueUrl"], workers.QUEUE)
        self.assertEqual(json.loads(config["Attributes"]["RedrivePolicy"]),
                         {"maxReceiveCount": "3", "deadLetterTargetArn": "local-dlq"})

    @patch("workers.process")
    def test_ack_after_processing(self, process):
        process.side_effect = lambda job: self.queue.delete_message.assert_not_called()
        workers.consume(self.queue)
        process.assert_called_once_with(42)
        self.queue.delete_message.assert_called_once_with(QueueUrl=workers.QUEUE, ReceiptHandle="receipt")
