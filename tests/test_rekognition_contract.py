# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""
Unit tests for rekognition_contract, config, and adapter modules.
"""
import pytest
import sys
import os

# Ensure the project root is on the path so that 'lambdas.rekognition' imports work
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from lambdas.rekognition.rekognition_contract import (
    SCHEMA_VERSION,
    make_v1_response,
    make_v2_response,
)
from lambdas.rekognition.config import (
    get_attributes,
    ATTRIBUTE_PRESETS,
    DEFAULT_ATTRIBUTES,
    MIN_MODERATION_CONFIDENCE,
)
from lambdas.rekognition.adapter import to_v2, to_v1, adapt_response


# --- Sample data representing a realistic Rekognition DetectFaces response ---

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
        {"Type": "CALM", "Confidence": 1.6},
    ],
    "Landmarks": [
        {"Type": "eyeLeft", "X": 0.48, "Y": 0.32},
        {"Type": "eyeRight", "X": 0.56, "Y": 0.31},
        {"Type": "nose", "X": 0.52, "Y": 0.40},
    ],
    "Pose": {"Roll": -2.1, "Yaw": 5.3, "Pitch": -1.2},
    "Quality": {"Brightness": 75.0, "Sharpness": 90.0},
    "Confidence": 99.8,
}

SAMPLE_MODERATION_RESPONSE = {
    "ModerationLabels": [],
    "ModerationModelVersion": "6.1",
}


class TestConfig:
    """Tests for the config module."""

    def test_get_attributes_full_preset(self):
        result = get_attributes('full')
        assert result == ['ALL']

    def test_get_attributes_minimal_preset(self):
        result = get_attributes('minimal')
        assert result == ['DEFAULT']

    def test_get_attributes_standard_preset(self):
        result = get_attributes('standard')
        assert result == ['DEFAULT', 'EMOTIONS', 'AGE_RANGE', 'GENDER']

    def test_get_attributes_custom_list(self):
        custom = ['DEFAULT', 'EMOTIONS']
        result = get_attributes(custom)
        assert result == custom

    def test_get_attributes_unknown_preset_raises(self):
        with pytest.raises(ValueError, match="Unknown attribute preset"):
            get_attributes('nonexistent')

    def test_get_attributes_env_var_fallback(self, monkeypatch):
        monkeypatch.setenv('REKOGNITION_ATTRIBUTE_PRESET', 'minimal')
        result = get_attributes(None)
        assert result == ['DEFAULT']

    def test_default_attributes_value(self):
        assert DEFAULT_ATTRIBUTES == ['ALL']

    def test_min_moderation_confidence(self):
        assert MIN_MODERATION_CONFIDENCE == 50


class TestContract:
    """Tests for the rekognition_contract module."""

    def test_schema_version(self):
        assert SCHEMA_VERSION == '2.0'

    def test_make_v1_response_structure(self):
        v1 = make_v1_response(
            image_url="http://example.com/img.jpg",
            full_text="test tweet",
            tweet_id="12345",
            face_details=[SAMPLE_FACE_DETAIL],
        )
        assert "image_url" in v1
        assert "full_text" in v1
        assert "tweet_id" in v1
        assert "facerecords" in v1
        assert v1["facerecords"] == [SAMPLE_FACE_DETAIL]

    def test_make_v2_response_structure(self):
        v2 = make_v2_response(
            image_url="http://example.com/img.jpg",
            full_text="test tweet",
            tweet_id="12345",
            face_analyses=[{"id": "abc", "confidence": 99.0}],
            moderation_result={"labels": [], "model_version": "6.1"},
            analysis_metadata={
                "timestamp": "2024-01-01T00:00:00+00:00",
                "attributes_requested": ["ALL"],
                "api_version": "2016-06-27",
            },
        )
        assert v2["schema_version"] == SCHEMA_VERSION
        assert "image_url" in v2
        assert "full_text" in v2
        assert "tweet_id" in v2
        assert "analysis_metadata" in v2
        assert "face_analyses" in v2
        assert "moderation_result" in v2
        assert v2["analysis_metadata"]["api_version"] == "2016-06-27"


class TestAdapter:
    """Tests for the adapter module."""

    def test_to_v2_produces_valid_structure(self):
        v2 = to_v2(
            raw_face_details=[SAMPLE_FACE_DETAIL],
            moderation_response=SAMPLE_MODERATION_RESPONSE,
            image_url="http://example.com/img.jpg",
            full_text="hello world",
            tweet_id="t001",
            attributes_requested=["ALL"],
        )
        assert v2["schema_version"] == "2.0"
        assert v2["image_url"] == "http://example.com/img.jpg"
        assert v2["full_text"] == "hello world"
        assert v2["tweet_id"] == "t001"
        assert len(v2["face_analyses"]) == 1

        face = v2["face_analyses"][0]
        assert "id" in face
        assert face["confidence"] == 99.8
        assert face["demographics"]["gender"]["value"] == "Male"
        assert face["demographics"]["age_range"]["low"] == 25
        assert face["demographics"]["age_range"]["high"] == 35
        assert face["demographics"]["smile"]["value"] is True
        assert len(face["emotions"]) == 3
        assert face["emotions"][0]["type"] == "HAPPY"
        assert face["bounding_box"]["left"] == 0.42
        assert face["quality"]["brightness"] == 75.0
        assert face["pose"]["roll"] == -2.1
        assert len(face["landmarks"]) == 3
        assert face["raw_attributes"] == SAMPLE_FACE_DETAIL

        assert v2["moderation_result"]["labels"] == []
        assert v2["moderation_result"]["model_version"] == "6.1"
        assert "timestamp" in v2["analysis_metadata"]
        assert v2["analysis_metadata"]["attributes_requested"] == ["ALL"]

    def test_to_v1_produces_legacy_format(self):
        v2 = to_v2(
            raw_face_details=[SAMPLE_FACE_DETAIL],
            moderation_response=SAMPLE_MODERATION_RESPONSE,
            image_url="http://example.com/img.jpg",
            full_text="hello world",
            tweet_id="t001",
            attributes_requested=["ALL"],
        )
        v1 = to_v1(v2)

        assert "facerecords" in v1
        assert v1["image_url"] == "http://example.com/img.jpg"
        assert v1["full_text"] == "hello world"
        assert v1["tweet_id"] == "t001"
        assert len(v1["facerecords"]) == 1

        face = v1["facerecords"][0]
        assert face["Confidence"] == 99.8
        assert face["Gender"]["Value"] == "Male"
        assert face["Emotions"][0]["Type"] == "HAPPY"
        assert face["AgeRange"]["Low"] == 25
        assert face["AgeRange"]["High"] == 35
        assert face["BoundingBox"]["Left"] == 0.42
        assert face["BoundingBox"]["Width"] == 0.23

    def test_roundtrip_preserves_processfaces_format(self):
        """to_v2 then to_v1 produces output matching what processFaces expects."""
        v2 = to_v2(
            raw_face_details=[SAMPLE_FACE_DETAIL],
            moderation_response=SAMPLE_MODERATION_RESPONSE,
            image_url="http://example.com/img.jpg",
            full_text="tweet text",
            tweet_id="t002",
            attributes_requested=["ALL"],
        )
        v1 = to_v1(v2)

        # Validate all fields processFaces uses
        face = v1["facerecords"][0]
        assert "Confidence" in face
        assert "Gender" in face
        assert "Value" in face["Gender"]
        assert "Emotions" in face
        assert "AgeRange" in face
        assert "BoundingBox" in face
        assert "Left" in face["BoundingBox"]
        assert "Top" in face["BoundingBox"]
        assert "Width" in face["BoundingBox"]
        assert "Height" in face["BoundingBox"]

        # Values should be identical to original
        assert face["Confidence"] == SAMPLE_FACE_DETAIL["Confidence"]
        assert face["Gender"] == SAMPLE_FACE_DETAIL["Gender"]
        assert face["Emotions"] == SAMPLE_FACE_DETAIL["Emotions"]
        assert face["AgeRange"] == SAMPLE_FACE_DETAIL["AgeRange"]
        assert face["BoundingBox"] == SAMPLE_FACE_DETAIL["BoundingBox"]

    def test_adapt_response_v1(self):
        v2 = to_v2(
            raw_face_details=[SAMPLE_FACE_DETAIL],
            moderation_response=SAMPLE_MODERATION_RESPONSE,
            image_url="http://example.com/img.jpg",
            full_text="text",
            tweet_id="t003",
            attributes_requested=["ALL"],
        )
        result = adapt_response(v2, target_version='v1')
        assert "facerecords" in result
        assert "schema_version" not in result

    def test_adapt_response_v2(self):
        v2 = to_v2(
            raw_face_details=[SAMPLE_FACE_DETAIL],
            moderation_response=SAMPLE_MODERATION_RESPONSE,
            image_url="http://example.com/img.jpg",
            full_text="text",
            tweet_id="t003",
            attributes_requested=["ALL"],
        )
        result = adapt_response(v2, target_version='v2')
        assert result["schema_version"] == "2.0"
        assert "face_analyses" in result

    def test_multiple_faces(self):
        """Adapter handles multiple face details correctly."""
        face2 = SAMPLE_FACE_DETAIL.copy()
        face2 = dict(SAMPLE_FACE_DETAIL)
        face2["Gender"] = {"Value": "Female", "Confidence": 97.0}
        face2["Confidence"] = 95.0

        v2 = to_v2(
            raw_face_details=[SAMPLE_FACE_DETAIL, face2],
            moderation_response=SAMPLE_MODERATION_RESPONSE,
            image_url="http://example.com/img.jpg",
            full_text="text",
            tweet_id="t004",
            attributes_requested=["ALL"],
        )
        assert len(v2["face_analyses"]) == 2

        v1 = to_v1(v2)
        assert len(v1["facerecords"]) == 2
        assert v1["facerecords"][0]["Gender"]["Value"] == "Male"
        assert v1["facerecords"][1]["Gender"]["Value"] == "Female"
