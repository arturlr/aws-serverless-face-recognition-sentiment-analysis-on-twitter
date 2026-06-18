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
BEDROCK_MODEL_ID = os.getenv('BEDROCK_MODEL_ID', 'amazon.nova-lite-v1:0')

logger = logging.getLogger()
logger.setLevel(logging.INFO)

s3 = boto3.client('s3')
bedrock_runtime = boto3.client('bedrock-runtime')
firehose = boto3.client('firehose')

male_names = ["Michael","Patrick","Stefan","Daniel","Thomas","Christoph","Dominik","Lukas","Philip","Florian","Manuel","Andreas","Alexander","Markus","Martin","Matthias","Christian","Mario","Bernhard","Johannes","Maximilian","Benjamin","Raphael","Peter","Christopher","René","Simon","Marco","Fabian","Julian","Marcel","Georg","Jakob","Tobias","Clemens","Robert","Oliver","Paul","Jürgen","Wolfgang","Felix","Josef","Hannes","Roman","Gerald","Sascha","Franz","Klaus","Pascal","Roland","Richard","Gregor","Harald","Gerhard","Armin","Gabriel","Marc","Alex","Alexis","Antonio","Austin","Beau","Beckett","Bentley","Brayden","Bryce","Caden","Caleb","Camden","Cameron","Carter","Casey","Cash","Charles","Charlie","Chase","Clark","Cohen","Connor","Cooper","David","Dawson","Declan","Dominic","Drake","Drew","Dylan","Edward","Eli","Elijah","Elliot","Emerson","Emmett","Ethan","Evan","Ezra","Felix","Gage","Gavin","Gus","Harrison","Hayden","Henry","Hudson","Hunter","Isaac","Jace","Jack","Jackson","Jacob","James","Jase","Jayden","John","Jonah","Joseph","Kai","Kaiden","Kingston","Levi","Liam","Logan","Lucas","Luke","Marcus","Mason","Matthew","Morgan","Nate","Nathan","Noah","Nolan","Oliver","Owen","Parker","Raphaël","Riley","Ryan","Samuel","Sebastian","Seth","Simon","Tanner","Taylor","Theo","Tristan","Turner","Ty","William","Wyatt"]
female_names = ["Julia","Lisa","Stefanie","Katharina","Melanie","Christina","Sabrina","Sarah","Anna","Sandra","Katrin","Carina","Bianca","Nicole","Jasmin","Kerstin","Tanja","Jennifer","Verena","Daniela","Theresa","Viktoria","Elisabeth","Nadine","Nina","Tamara","Madalena","Claudia","Jacquelina","Machaela","Martina","Denise","Barbara","Bettina","Alexandra","Cornelia","Maria","Vanessa","Andrea","Johanna","Eva","Natalie","Sabine","Isabella","Anja","Simone","Janine","Marlene","Patricia","Petra","Laura","Yvonne","Manuela","Karin","Birgit","Caroline","Tine","Carmen","Abigail","Adalyn","Aleah","Alexa","Alexis","Alice","Alyson","Amelia","Amy","Anabelle","Anna","Annie","Aria","Aubree","Ava","Ayla","Brielle","Brooke","Brooklyn","Callie","Camille","Casey","Charlie","Charlotte","Chloe","Claire","Danica","Elizabeth","Ella","Ellie","Elly","Emersyn","Emily","Emma","Evelyn","Felicity","Fiona","Florence","Georgia","Hailey","Haley","Isla","Jessica","Jordyn","Juliette","Kate","Katherine","Kayla","Keira","Kinsley","Kyleigh","Lauren","Layla","Lea","Leah","Lexi","Lily","Lydia","Lylah","Léa","Macie","Mackenzie","Madelyn","Madison","Maggie","Marley","Mary","Maya","Meredith","Mila","Molly","Mya","Olivia","Paige","Paisley","Peyton","Piper","Quinn","Rebekah","Rosalie","Ruby","Sadie","Samantha","Savannah","Scarlett","Selena","Serena","Sofia","Sophia","Sophie","Stella","Summer","Taylor","Tessa","Victoria","Violet","Zoey","Zoé"]
surnames = ["Silva","Lopez","Rodrigues","Jones","Martinez","Hernandez","Abbot","Ross","Pitt","Foster","Gruber","Huber","Bauer","Wagner","Müller","Pichler","Steiner","Moser","Mayer","Hofer","Leitner","Berger","Fuchs","Eder","Fischer","Schmid","Winkler","Weber","Schwarz","Maier","Schneider","Reiter","Mayr","Schmidt","Wimmer","Egger","Brunner","Lang","Baumgartner","Auer","Binder","Lechner","Wolf","Novak","Wallner","Aigner","Ebner","Koller","Lehner","Haas","Schuster","Anderson","Bergeron","Bouchard","Boucher","Butler","Santiago","Cruz","Brown","Bélanger","Campbell","Chan","Clark","Cote","Fortin","Gagnon","Gagné","Gauthier","Chu","Yong","Girard","Johnson","Jones","Lam","Lavoie","Lavoie","Leblanc","Lee","Li","Lévesque","Martin","Morin","Ortega","Ouellet","Paquette","Patel","Pelletier","Roy","Simard","Smith","Taylor","Thompson","Tremblay","White","Williams","Wilson","Wong"]

