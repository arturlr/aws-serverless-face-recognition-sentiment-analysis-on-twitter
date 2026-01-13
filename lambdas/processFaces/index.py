# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
import json
import urllib
import boto3
import logging
import base64
import time
import os
import requests
import random
import uuid
from datetime import datetime, timedelta
from aws_embedded_metrics import metric_scope
from PIL import Image
from io import BytesIO
from aws_xray_sdk.core import xray_recorder
from aws_xray_sdk.core import patch_all

patch_all()

BUCKET_NAME = os.getenv('BUCKET_NAME')
FireHoseName = os.getenv('TwitterDeliveryStream')

logger = logging.getLogger()
logger.setLevel(logging.INFO)

s3 = boto3.client('s3')
bedrock_runtime = boto3.client('bedrock-runtime')
firehose = boto3.client('firehose')

male_names = ["Michael","Patrick","Stefan","Daniel","Thomas","Christoph","Dominik","Lukas","Philip","Florian","Manuel","Andreas","Alexander","Markus","Martin","Matthias","Christian","Mario","Bernhard","Johannes","Maximilian","Benjamin","Raphael","Peter","Christopher","René","Simon","Marco","Fabian","Julian","Marcel","Georg","Jakob","Tobias","Clemens","Robert","Oliver","Paul","Jürgen","Wolfgang","Felix","Josef","Hannes","Roman","Gerald","Sascha","Franz","Klaus","Pascal","Roland","Richard","Gregor","Harald","Gerhard","Armin","Gabriel","Marc","Alex","Alexis","Antonio","Austin","Beau","Beckett","Bentley","Brayden","Bryce","Caden","Caleb","Camden","Cameron","Carter","Casey","Cash","Charles","Charlie","Chase","Clark","Cohen","Connor","Cooper","David","Dawson","Declan","Dominic","Drake","Drew","Dylan","Edward","Eli","Elijah","Elliot","Emerson","Emmett","Ethan","Evan","Ezra","Felix","Gage","Gavin","Gus","Harrison","Hayden","Henry","Hudson","Hunter","Isaac","Jace","Jack","Jackson","Jacob","James","Jase","Jayden","John","Jonah","Joseph","Kai","Kaiden","Kingston","Levi","Liam","Logan","Lucas","Luke","Marcus","Mason","Matthew","Morgan","Nate","Nathan","Noah","Nolan","Oliver","Owen","Parker","Raphaël","Riley","Ryan","Samuel","Sebastian","Seth","Simon","Tanner","Taylor","Theo","Tristan","Turner","Ty","William","Wyatt"]
female_names = ["Julia","Lisa","Stefanie","Katharina","Melanie","Christina","Sabrina","Sarah","Anna","Sandra","Katrin","Carina","Bianca","Nicole","Jasmin","Kerstin","Tanja","Jennifer","Verena","Daniela","Theresa","Viktoria","Elisabeth","Nadine","Nina","Tamara","Madalena","Claudia","Jacquelina","Mach","Marie","Marlene","Eva","Sophie","Magdalena","Karin","Barbara","Alexandra","Laura","Isabella","Lena","Michelle","Anja","Vanessa","Simone","Teresa","Michaela","Corinna","Hannah","Petra","Marina","Patricia","Andrea","Martina","Manuela","Angela","Monika","Diana","Christine","Denise","Natalie","Yvonne","Franziska","Iris","Sonja","Angelika","Bettina","Sylvia","Doris","Christa","Renate","Susanne","Birgit","Helga","Ingrid","Elke","Heike","Silvia","Beate","Brigitte","Ute","Annette","Gisela","Hildegard","Edith","Elfriede","Gertrud","Johanna","Maria","Anna","Emma","Sophia","Olivia","Ava","Mia","Isabella","Riley","Aria","Zoe","Lily","Chloe","Layla","Madison","Ella","Nora","Leah","Grace","Scarlett","Camila","Penelope","Victoria","Aubrey","Lucy","Evelyn","Claire","Stella","Skylar","Hannah","Addison","Ellie","Natalie","Audrey","Lillian","Brooklyn","Samantha","Maya","Aaliyah","Savannah","Anna","Kennedy","Autumn","Naomi","Hailey","Piper","Ruby","Serenity","Eva","Genesis","Ariana","Madelyn","Lydia","Bella","Alexa","Peyton","Kaylee","Clara","Allison","Gabriella","Sophie","Sadie","Arianna","Caroline","Emilia"]
surnames = ["Silva","Lopez","Rodrigues","Jones","Martinez","Hernandez","Abbot","Ross","Pitt","Foster","Gruber","Huber","Bauer","Wagner","Müller","Pichler","Steiner","Moser","Mayer","Hofer","Leitner","Berger","Fuchs","Eder","Fischer","Schmid","Winkler","Weber","Schwarz","Maier","Schneider","Reiter","Mayr","Schmidt","Egger","Wimmer","Wallner","Koller","Lechner","Brunner","Lang","Baumgartner","Binder","Auer","Wolf","Ebner","Jäger","Grabner","Decker","Haas","Horvath","Kovacs","Novak","Sommer","Graf","Schuster","Lehner","Weiss","Böhm","König","Pfeifer","Hofmann","Winter","Schubert","Koch","Kraus","Schreiber","Klein","Hofbauer","Zimmermann","Roth","Holzer","Kramer","Neumann","Öztürk","Deniz","Yılmaz","Aslan","Demir","Celik"]

