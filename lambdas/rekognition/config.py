# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""
Configuration module for Rekognition face analysis attributes.

Provides configurable attribute presets for the DetectFaces API call.
"""
import os

DEFAULT_ATTRIBUTES = ['ALL']

ATTRIBUTE_PRESETS = {
    'minimal': ['DEFAULT'],
    'standard': ['DEFAULT', 'EMOTIONS', 'AGE_RANGE', 'GENDER'],
    'full': ['ALL'],
}

MIN_MODERATION_CONFIDENCE = 50


def get_attributes(preset_name_or_list=None):
    """
    Resolve a preset name or custom list into the Attributes parameter for DetectFaces.

    Args:
        preset_name_or_list: Either a string key from ATTRIBUTE_PRESETS, a list of
            attribute strings, or None (uses env var REKOGNITION_ATTRIBUTE_PRESET).

    Returns:
        list: Attributes list suitable for Rekognition DetectFaces API.

    Raises:
        ValueError: If preset_name is a string not found in ATTRIBUTE_PRESETS.
    """
    if preset_name_or_list is None:
        preset_name_or_list = os.environ.get('REKOGNITION_ATTRIBUTE_PRESET', 'full')

    if isinstance(preset_name_or_list, list):
        return preset_name_or_list

    preset_name = preset_name_or_list
    if preset_name not in ATTRIBUTE_PRESETS:
        raise ValueError(
            f"Unknown attribute preset: '{preset_name}'. "
            f"Valid presets are: {list(ATTRIBUTE_PRESETS.keys())}"
        )
    return ATTRIBUTE_PRESETS[preset_name]