def GetSentimentWithBedrock(tweet_text):
    """
    Uses Amazon Bedrock with Amazon Nova to detect both language and sentiment
    in a single API call, replacing the previous Comprehend-based approach.
    Returns a tuple of (sentiment, language_code).
    """
    sentiment = "NEUTRAL"
    language = "en"
    
    try:
        if len(tweet_text) < 10:
            return sentiment, language

        prompt = (
            "Analyze the following text and provide:\n"
            "1. The dominant language as an ISO 639-1 two-letter code (e.g., 'en', 'es', 'fr')\n"
            "2. The overall sentiment as exactly one of: POSITIVE, NEGATIVE, NEUTRAL, MIXED\n\n"
            f"Text: \"{tweet_text}\"\n\n"
            "Respond ONLY in this exact JSON format with no additional text:\n"
            "{\"language\": \"<language_code>\", \"sentiment\": \"<SENTIMENT>\"}"
        )

        body = json.dumps({
            "messages": [
                {
                    "role": "user",
                    "content": [{"text": prompt}]
                }
            ],
            "inferenceConfig": {
                "maxTokens": 100,
                "temperature": 0.0
            }
        })

        response = bedrock_runtime.invoke_model(
            modelId=BEDROCK_MODEL_ID,
            contentType="application/json",
            accept="application/json",
            body=body
        )

        response_body = json.loads(response['body'].read())
        result_text = response_body['output']['message']['content'][0]['text']
        
        # Parse the JSON response from Nova
        # Handle cases where the model might wrap in markdown code blocks
        result_text = result_text.strip()
        if result_text.startswith("```"):
            result_text = result_text.split("\n", 1)[1] if "\n" in result_text else result_text[3:]
            result_text = result_text.rsplit("```", 1)[0]
        
        result = json.loads(result_text.strip())
        
        language = result.get("language", "en")
        raw_sentiment = result.get("sentiment", "NEUTRAL").upper()
        
        # Validate sentiment value
        valid_sentiments = ["POSITIVE", "NEGATIVE", "NEUTRAL", "MIXED"]
        if raw_sentiment in valid_sentiments:
            sentiment = raw_sentiment
        else:
            sentiment = "NEUTRAL"
            
        return sentiment, language

    except Exception as e:
        logger.error('Bedrock sentiment analysis error: ' + str(e))
        return sentiment, language
    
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
        xray_recorder.begin_subsegment('## Bedrock Sentiment Analysis')
        sentiment, language = GetSentimentWithBedrock(event_data["full_text"])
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