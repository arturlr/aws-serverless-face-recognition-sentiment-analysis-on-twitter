# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""
Rekognition response schema definitions.

Defines V1 (legacy) and V2 (enriched) response formats for the Rekognition Lambda.
"""

SCHEMA_VERSION = '2.0'

# V1 Response Schema (legacy format)
# {
#     "image_url": str,
#     "full_text": str,
#     "tweet_id": str,
#     "facerecords": [
#         {
#             "Confidence": float,
#             "Gender": {"Value": str, "Confidence": float},
#             "Emotions": [{"Type": str, "Confidence": float}, ...],
#             "AgeRange": {"Low": int, "High": int},
#             "BoundingBox": {"Left": float, "Top": float, "Width": float, "Height": float},
#             ... (other raw FaceDetails fields)
#         }
#     ]
# }

# V2 Response Schema (enriched format)
# {
#     "schema_version": str,
#     "image_url": str,
#     "full_text": str,
#     "tweet_id": str,
#     "analysis_metadata": {
#         "timestamp": str (ISO 8601),
#         "attributes_requested": list,
#         "api_version": str
#     },
#     "face_analyses": [
#         {
#             "id": str,
#             "confidence": float,
#             "demographics": {
#                 "gender": {"value": str, "confidence": float},
#                 "age_range": {"low": int, "high": int},
#                 "smile": {"value": bool, "confidence": float}
#             },
#             "emotions": [{"type": str, "confidence": float}, ...],
#             "bounding_box": {"left": float, "top": float, "width": float, "height": float},
#             "quality": {"brightness": float, "sharpness": float},
#             "pose": {"pitch": float, "roll": float, "yaw": float},
#             "landmarks": [{"type": str, "x": float, "y": float}, ...],
#             "raw_attributes": dict
#         }
#     ],
#     "moderation_result": {
#         "labels": list,
#         "model_version": str
#     }
# }


def make_v1_response(image_url, full_text, tweet_id, face_details):
    """Create a V1 (legacy) response dict."""
    return {
        "image_url": image_url,
        "full_text": full_text,
        "tweet_id": tweet_id,
        "facerecords": face_details,
    }


def make_v2_response(image_url, full_text, tweet_id, face_analyses,
                     moderation_result, analysis_metadata):
    """Create a V2 (enriched) response dict."""
    return {
        "schema_version": SCHEMA_VERSION,
        "image_url": image_url,
        "full_text": full_text,
        "tweet_id": tweet_id,
        "analysis_metadata": analysis_metadata,
        "face_analyses": face_analyses,
        "moderation_result": moderation_result,
    }
