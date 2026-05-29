# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""
Adapter layer for converting between V1 (legacy) and V2 (enriched) response formats.

Ensures backward compatibility with the processFaces Lambda while allowing
enriched data for new consumers.
"""
import uuid
from datetime import datetime, timezone

from lambdas.rekognition.rekognition_contract import (
    SCHEMA_VERSION,
    make_v1_response,
    make_v2_response,
)


def _build_face_analysis(face_detail):
    """Convert a single raw FaceDetail dict into the V2 face_analysis structure."""
    face_id = str(uuid.uuid4())

    # Demographics
    gender = face_detail.get("Gender", {})
    age_range = face_detail.get("AgeRange", {})
    smile = face_detail.get("Smile", {})

    demographics = {
        "gender": {
            "value": gender.get("Value", "Unknown"),
            "confidence": gender.get("Confidence", 0.0),
        },
        "age_range": {
            "low": age_range.get("Low", 0),
            "high": age_range.get("High", 0),
        },
        "smile": {
            "value": smile.get("Value", False),
            "confidence": smile.get("Confidence", 0.0),
        },
    }

    # Emotions
    raw_emotions = face_detail.get("Emotions", [])
    emotions = [
        {"type": e.get("Type", "UNKNOWN"), "confidence": e.get("Confidence", 0.0)}
        for e in raw_emotions
    ]

    # Bounding box
    raw_box = face_detail.get("BoundingBox", {})
    bounding_box = {
        "left": raw_box.get("Left", 0.0),
        "top": raw_box.get("Top", 0.0),
        "width": raw_box.get("Width", 0.0),
        "height": raw_box.get("Height", 0.0),
    }

    # Quality
    quality_data = face_detail.get("Quality", {})
    quality = {
        "brightness": quality_data.get("Brightness", 0.0),
        "sharpness": quality_data.get("Sharpness", 0.0),
    }

    # Pose
    pose_data = face_detail.get("Pose", {})
    pose = {
        "pitch": pose_data.get("Pitch", 0.0),
        "roll": pose_data.get("Roll", 0.0),
        "yaw": pose_data.get("Yaw", 0.0),
    }

    # Landmarks
    raw_landmarks = face_detail.get("Landmarks", [])
    landmarks = [
        {"type": lm.get("Type", ""), "x": lm.get("X", 0.0), "y": lm.get("Y", 0.0)}
        for lm in raw_landmarks
    ]

    return {
        "id": face_id,
        "confidence": face_detail.get("Confidence", 0.0),
        "demographics": demographics,
        "emotions": emotions,
        "bounding_box": bounding_box,
        "quality": quality,
        "pose": pose,
        "landmarks": landmarks,
        "raw_attributes": face_detail,
    }


def to_v2(raw_face_details, moderation_response, image_url, full_text,
           tweet_id, attributes_requested):
    """
    Convert raw Rekognition API responses into the V2 structured format.

    Args:
        raw_face_details: List of FaceDetail dicts from detect_faces response.
        moderation_response: Full response from detect_moderation_labels.
        image_url: URL of the analyzed image.
        full_text: Tweet text associated with the image.
        tweet_id: ID of the tweet.
        attributes_requested: List of attributes passed to detect_faces.

    Returns:
        dict: V2 response structure.
    """
    face_analyses = [_build_face_analysis(fd) for fd in raw_face_details]

    moderation_result = {
        "labels": moderation_response.get("ModerationLabels", []),
        "model_version": moderation_response.get("ModerationModelVersion", ""),
    }

    analysis_metadata = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "attributes_requested": attributes_requested,
        "api_version": "2016-06-27",
    }

    return make_v2_response(
        image_url=image_url,
        full_text=full_text,
        tweet_id=tweet_id,
        face_analyses=face_analyses,
        moderation_result=moderation_result,
        analysis_metadata=analysis_metadata,
    )


def to_v1(v2_response):
    """
    Convert a V2 response back to V1 format.

    Extracts the raw FaceDetails from each face_analysis entry to produce
    the format expected by the processFaces Lambda.

    Args:
        v2_response: Dict in V2 format.

    Returns:
        dict: V1 response structure with facerecords containing raw FaceDetails.
    """
    face_details = []
    for face_analysis in v2_response.get("face_analyses", []):
        raw = face_analysis.get("raw_attributes", {})
        face_details.append(raw)

    return make_v1_response(
        image_url=v2_response["image_url"],
        full_text=v2_response["full_text"],
        tweet_id=v2_response["tweet_id"],
        face_details=face_details,
    )


def adapt_response(v2_response, target_version='v1'):
    """
    Dispatch to the correct adapter based on the requested version.

    Args:
        v2_response: Dict in V2 format.
        target_version: 'v1' or 'v2'.

    Returns:
        dict: Response in the requested format.
    """
    if target_version == 'v1':
        return to_v1(v2_response)
    return v2_response
