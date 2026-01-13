# Poller Lambda Function

## Overview

The Poller Lambda function searches for tweets using the X API v2 (formerly Twitter API) and forwards them in batches to the Tweet Processor function for further analysis.

## Recent Migration (X API v2)

This function has been migrated from the deprecated `python-twitter` library (Twitter API v1.1) to the `tweepy` library with X API v2 support.

**Migration Date:** January 2025  
**Migration Status:** ✓ Complete and tested

For detailed migration information, see [MIGRATION_NOTES.md](./MIGRATION_NOTES.md)

## Files

- **`index.py`** - Main Lambda handler function
- **`requirements.txt`** - Python dependencies
- **`MIGRATION_NOTES.md`** - Detailed migration documentation
- **`test_migration.py`** - Unit tests for response transformation
- **`verify_integration.py`** - Integration verification tests

## Functionality

1. **Search Tweets:** Uses X API v2 to search for tweets matching a search term
2. **Pagination:** Maintains checkpoints in DynamoDB for incremental searches
3. **Batch Processing:** Groups tweets into batches and invokes processor function
4. **Media Filtering:** Focuses on tweets with photo attachments
5. **Backward Compatibility:** Transforms X API v2 responses to v1.1 format

## Dependencies

```
tweepy      # X API v2 client library
requests    # HTTP library (used by tweepy)
boto3       # AWS SDK for Python
```

## Environment Variables

- `SEARCH_TEXT` - Search query for tweets (e.g., "selfie")
- `TWEET_PROCESSOR_FUNCTION_NAME` - ARN of downstream Lambda function
- `BATCH_SIZE` - Number of tweets per batch
- `SEARCH_CHECKPOINT_TABLE_NAME` - DynamoDB table for pagination checkpoints
- `SSM_PARAMETER_PREFIX` - Prefix for SSM parameters (e.g., "twitter-event-source")

## SSM Parameters

OAuth 1.0a User Context credentials stored in AWS Systems Manager Parameter Store:

```
/{SSM_PARAMETER_PREFIX}/consumer_key
/{SSM_PARAMETER_PREFIX}/consumer_secret
/{SSM_PARAMETER_PREFIX}/access_token
/{SSM_PARAMETER_PREFIX}/access_token_secret
```

## Key Functions

### `handler(event, context)`
Main Lambda handler that orchestrates the search and batch processing workflow.

### `search(search_text, since_id=None)`
Searches for tweets using X API v2 `search_recent_tweets` endpoint.

**Parameters:**
- `search_text` - Query string
- `since_id` - Optional tweet ID for pagination

**Returns:** Dict with `statuses` and `search_metadata` (v1.1 format)

### `_transform_v2_to_v1_format(response)`
Transforms X API v2 response structure to match Twitter API v1.1 format for backward compatibility.

**Input:** tweepy.Response object from search_recent_tweets  
**Output:** Dict with v1.1-compatible structure

### `_create_twitter_api()`
Initializes tweepy.Client with OAuth 1.0a credentials from SSM Parameter Store.

## Response Format

The function maintains backward compatibility by transforming X API v2 responses to the v1.1 format expected by downstream functions:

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
                        "media_url_https": "https://..."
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

## Testing

### Unit Tests
```bash
python3 test_migration.py
```

Tests the response transformation logic with various scenarios.

### Integration Verification
```bash
python3 verify_integration.py
```

Verifies backward compatibility with downstream Lambda functions.

## X API v2 Considerations

### Rate Limits
- **Free tier:** 50 requests per 15 minutes
- **Essential tier:** 500 requests per 15 minutes

### Data Retention
- `search_recent_tweets` returns tweets from the last 7 days only
- Consistent with v1.1 standard search API behavior

### Required Fields
The function requests specific expansions and fields to retrieve media information:
- Expansions: `attachments.media_keys`, `author_id`
- Tweet fields: `created_at`, `text`, `entities`, `attachments`
- Media fields: `media_key`, `type`, `url`, `preview_image_url`

## Deployment

1. **Package dependencies:**
   ```bash
   pip install -r requirements.txt -t .
   ```

2. **Deploy with SAM/CloudFormation:**
   ```bash
   sam build
   sam deploy
   ```

3. **Verify SSM parameters are set:**
   ```bash
   aws ssm get-parameters --names \
     /{SSM_PARAMETER_PREFIX}/consumer_key \
     /{SSM_PARAMETER_PREFIX}/consumer_secret \
     /{SSM_PARAMETER_PREFIX}/access_token \
     /{SSM_PARAMETER_PREFIX}/access_token_secret \
     --with-decryption
   ```

## Troubleshooting

### 401 Unauthorized
- Verify SSM parameters contain valid X API credentials
- Ensure Twitter app has read permissions
- Regenerate credentials if needed

### 429 Rate Limit Exceeded
- Implement exponential backoff (not currently implemented)
- Consider upgrading to Essential tier
- Adjust polling frequency

### No Results Returned
- Verify search query matches X API v2 syntax
- Ensure `since_id` is within last 7 days
- Check CloudWatch logs for API errors

### Media Not Processing
- Verify tweet contains photo attachments (not video/GIF)
- Check expansions and fields are correctly specified
- Review transformation logic in `_transform_v2_to_v1_format()`

## References

- [Tweepy Documentation](https://docs.tweepy.org/)
- [X API v2 Documentation](https://developer.x.com/en/docs/x-api)
- [X API v2 Search Tweets](https://developer.x.com/en/docs/x-api/tweets/search/api-reference/get-tweets-search-recent)
- [Migration Guide](./MIGRATION_NOTES.md)
