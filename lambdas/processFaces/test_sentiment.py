# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
import io
import json
import unittest
from unittest.mock import MagicMock, patch

from botocore.exceptions import ClientError


def make_bedrock_response(sentiment_text):
    """Helper to create a mock Bedrock invoke_model response."""
    body_content = json.dumps({"content": [{"text": sentiment_text}]}).encode()
    mock_body = MagicMock()
    mock_body.read.return_value = body_content
    return {"body": mock_body}


def make_client_error(error_code, message="error"):
    """Helper to create a botocore ClientError."""
    error_response = {'Error': {'Code': error_code, 'Message': message}}
    return ClientError(error_response, 'InvokeModel')


class TestGetSentiment(unittest.TestCase):

    @patch('index.bedrock_runtime')
    def test_positive_sentiment(self, mock_bedrock):
        from index import GetSentiment
        mock_bedrock.invoke_model.return_value = make_bedrock_response("POSITIVE")
        result = GetSentiment("I love this!", "en")
        self.assertEqual(result, "POSITIVE")
        mock_bedrock.invoke_model.assert_called_once()

    @patch('index.bedrock_runtime')
    def test_negative_sentiment(self, mock_bedrock):
        from index import GetSentiment
        mock_bedrock.invoke_model.return_value = make_bedrock_response("NEGATIVE")
        result = GetSentiment("I hate this!", "en")
        self.assertEqual(result, "NEGATIVE")

    @patch('index.bedrock_runtime')
    def test_neutral_sentiment(self, mock_bedrock):
        from index import GetSentiment
        mock_bedrock.invoke_model.return_value = make_bedrock_response("NEUTRAL")
        result = GetSentiment("The sky is blue.", "en")
        self.assertEqual(result, "NEUTRAL")

    @patch('index.bedrock_runtime')
    def test_mixed_sentiment(self, mock_bedrock):
        from index import GetSentiment
        mock_bedrock.invoke_model.return_value = make_bedrock_response("MIXED")
        result = GetSentiment("I love the food but hate the service.", "en")
        self.assertEqual(result, "MIXED")

    @patch('index.time.sleep')
    @patch('index.bedrock_runtime')
    def test_retry_on_throttling(self, mock_bedrock, mock_sleep):
        from index import GetSentiment
        mock_bedrock.invoke_model.side_effect = [
            make_client_error('ThrottlingException', 'Rate exceeded'),
            make_bedrock_response("POSITIVE"),
        ]
        result = GetSentiment("Great day!", "en")
        self.assertEqual(result, "POSITIVE")
        self.assertEqual(mock_bedrock.invoke_model.call_count, 2)
        mock_sleep.assert_called_once_with(1)  # 2^0 = 1

    @patch('index.time.sleep')
    @patch('index.bedrock_runtime')
    def test_graceful_degradation_after_retries(self, mock_bedrock, mock_sleep):
        from index import GetSentiment
        mock_bedrock.invoke_model.side_effect = make_client_error(
            'ServiceUnavailableException', 'Service unavailable'
        )
        result = GetSentiment("Hello world", "en")
        self.assertEqual(result, "NEUTRAL")
        self.assertEqual(mock_bedrock.invoke_model.call_count, 3)
        self.assertEqual(mock_sleep.call_count, 2)  # sleeps between attempts 1-2 and 2-3

    @patch('index.bedrock_runtime')
    def test_invalid_model_response_returns_neutral(self, mock_bedrock):
        from index import GetSentiment
        mock_bedrock.invoke_model.return_value = make_bedrock_response(
            "I think it's positive"
        )
        result = GetSentiment("Nice weather today.", "en")
        self.assertEqual(result, "NEUTRAL")

    def test_get_dominant_language_returns_en(self):
        from index import GetDominantLanguage
        result = GetDominantLanguage("This is a test tweet with some text")
        self.assertEqual(result, "en")

    def test_get_dominant_language_short_text(self):
        from index import GetDominantLanguage
        result = GetDominantLanguage("Hi")
        self.assertEqual(result, "en")


if __name__ == '__main__':
    unittest.main()
