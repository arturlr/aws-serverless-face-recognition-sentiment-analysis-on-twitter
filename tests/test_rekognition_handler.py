# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""
Unit tests for the refactored Rekognition handler.
"""
import json
import sys
import os
from unittest.mock import patch, MagicMock

import pytest

# Ensure the project root is on the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))


# --- Sample data ---

SAMPLE_FACE_DETAIL = {
    "BoundingBox": {
        "Width": 0.23,
        "Height": 0.35,
        "Left": 0.42,
        "Top": 0.18,
    },
    "AgeRange": {"Low": 25, "High": 35},
    "Smile": {"Value": True, "Confidence": 98.5},
    "Gender": {"Value": "Male", "Confidence": 99.2},
    "Emotions": [
        {"Type": "HAPPY", "Confidence": 95.3},
        {"Type": "SURPRISED", "Confidence": 3.1},
    ],
    "Landmarks": [
        {"Type": "eyeLeft", "X": 0.48, "Y": 0.32},
    ],
    "Pose": {"Roll": -2.1, "Yaw": 5.3, "Pitch": -1.2},
    "Quality": {"Brightness": 75.0, "Sharpness": 90.0},
    "Confidence": 99.8,
}

SAMPLE_EVENT = {
    "image_url": "http://example.com/test.jpg",
    "full_text": "Hello world selfie",
    "tweet_id": "tweet_123",
}


@pytest.fixture
def mock_context():
    ctx = MagicMock()
    ctx.aws_request_id = "test-request-id-123"
    return ctx


@pytest.fixture
def mock_metrics():
    return MagicMock()


def _import_handler(response_version='v1', attribute_preset='full'):
    """
    Force-reimport the handler module with specified env vars.
    Returns the module so tests can access its attributes.
    """
    # Set env vars before importing
    os.environ['REKOGNITION_RESPONSE_VERSION'] = response_version
    os.environ['REKOGNITION_ATTRIBUTE_PRESET'] = attribute_preset
    os.environ['Bucket'] = 'test-bucket'

    # Remove cached module and its dependencies
    for key in list(sys.modules.keys()):
        if 'lambdas.rekognition.index' in key:
            del sys.modules[key]

    import lambdas.rekognition.index as handler_module
    return handler_module


class TestHandlerV1Mode:
    """Tests for the handler in V1 (legacy) mode."""

    @patch('boto3.client')
    @patch('lambdas.rekognition.adapter.uuid.uuid4', return_value='test-uuid')
    def test_v1_mode_returns_legacy_format(self, mock_uuid, mock_boto_client,
                                           mock_context, mock_metrics):
        mock_rek_client = MagicMock()
        mock_s3_client = MagicMock()

        def client_factory(service, **kwargs):
            if service == 'rekognition':
                return mock_rek_client
            if service == 's3':
                return mock_s3_client
            return MagicMock()

        mock_boto_client.side_effect = client_factory

        mock_rek_client.detect_moderation_labels.return_value = {
            "ModerationLabels": [],
            "ModerationModelVersion": "6.1",
        }
        mock_rek_client.detect_faces.return_value = {
            "FaceDetails": [SAMPLE_FACE_DETAIL],
        }

        handler_module = _import_handler(response_version='v1')

        # Patch module-level objects after import
        handler_module.rek = mock_rek_client

        mock_response = MagicMock()
        mock_response.content = b'fake image bytes'

        with patch.object(handler_module.requests, 'get', return_value=mock_response):
            with patch.object(handler_module.xray_recorder, 'begin_subsegment'):
                with patch.object(handler_module.xray_recorder, 'end_subsegment'):
                    result = handler_module.handler.__wrapped__(
                        SAMPLE_EVENT, mock_context, mock_metrics
                    )

        assert result['result'] == 'Succeed'
        assert result['count'] == '1'
        assert 'data' in result

        data = json.loads(result['data'])
        assert 'facerecords' in data
        assert data['image_url'] == "http://example.com/test.jpg"
        assert data['full_text'] == "Hello world selfie"
        assert data['tweet_id'] == "tweet_123"

        face = data['facerecords'][0]
        assert face['Confidence'] == 99.8
        assert face['Gender']['Value'] == 'Male'
        assert face['Emotions'][0]['Type'] == 'HAPPY'
        assert face['AgeRange']['Low'] == 25
        assert face['BoundingBox']['Left'] == 0.42

    @patch('boto3.client')
    def test_moderation_path_returns_moderated(self, mock_boto_client,
                                               mock_context, mock_metrics):
        mock_rek_client = MagicMock()

        def client_factory(service, **kwargs):
            if service == 'rekognition':
                return mock_rek_client
            return MagicMock()

        mock_boto_client.side_effect = client_factory

        mock_rek_client.detect_moderation_labels.return_value = {
            "ModerationLabels": [{"Name": "Explicit", "Confidence": 95.0}],
            "ModerationModelVersion": "6.1",
        }

        handler_module = _import_handler(response_version='v1')
        handler_module.rek = mock_rek_client

        mock_response = MagicMock()
        mock_response.content = b'fake image bytes'

        with patch.object(handler_module.requests, 'get', return_value=mock_response):
            with patch.object(handler_module.xray_recorder, 'begin_subsegment'):
                with patch.object(handler_module.xray_recorder, 'end_subsegment'):
                    result = handler_module.handler.__wrapped__(
                        SAMPLE_EVENT, mock_context, mock_metrics
                    )

        assert result['result'] == 'Moderated'


class TestHandlerV2Mode:
    """Tests for the handler in V2 (enriched) mode."""

    @patch('boto3.client')
    @patch('lambdas.rekognition.adapter.uuid.uuid4', return_value='test-uuid')
    def test_v2_mode_returns_enriched_format(self, mock_uuid, mock_boto_client,
                                             mock_context, mock_metrics):
        mock_rek_client = MagicMock()

        def client_factory(service, **kwargs):
            if service == 'rekognition':
                return mock_rek_client
            return MagicMock()

        mock_boto_client.side_effect = client_factory

        mock_rek_client.detect_moderation_labels.return_value = {
            "ModerationLabels": [],
            "ModerationModelVersion": "6.1",
        }
        mock_rek_client.detect_faces.return_value = {
            "FaceDetails": [SAMPLE_FACE_DETAIL],
        }

        handler_module = _import_handler(response_version='v2')
        handler_module.rek = mock_rek_client

        mock_response = MagicMock()
        mock_response.content = b'fake image bytes'

        with patch.object(handler_module.requests, 'get', return_value=mock_response):
            with patch.object(handler_module.xray_recorder, 'begin_subsegment'):
                with patch.object(handler_module.xray_recorder, 'end_subsegment'):
                    result = handler_module.handler.__wrapped__(
                        SAMPLE_EVENT, mock_context, mock_metrics
                    )

        assert result['result'] == 'Succeed'
        assert result['count'] == '1'

        data = json.loads(result['data'])
        assert data['schema_version'] == '2.0'
        assert 'face_analyses' in data
        assert 'analysis_metadata' in data
        assert data['image_url'] == "http://example.com/test.jpg"
        assert len(data['face_analyses']) == 1
        face = data['face_analyses'][0]
        assert face['confidence'] == 99.8
        assert face['demographics']['gender']['value'] == 'Male'


class TestHandlerRetryLogic:
    """Tests for retry/backoff logic."""

    @patch('boto3.client')
    @patch('lambdas.rekognition.adapter.uuid.uuid4', return_value='test-uuid')
    def test_retry_on_moderation_exception(self, mock_uuid, mock_boto_client,
                                           mock_context, mock_metrics):
        mock_rek_client = MagicMock()

        def client_factory(service, **kwargs):
            if service == 'rekognition':
                return mock_rek_client
            return MagicMock()

        mock_boto_client.side_effect = client_factory

        # First call raises, second succeeds
        mock_rek_client.detect_moderation_labels.side_effect = [
            Exception("Throttled"),
            {"ModerationLabels": [], "ModerationModelVersion": "6.1"},
        ]
        mock_rek_client.detect_faces.return_value = {
            "FaceDetails": [SAMPLE_FACE_DETAIL],
        }

        handler_module = _import_handler(response_version='v1')
        handler_module.rek = mock_rek_client

        mock_response = MagicMock()
        mock_response.content = b'fake image bytes'

        with patch.object(handler_module.requests, 'get', return_value=mock_response):
            with patch.object(handler_module.xray_recorder, 'begin_subsegment'):
                with patch.object(handler_module.xray_recorder, 'end_subsegment'):
                    with patch.object(handler_module, 'sleep'):
                        result = handler_module.handler.__wrapped__(
                            SAMPLE_EVENT, mock_context, mock_metrics
                        )

        assert result['result'] == 'Succeed'

    @patch('boto3.client')
    def test_backoff_limit_returns_fail(self, mock_boto_client,
                                       mock_context, mock_metrics):
        mock_rek_client = MagicMock()

        def client_factory(service, **kwargs):
            if service == 'rekognition':
                return mock_rek_client
            return MagicMock()

        mock_boto_client.side_effect = client_factory

        # All calls raise
        mock_rek_client.detect_moderation_labels.side_effect = Exception("ServiceError")

        handler_module = _import_handler(response_version='v1')
        handler_module.rek = mock_rek_client

        mock_response = MagicMock()
        mock_response.content = b'fake image bytes'

        with patch.object(handler_module.requests, 'get', return_value=mock_response):
            with patch.object(handler_module.xray_recorder, 'begin_subsegment'):
                with patch.object(handler_module.xray_recorder, 'end_subsegment'):
                    with patch.object(handler_module, 'sleep'):
                        result = handler_module.handler.__wrapped__(
                            SAMPLE_EVENT, mock_context, mock_metrics
                        )

        assert result['result'] == 'Fail'
        assert 'Moderation backoff limit' in result['msg']