def GetDominantLanguage(tweet_text):
    language = "en"
    try:                
        if len(tweet_text) > 25:
            # Construct prompt for Bedrock to detect language
            prompt = "Human: Analyze the following text and identify its primary language. Return only the ISO 639-1 language code (e.g., 'en' for English, 'es' for Spanish, 'fr' for French, 'de' for German, 'pt' for Portuguese, 'ja' for Japanese, etc.).\n\nText: " + tweet_text + "\n\nAssistant: Language code:"
            
            # Call Bedrock API with Claude 3 Haiku
            request_body = {
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": 10,
                "messages": [
                    {
                        "role": "user",
                        "content": prompt
                    }
                ]
            }
            
            response = bedrock_runtime.invoke_model(
                modelId='anthropic.claude-3-haiku-20240307-v1:0',
                body=json.dumps(request_body)
            )
            
            # Parse response
            response_body = json.loads(response['body'].read())
            language_code = response_body['content'][0]['text'].strip().lower()
            
            # Validate language code format (2-letter ISO 639-1)
            if len(language_code) == 2 and language_code.isalpha():
                language = language_code
            
            return language

        else:
            return language

    except Exception as e:
        logger.error('Something went wrong: ' + str(e))
        return language

def GetSentiment(tweet_text, language_code):
    try:
        # Construct prompt for Bedrock to analyze sentiment
        prompt = "Human: Analyze the sentiment of the following text. Return ONLY one of these four words: POSITIVE, NEGATIVE, NEUTRAL, or MIXED.\n\nText: " + tweet_text + "\n\nAssistant: Sentiment:"
        
        # Call Bedrock API with Claude 3 Haiku
        request_body = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 10,
            "messages": [
                {
                    "role": "user",
                    "content": prompt
                }
            ]
        }
        
        response = bedrock_runtime.invoke_model(
            modelId='anthropic.claude-3-haiku-20240307-v1:0',
            body=json.dumps(request_body)
        )
        
        # Parse response
        response_body = json.loads(response['body'].read())
        sentiment = response_body['content'][0]['text'].strip().upper()
        
        # Validate sentiment is one of the expected values
        valid_sentiments = ['POSITIVE', 'NEGATIVE', 'NEUTRAL', 'MIXED']
        if sentiment in valid_sentiments:
            return sentiment
        else:
            # If response doesn't match, try to extract the sentiment
            for valid_sentiment in valid_sentiments:
                if valid_sentiment in sentiment:
                    return valid_sentiment
            return 'NEUTRAL'  # Default fallback

    except Exception as e:
        logger.error('Something went wrong: ' + str(e))        
        return 'NEUTRAL'
    
