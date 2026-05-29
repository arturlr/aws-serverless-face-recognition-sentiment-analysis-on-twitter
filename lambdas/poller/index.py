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
BEARER_TOKEN_PARAM_NAME = '/{}/bearer_token'.format(SSM_PARAMETER_PREFIX)


def handler(event, context):
    """Poll for tweets and forward batches to the parser Lambda."""
    for batch in _search_batches():
        LAMBDA.invoke(
            FunctionName=TWEET_PROCESSOR_FUNCTION_NAME,
            InvocationType='Event',
            Payload=json.dumps(batch)
        )


def _search_batches():
    since_id = last_id()

    while True:
        result = search(SEARCH_TEXT, since_id)
        tweets = result['tweets']
        if not tweets:
            break

        size = len(tweets)
        for i in range(0, size, BATCH_SIZE):
            yield tweets[i:min(i + BATCH_SIZE, size)]

        newest_id = result.get('newest_id')
        if newest_id:
            since_id = newest_id
            update(since_id)

        next_token = result.get('next_token')
        if not next_token:
            break

        # Continue fetching additional pages within this poll
        while next_token:
            result = search(SEARCH_TEXT, since_id, next_token=next_token)
            tweets = result['tweets']
            if not tweets:
                break

            size = len(tweets)
            for i in range(0, size, BATCH_SIZE):
                yield tweets[i:min(i + BATCH_SIZE, size)]

            newest_id = result.get('newest_id')
            if newest_id:
                since_id = newest_id
                update(since_id)

            next_token = result.get('next_token')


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


def search(search_text, since_id=None, next_token=None):
    """Search for recent tweets using X API v2 and return v1.1-compatible format."""
    kwargs = {
        'query': search_text,
        'max_results': 100,
        'expansions': ['attachments.media_keys'],
        'media_fields': ['url', 'type', 'media_key'],
        'tweet_fields': ['id', 'text', 'attachments'],
    }
    if since_id:
        kwargs['since_id'] = since_id
    if next_token:
        kwargs['next_token'] = next_token

    try:
        response = TWITTER.search_recent_tweets(**kwargs)
    except tweepy.TooManyRequests:
        print("WARN: X API rate limit reached. Skipping this poll; will retry on next scheduled invocation.")
        return {'tweets': [], 'newest_id': None, 'next_token': None}
    except tweepy.TwitterServerError as e:
        print("WARN: X API server error ({}). Skipping this poll; will retry on next scheduled invocation.".format(e))
        return {'tweets': [], 'newest_id': None, 'next_token': None}

    tweets = []
    if response.data is None:
        return {'tweets': tweets, 'newest_id': None, 'next_token': None}

    # Build media lookup from includes
    media_lookup = {}
    if response.includes and 'media' in response.includes:
        for media_obj in response.includes['media']:
            media_lookup[media_obj.media_key] = media_obj

    # Transform each tweet into v1.1-compatible format for the parser
    for tweet in response.data:
        media_items = []
        if hasattr(tweet, 'attachments') and tweet.attachments:
            media_keys = tweet.attachments.get('media_keys', [])
            for media_key in media_keys:
                media_obj = media_lookup.get(media_key)
                if media_obj and media_obj.type == "photo" and media_obj.url is not None:
                    media_items.append({
                        "media_url_https": media_obj.url,
                        "type": media_obj.type,
                        "id_str": str(tweet.id) + "_" + media_obj.media_key
                    })

        tweet_obj = {
            "full_text": tweet.text,
            "extended_entities": {
                "media": media_items
            }
        }
        tweets.append(tweet_obj)

    newest_id = None
    meta_next_token = None
    if response.meta:
        newest_id = response.meta.get('newest_id')
        meta_next_token = response.meta.get('next_token')

    return {'tweets': tweets, 'newest_id': newest_id, 'next_token': meta_next_token}


def _create_twitter_api():
    """Create a tweepy Client using Bearer Token from SSM Parameter Store."""
    result = SSM.get_parameters(
        Names=[BEARER_TOKEN_PARAM_NAME],
        WithDecryption=True
    )

    if result['InvalidParameters']:
        raise RuntimeError(
            'Could not find expected SSM parameter containing Bearer Token: {}'.format(
                BEARER_TOKEN_PARAM_NAME))

    param_lookup = {param['Name']: param['Value'] for param in result['Parameters']}
    bearer_token = param_lookup[BEARER_TOKEN_PARAM_NAME]

    return tweepy.Client(bearer_token=bearer_token)


TWITTER = _create_twitter_api()
