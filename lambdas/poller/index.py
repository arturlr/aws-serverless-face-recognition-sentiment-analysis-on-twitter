import json
import os
import sys

import boto3
import tweepy

from boto3.dynamodb.conditions import Attr, Or
from botocore.exceptions import ClientError

LAMBDA = boto3.client('lambda')
SSM = boto3.client('ssm')
DDB = boto3.resource('dynamodb')
TABLE = DDB.Table(os.getenv('SEARCH_CHECKPOINT_TABLE_NAME'))
RECORD_KEY = 'checkpoint'

SEARCH_TEXT = os.getenv('SEARCH_TEXT')
TWEET_PROCESSOR_FUNCTION_NAME = os.getenv('TWEET_PROCESSOR_FUNCTION_NAME')
BATCH_SIZE = int(os.getenv('BATCH_SIZE'))

SSM_PARAMETER_PREFIX = os.getenv("SSM_PARAMETER_PREFIX")
CONSUMER_KEY_PARAM_NAME = '/{}/consumer_key'.format(SSM_PARAMETER_PREFIX)
CONSUMER_SECRET_PARAM_NAME = '/{}/consumer_secret'.format(SSM_PARAMETER_PREFIX)
ACCESS_TOKEN_PARAM_NAME = '/{}/access_token'.format(SSM_PARAMETER_PREFIX)
ACCESS_TOKEN_SECRET_PARAM_NAME = '/{}/access_token_secret'.format(SSM_PARAMETER_PREFIX)

def handler(event, context):
    """Forward SQS messages to Kinesis Firehose Delivery Stream."""
    for batch in _search_batches():
        LAMBDA.invoke(
            FunctionName=TWEET_PROCESSOR_FUNCTION_NAME,
            InvocationType='Event',
            Payload=json.dumps(batch)
        )

def _search_batches():
    since_id = last_id()

    tweets = []
    while True:
        result = search(SEARCH_TEXT, since_id)
        if not result['statuses']:
            # no more results
            break

        tweets = result['statuses']
        size = len(tweets)
        for i in range(0, size, BATCH_SIZE):
            yield tweets[i:min(i + BATCH_SIZE, size)]
        since_id = result['search_metadata']['max_id']
        update(since_id)

def last_id():
    """Return last checkpoint tweet id."""
    result = TABLE.get_item(
        Key={'id': RECORD_KEY}
    )
    if 'Item' in result:
        return result['Item']['since_id']
    return None


def update(since_id):
    """Update checkpoint to given tweet id."""
    try:
        TABLE.put_item(
            Item={
                'id': RECORD_KEY,
                'since_id': since_id
            },
            ConditionExpression=Or(
                Attr('id').not_exists(),
                Attr('since_id').lt(since_id)
            )
        )
    except ClientError as e:
        if e.response['Error']['Code'] != 'ConditionalCheckFailedException':
            raise


def search(search_text, since_id=None):
    """Search for tweets matching the given search text using X API v2."""
    try:
        # Use search_recent_tweets from X API v2
        # Request necessary expansions and fields to get media information
        response = TWITTER.search_recent_tweets(
            query=search_text,
            max_results=100,
            since_id=since_id,
            expansions=['attachments.media_keys', 'author_id'],
            tweet_fields=['created_at', 'text', 'entities', 'attachments'],
            media_fields=['media_key', 'type', 'url', 'preview_image_url']
        )
        
        # Transform X API v2 response to match v1.1 format for backward compatibility
        return _transform_v2_to_v1_format(response)
    except tweepy.TweepyException as e:
        # Log error and return empty result
        print(f"Error searching tweets: {e}")
        return {'statuses': [], 'search_metadata': {}}


def _transform_v2_to_v1_format(response):
    """
    Transform X API v2 response format to match Twitter API v1.1 format
    expected by downstream Lambda functions.
    
    X API v2 returns:
    - data: list of tweet objects
    - includes: additional data (media, users, etc.)
    - meta: metadata (newest_id, oldest_id, result_count, next_token)
    
    v1.1 format expected:
    - statuses: list of tweet objects with nested entities and media
    - search_metadata: metadata including max_id
    """
    v1_format = {
        'statuses': [],
        'search_metadata': {}
    }
    
    # Handle empty response
    if not response.data:
        return v1_format
    
    # Build media lookup dictionary from includes
    media_lookup = {}
    if response.includes and 'media' in response.includes:
        for media in response.includes['media']:
            media_lookup[media.media_key] = media
    
    # Process each tweet
    for tweet in response.data:
        v1_tweet = {
            'id': tweet.id,
            'id_str': str(tweet.id),
            'full_text': tweet.text,
            'created_at': tweet.created_at.strftime('%a %b %d %H:%M:%S +0000 %Y') if hasattr(tweet, 'created_at') and tweet.created_at else '',
        }
        
        # Add media information if available
        if hasattr(tweet, 'attachments') and tweet.attachments and 'media_keys' in tweet.attachments:
            extended_entities = {'media': []}
            
            for media_key in tweet.attachments['media_keys']:
                if media_key in media_lookup:
                    media = media_lookup[media_key]
                    media_item = {
                        'id_str': str(tweet.id),  # Use tweet ID as media ID for compatibility
                        'type': media.type,
                        'media_url_https': media.url if media.type == 'photo' else (media.preview_image_url or '')
                    }
                    extended_entities['media'].append(media_item)
            
            if extended_entities['media']:
                v1_tweet['extended_entities'] = extended_entities
        
        v1_format['statuses'].append(v1_tweet)
    
    # Add search metadata
    if response.meta:
        v1_format['search_metadata'] = {
            'count': response.meta.get('result_count', 0),
            'max_id': response.meta.get('newest_id'),
            'since_id': response.meta.get('oldest_id')
        }
        
        # Use newest_id as max_id for pagination
        if 'newest_id' in response.meta:
            v1_format['search_metadata']['max_id'] = response.meta['newest_id']
    
    return v1_format


def _create_twitter_api():
    parameter_names = [
            CONSUMER_KEY_PARAM_NAME,
            CONSUMER_SECRET_PARAM_NAME,
            ACCESS_TOKEN_PARAM_NAME,
            ACCESS_TOKEN_SECRET_PARAM_NAME
    ]
    result = SSM.get_parameters(
        Names=parameter_names,
        WithDecryption=True
    )

    if result['InvalidParameters']:
        raise RuntimeError(
            'Could not find expected SSM parameters containing Twitter API keys: {}'.format(parameter_names))

    param_lookup = {param['Name']: param['Value'] for param in result['Parameters']}

    return tweepy.Client(
        consumer_key=param_lookup[CONSUMER_KEY_PARAM_NAME],
        consumer_secret=param_lookup[CONSUMER_SECRET_PARAM_NAME],
        access_token=param_lookup[ACCESS_TOKEN_PARAM_NAME],
        access_token_secret=param_lookup[ACCESS_TOKEN_SECRET_PARAM_NAME]
    )


TWITTER = _create_twitter_api()