@metric_scope
def handler(event, context, metrics):
    try:
        if "result" in event:
            if event["result"] == "Moderated":
                logger.warning(event["msg"])
                return {'result': 'Moderated' }      

        faces_count = 0
        low_res_count = 0
        face_not_identified_count = 0
        faces = []
        fdata = {}
        event_data = json.loads(event["data"])        
        identified_faces = event_data["facerecords"]
        fdata["first_name"] = 'NULL'
        fdata["last_name"] = 'NULL'
        logger.info('## Sentiment Analysis for ' + event_data["tweet_id"])
        xray_recorder.begin_subsegment('## Bedrock Calls')
        language = GetDominantLanguage(event_data["full_text"])        
        sentiment = GetSentiment(event_data["full_text"],language)
        xray_recorder.end_subsegment()

        for face in identified_faces:                     
            if (int(face["Confidence"])) < 80:
                face_not_identified_count = face_not_identified_count + 1
                continue

            face_id = str(uuid.uuid4())
            logger.info('## FaceId: ' + face_id)
            xray_recorder.begin_subsegment('## FaceId: ' + face_id)
            
            if str(face["Gender"]["Value"]).lower() == "male":
                fdata["first_name"] = random.choice(male_names)
            else:
                fdata["first_name"] = random.choice(female_names)
            
            fdata["sentiment"] = sentiment
                
            fdata["last_name"] = random.choice(surnames)
            
            fdata["image_url"] = event_data["image_url"]
            fdata["full_text"] = event_data["full_text"]
            fdata["tweet_id"] = event_data["tweet_id"]
            fdata["gender"] = face["Gender"]
            fdata["face_id"] = face_id
            fdata["emotions"] = face["Emotions"]            
            fdata["agerange"] = face["AgeRange"]

            # calculate the bounding boxes the detected face 
            r = requests.get(event_data["image_url"], allow_redirects=True)
            stream = BytesIO(r.content)
            image = Image.open(stream)
            imgWidth, imgHeight = image.size 
            box = face["BoundingBox"]
            left = imgWidth * box['Left']
            top = imgHeight * box['Top']
            width = imgWidth * box['Width']
            height = imgHeight * box['Height']

            fdata["bbox_left"] = left
            fdata["bbox_top"] = top
            fdata["bbox_width"] = width
            fdata["bbox_height"] = height 
            fdata["imgWidth"] = imgWidth 
            fdata["imgHeight"] = imgHeight
            fdata["updated_at"] = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S")

            faces_count = faces_count + 1
            faces.append(face_id)

            if imgWidth < 500:
                low_res_count = low_res_count + 1
                # logger.warning("Image width not greater than 500px. Not processing.")
                continue

            if len(event_data) > 2:
                file_name = face_id + '.json'
                key = "data/json-records/" + file_name  
                logger.info(fdata)
                s3.put_object(
                    ACL='private',
                    Body=json.dumps(fdata),
                    Bucket=BUCKET_NAME,          
                    Key=key
                )        
  
                response = firehose.put_record(
                    DeliveryStreamName=FireHoseName,
                    Record={
                        'Data': json.dumps(fdata)
                    }
                )  
                        
                xray_recorder.end_subsegment()
        
        if (len(identified_faces) > 0):
            metrics.set_namespace('TwitterRekognition')
            metrics.put_metric("FacesProcessed", faces_count, "Count")
            metrics.set_property("RequestId", context.aws_request_id)            
            metrics.set_property(
                "payload", { "processed": faces_count, "low_res": low_res_count, "face_not_identified_count": face_not_identified_count }
            )

        return { 'result': 'Succeed', 'count': str(faces_count) }

    except Exception as e:
        logger.error(str(e))
        return {'result': 'Fail', 'msg': str(e) }
