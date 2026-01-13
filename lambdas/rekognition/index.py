# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
from datetime import datetime, timedelta
import json
import boto3
import logging
import os
import requests
from time import sleep
from aws_embedded_metrics import metric_scope
from aws_xray_sdk.core import xray_recorder
from aws_xray_sdk.core import patch_all

patch_all()

S3Bucket = os.getenv('Bucket')

logger = logging.getLogger()
logger.setLevel(logging.INFO)

s3 = boto3.client('s3')
s3_bucket = S3Bucket

rek = boto3.client('rekognition')

status = ["success", "error", "moderated"]
year_week = datetime.now().strftime("%Y-W%U")
year_month = datetime.now().strftime("%Y-%m")
    
@metric_scope
def handler(event, context, metrics):   
    """
    Lambda handler for processing images with Amazon Rekognition.
    Performs content moderation and facial emotion detection.
    """
    try:
        r = requests.get(event["image_url"], allow_redirects=True, timeout=10)
        r.raise_for_status()
    except requests.exceptions.RequestException as e:
        logger.error(f"Failed to download image: {str(e)}")
        return {'result': 'Fail', 'msg': f"Image download failed: {str(e)}"}

    # Define attributes to request for DetectFaces API
    # Including EMOTIONS explicitly and additional new attributes for enhanced analysis
    attributes = [
        "DEFAULT",
        "EMOTIONS",  # Explicitly request emotion detection
        "EYE_DIRECTION",  # New attribute for eye gaze tracking
        "FACE_OCCLUDED",  # New attribute for face occlusion detection
        "AGE_RANGE",
        "GENDER",
        "EYEGLASSES",
        "EYES_OPEN",
        "MOUTH_OPEN",
        "MUSTACHE",
        "BEARD",
        "SMILE",
        "SUNGLASSES"
    ]

    # Content Moderation Detection
    retries = 0
    while retries < 5:
        try:
            xray_recorder.begin_subsegment('## Moderation')
            # Updated DetectModerationLabels call with explicit MinConfidence
            # The API now returns ContentTypes and TaxonomyLevel in the response
            mod_response = rek.detect_moderation_labels(
                Image={
                    'Bytes': r.content
                },
                MinConfidence=50  # Explicitly set to 50% as per best practices
            )
            xray_recorder.end_subsegment()
            break

        except rek.exceptions.ImageTooLargeException as e:
            logger.error(f"Image too large: {str(e)}")
            return {'result': 'Fail', 'msg': 'Image size exceeds allowed limit'}
        
        except rek.exceptions.InvalidImageFormatException as e:
            logger.error(f"Invalid image format: {str(e)}")
            return {'result': 'Fail', 'msg': 'Invalid image format (must be JPEG or PNG)'}
        
        except rek.exceptions.ProvisionedThroughputExceededException as e:
            logger.error(f"Throughput exceeded: {str(e)}")
            retries += 1
            if retries < 5:
                sleep_time = pow(2, retries) * 0.15
                logger.info(f"Throughput exceeded, retry {retries}/5, sleeping: {sleep_time}s")
                sleep(sleep_time)
            else:
                logger.error("Error: Moderation throughput backoff limit reached")
                return {'result': 'Fail', 'msg': 'Moderation API throughput limit exceeded'}
        
        except Exception as e:
            logger.error(f"Unexpected error in moderation: {str(e)}")
            retries += 1
            if retries < 5:
                sleep_time = pow(2, retries) * 0.15
                logger.info(f"Retry {retries}/5, sleeping: {sleep_time}s")
                sleep(sleep_time)
            else:
                logger.error("Error: Moderation backoff limit reached")
                return {'result': 'Fail', 'msg': f"{str(e)} - Moderation backoff limit"}

    # Process moderation response with new fields
    moderation_labels = mod_response.get("ModerationLabels", [])
    
    if len(moderation_labels) != 0:
        # Enhanced moderation response processing
        moderation_data = {
            'labels': moderation_labels,
            'model_version': mod_response.get("ModerationModelVersion"),
            'content_types': mod_response.get("ContentTypes", [])  # New field: predicted content types
        }
        
        # Log moderation details including new fields
        logger.info(f"Image moderated. Labels: {len(moderation_labels)}, "
                   f"ContentTypes: {moderation_data['content_types']}, "
                   f"Model: {moderation_data['model_version']}")
        
        # Include TaxonomyLevel information in logs for hierarchical categorization
        for label in moderation_labels:
            taxonomy_level = label.get('TaxonomyLevel')
            if taxonomy_level:
                logger.info(f"Label: {label.get('Name')}, "
                          f"Confidence: {label.get('Confidence'):.2f}%, "
                          f"TaxonomyLevel: {taxonomy_level}")
        
        metrics.set_namespace('TwitterRekognition')
        metrics.put_metric("ImagesModerated", 1, "Count")
        metrics.set_property("RequestId", context.aws_request_id)        
        metrics.set_property("Labels", moderation_labels)
        metrics.set_property("ContentTypes", moderation_data['content_types'])
        metrics.set_property("ModelVersion", moderation_data['model_version'])
        
        return {
            'result': 'Moderated',
            'moderation_data': moderation_data  # Backward compatible: maintaining existing output format
        }

    # Face Detection with Emotion Analysis
    retries = 0
    while retries < 5:
        try:
            xray_recorder.begin_subsegment('## DetectFaces')
            # Updated DetectFaces call with explicit emotion and new attributes
            rek_response = rek.detect_faces(
                Image={"Bytes": r.content},
                Attributes=attributes  # Includes EMOTIONS, EYE_DIRECTION, FACE_OCCLUDED
            )
            xray_recorder.end_subsegment()
            break

        except rek.exceptions.ImageTooLargeException as e:
            logger.error(f"Image too large for face detection: {str(e)}")
            return {'result': 'Fail', 'msg': 'Image size exceeds allowed limit'}
        
        except rek.exceptions.InvalidImageFormatException as e:
            logger.error(f"Invalid image format for face detection: {str(e)}")
            return {'result': 'Fail', 'msg': 'Invalid image format (must be JPEG or PNG)'}
        
        except rek.exceptions.ProvisionedThroughputExceededException as e:
            logger.error(f"Throughput exceeded in face detection: {str(e)}")
            retries += 1
            if retries < 5:
                sleep_time = pow(2, retries) * 0.15
                logger.info(f"Throughput exceeded, retry {retries}/5, sleeping: {sleep_time}s")
                sleep(sleep_time)
            else:
                logger.error("Error: FaceDetect throughput backoff limit reached")
                return {'result': 'Fail', 'msg': 'FaceDetect API throughput limit exceeded'}
        
        except Exception as e:
            logger.error(f"Unexpected error in face detection: {str(e)}")
            retries += 1
            if retries < 5:
                sleep_time = pow(2, retries) * 0.15
                logger.info(f"Retry {retries}/5, sleeping: {sleep_time}s")
                sleep(sleep_time)
            else:
                logger.error("Error: FaceDetect backoff limit reached")
                return {'result': 'Fail', 'msg': f"{str(e)} - FaceDetect backoff limit"}

    face_details = rek_response.get("FaceDetails", [])
    logger.info(f"FaceDetails detected: {len(face_details)}")

    if len(face_details) > 0:
        # Process face details with enhanced emotion analysis
        processed_faces = []
        
        for face in face_details:
            face_data = {
                'BoundingBox': face.get('BoundingBox'),
                'Confidence': face.get('Confidence'),
                'Landmarks': face.get('Landmarks', []),
                'Pose': face.get('Pose'),
                'Quality': face.get('Quality'),
                'AgeRange': face.get('AgeRange'),
                'Gender': face.get('Gender'),
                'Emotions': face.get('Emotions', []),  # Array with Type and Confidence
                'EyeDirection': face.get('EyeDirection'),  # New attribute
                'FaceOccluded': face.get('FaceOccluded'),  # New attribute
                'Eyeglasses': face.get('Eyeglasses'),
                'EyesOpen': face.get('EyesOpen'),
                'MouthOpen': face.get('MouthOpen'),
                'Mustache': face.get('Mustache'),
                'Beard': face.get('Beard'),
                'Smile': face.get('Smile'),
                'Sunglasses': face.get('Sunglasses')
            }
            
            # Log emotion details for analysis
            emotions = face_data.get('Emotions', [])
            if emotions:
                # Sort emotions by confidence to get dominant emotion
                sorted_emotions = sorted(emotions, key=lambda x: x.get('Confidence', 0), reverse=True)
                dominant_emotion = sorted_emotions[0] if sorted_emotions else None
                if dominant_emotion:
                    logger.info(f"Dominant emotion: {dominant_emotion.get('Type')} "
                              f"({dominant_emotion.get('Confidence', 0):.2f}%)")
            
            # Log new attributes if available
            if face_data.get('EyeDirection'):
                eye_dir = face_data['EyeDirection']
                logger.info(f"Eye direction - Yaw: {eye_dir.get('Yaw', 0):.2f}, "
                          f"Pitch: {eye_dir.get('Pitch', 0):.2f}, "
                          f"Confidence: {eye_dir.get('Confidence', 0):.2f}%")
            
            if face_data.get('FaceOccluded'):
                occlusion = face_data['FaceOccluded']
                logger.info(f"Face occlusion detected: {occlusion.get('Value', False)}, "
                          f"Confidence: {occlusion.get('Confidence', 0):.2f}%")
            
            processed_faces.append(face_data)
        
        # Maintain backward compatibility while adding enhanced data
        hdata = {
            'image_url': str(event["image_url"]),
            'full_text': event.get('full_text', ''),
            'facerecords': processed_faces,  # Enhanced with new attributes
            'tweet_id': event.get("tweet_id", ''),
            'face_count': len(processed_faces)
        }
        
        faces_count = len(face_details)
        logger.info(f"Successfully processed {faces_count} face(s) with emotion and enhanced attributes")
        
        return {
            'result': 'Succeed',
            'count': str(faces_count),
            'data': json.dumps(hdata)
        }
        
    else:
        logger.info('No faces detected in the image')
        return {'result': 'Fail', 'msg': 'Unable to recognize any face'}