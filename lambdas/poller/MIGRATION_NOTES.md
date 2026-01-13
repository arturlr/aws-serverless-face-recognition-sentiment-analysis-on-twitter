# Twitter API Migration: python-twitter to tweepy (X API v2)

## Overview
This document describes the migration of the Lambda poller function from the deprecated `python-twitter` library (Twitter API v1.1) to the `tweepy` library with X API v2 support.

## Changes Made

### 1. Dependencies (requirements.txt)
**Before:**
```
python-twitter
requests
boto3
```

**After:**
```
tweepy
requests
boto3
```

### 2. Import Statement (index.py)
**Before:**
```python
import twitter
```

**After:**
```python
import tweepy
```

### 3. Authentication (_create_twitter_api function)
**Before:**
```python
return twitter.Api(
    consumer_key=param_lookup[CONSUMER_KEY_PARAM_NAME],
    consumer_secret=param_lookup[CONSUMER_SECRET_PARAM_NAME],
    access_token_key=param_lookup[ACCESS_TOKEN_PARAM_NAME],
    access_token_secret=param_lookup[ACCESS_TOKEN_SECRET_PARAM_NAME],
    tweet_mode='extended'
)
```

**After:**
```python
return tweepy.Client(
    consumer_key=param_lookup[CONSUMER_KEY_PARAM_NAME],
    consumer_secret=param_lookup[CONSUMER_SECRET_PARAM_NAME],
    access_token=param_lookup[ACCESS_TOKEN_PARAM_NAME],
    access_token_secret=param_lookup[ACCESS_TOKEN_SECRET_PARAM_NAME]
)
```

**Key Changes:**
- Changed from `twitter.Api` to `tweepy.Client` for X API v2 support
- OAuth 1.0a User Context authentication is maintained (consumer_key, consumer_secret, access_token, access_token_secret)
- Parameter name changed from `access_token_key` to `access_token` (tweepy naming convention)
- Removed `tweet_mode='extended'` (not needed in v2; text is always full length)

### 4. Search Function
**Before:**
```python
def search(search_text, since_id=None):
    """Search for tweets matching the given search text."""
    return TWITTER.GetSearch(term=search_text, count=100, return_json=True, since_id=since_id)
```

**After:**
```python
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
```

**Key Changes:**
- Changed from `GetSearch()` to `search_recent_tweets()` (X API v2 method)
- Parameter name: `term` → `query`
- Parameter name: `count` → `max_results`
- Added expansions and fields to retrieve media information
- Added error handling for tweepy exceptions
- Added response transformation to maintain backward compatibility

### 5. Response Transformation (New Function)
Added `_transform_v2_to_v1_format()` function to convert X API v2 response structure to match the v1.1 format expected by downstream Lambda functions.

**X API v2 Response Structure:**
```python
{
    "data": [
        {
            "id": "1234567890",
            "text": "Tweet text",
            "attachments": {"media_keys": ["3_1234567890"]},
            "created_at": "2024-01-01T12:00:00.000Z"
        }
    ],
    "includes": {
        "media": [
            {
                "media_key": "3_1234567890",
                "type": "photo",
                "url": "https://pbs.twimg.com/media/example.jpg"
            }
        ]
    },
    "meta": {
        "result_count": 1,
        "newest_id": "1234567890",
        "oldest_id": "1234567890"
    }
}
```

**v1.1 Format (Backward Compatible):**
```python
{
    "statuses": [
        {
            "id": 1234567890,
            "id_str": "1234567890",
            "full_text": "Tweet text",
            "created_at": "Mon Jan 01 12:00:00 +0000 2024",
            "extended_entities": {
                "media": [
                    {
                        "id_str": "1234567890",
                        "type": "photo",
                        "media_url_https": "https://pbs.twimg.com/media/example.jpg"
                    }
                ]
            }
        }
    ],
    "search_metadata": {
        "count": 1,
        "max_id": "1234567890",
        "since_id": "1234567890"
    }
}
```

## Authentication Parameters (No Changes Required)

The SSM parameter names remain unchanged:
- `/{SSM_PARAMETER_PREFIX}/consumer_key`
- `/{SSM_PARAMETER_PREFIX}/consumer_secret`
- `/{SSM_PARAMETER_PREFIX}/access_token`
- `/{SSM_PARAMETER_PREFIX}/access_token_secret`

OAuth 1.0a User Context authentication is fully supported by X API v2.

## Preserved Functionality

All existing functionality is preserved:
- ✓ Search by term/query
- ✓ Limit results to 100 tweets per request
- ✓ Use `since_id` for pagination
- ✓ Return tweets in JSON format
- ✓ Process media attachments (photos)
- ✓ Batch processing of tweets
- ✓ Checkpoint management for incremental searches
- ✓ Error handling and logging

## Backward Compatibility

The transformation function ensures that downstream Lambda functions (parser, etc.) receive data in the expected format:
- `statuses` array with tweet objects
- `extended_entities` with `media` array
- `full_text` field for tweet content
- `id_str` for tweet and media identification
- `media_url_https` for photo URLs
- `search_metadata` with `max_id` for pagination

## Testing

A test script (`test_migration.py`) is provided to verify the transformation logic:
- Tests empty responses
- Tests tweets with photo media
- Tests tweets without media
- Tests search metadata

Run tests:
```bash
cd lambdas/poller
python3 test_migration.py
```

## Deployment Notes

1. **Deploy Lambda Layer or Update Function:**
   - The `tweepy` library needs to be installed in the Lambda environment
   - Update Lambda deployment to include tweepy in dependencies

2. **No Configuration Changes:**
   - SSM parameters remain unchanged
   - Environment variables remain unchanged
   - IAM permissions remain unchanged

3. **API Rate Limits:**
   - X API v2 Free tier: 50 requests per 15 minutes for search_recent_tweets
   - Essential tier: 500 requests per 15 minutes
   - Consider implementing rate limit handling if needed

4. **Data Retention:**
   - search_recent_tweets only searches tweets from the last 7 days
   - This is consistent with v1.1 standard search API behavior

## X API v2 Advantages

1. **Modern API:** X API v2 is the current, actively maintained API
2. **Better Structure:** More consistent and normalized data structure
3. **Expansions:** Flexible field selection reduces data transfer
4. **OAuth 1.0a Support:** Maintains existing authentication method
5. **Future-Proof:** Prepares for v1.1 API deprecation

## Troubleshooting

### Common Issues:

1. **401 Unauthorized:**
   - Verify SSM parameters contain valid credentials
   - Ensure Twitter app has appropriate permissions
   - Regenerate credentials if needed

2. **429 Rate Limit:**
   - Implement exponential backoff
   - Consider upgrading to Essential tier
   - Adjust polling frequency

3. **No Results:**
   - search_recent_tweets only returns tweets from last 7 days
   - Verify search query syntax matches X API v2 requirements
   - Check if `since_id` is within valid date range

4. **Missing Media:**
   - Ensure expansions include 'attachments.media_keys'
   - Verify media_fields includes required fields
   - Check if tweet actually contains photo media (not video/gif)

## References

- [Tweepy Documentation](https://docs.tweepy.org/)
- [X API v2 Documentation](https://developer.x.com/en/docs/x-api)
- [X API v2 Search Tweets](https://developer.x.com/en/docs/x-api/tweets/search/api-reference/get-tweets-search-recent)
- [X API Migration Guide](https://developer.x.com/en/docs/x-api/tweets/search/migrate)
