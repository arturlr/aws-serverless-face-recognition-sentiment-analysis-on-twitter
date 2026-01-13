#!/usr/bin/env python3
"""
Test script to verify the migration from python-twitter to tweepy.
This simulates the key functionality without requiring actual AWS credentials.
"""

import json
from datetime import datetime


def test_transform_v2_to_v1_format():
    """Test the transformation function with mock data."""
    
    # Mock X API v2 response structure
    class MockMedia:
        def __init__(self, media_key, media_type, url):
            self.media_key = media_key
            self.type = media_type
            self.url = url
            self.preview_image_url = None
    
    class MockTweet:
        def __init__(self, tweet_id, text, has_media=False, media_keys=None):
            self.id = tweet_id
            self.text = text
            self.created_at = datetime.utcnow()
            if has_media and media_keys:
                self.attachments = {'media_keys': media_keys}
    
    class MockResponse:
        def __init__(self, tweets, media_list):
            self.data = tweets
            self.includes = {'media': media_list} if media_list else None
            self.meta = {
                'result_count': len(tweets),
                'newest_id': tweets[0].id if tweets else None,
                'oldest_id': tweets[-1].id if tweets else None
            }
    
    # Test case 1: Empty response
    print("Test 1: Empty response")
    empty_response = MockResponse([], [])
    result = _transform_v2_to_v1_format(empty_response)
    assert result['statuses'] == []
    assert result['search_metadata'] == {}
    print("✓ Empty response handled correctly")
    
    # Test case 2: Tweet with photo media
    print("\nTest 2: Tweet with photo media")
    media_key = "1234567890_photo"
    tweet_with_media = MockTweet(
        tweet_id=1234567890,
        text="Check out this photo!",
        has_media=True,
        media_keys=[media_key]
    )
    media = MockMedia(media_key, "photo", "https://pbs.twimg.com/media/example.jpg")
    response_with_media = MockResponse([tweet_with_media], [media])
    
    result = _transform_v2_to_v1_format(response_with_media)
    
    assert len(result['statuses']) == 1
    assert result['statuses'][0]['id_str'] == '1234567890'
    assert result['statuses'][0]['full_text'] == "Check out this photo!"
    assert 'extended_entities' in result['statuses'][0]
    assert len(result['statuses'][0]['extended_entities']['media']) == 1
    assert result['statuses'][0]['extended_entities']['media'][0]['type'] == 'photo'
    assert result['statuses'][0]['extended_entities']['media'][0]['media_url_https'] == "https://pbs.twimg.com/media/example.jpg"
    print("✓ Tweet with photo media handled correctly")
    
    # Test case 3: Tweet without media
    print("\nTest 3: Tweet without media")
    tweet_without_media = MockTweet(
        tweet_id=9876543210,
        text="Just a text tweet"
    )
    response_without_media = MockResponse([tweet_without_media], [])
    
    result = _transform_v2_to_v1_format(response_without_media)
    
    assert len(result['statuses']) == 1
    assert result['statuses'][0]['id_str'] == '9876543210'
    assert result['statuses'][0]['full_text'] == "Just a text tweet"
    assert 'extended_entities' not in result['statuses'][0]
    print("✓ Tweet without media handled correctly")
    
    # Test case 4: Search metadata
    print("\nTest 4: Search metadata")
    assert result['search_metadata']['count'] == 1
    assert result['search_metadata']['max_id'] == 9876543210
    assert result['search_metadata']['since_id'] == 9876543210
    print("✓ Search metadata handled correctly")
    
    print("\n" + "="*50)
    print("All tests passed! ✓")
    print("="*50)


def _transform_v2_to_v1_format(response):
    """
    Transform X API v2 response format to match Twitter API v1.1 format.
    (Copied from index.py for testing)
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
                        'id_str': str(tweet.id),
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
        
        if 'newest_id' in response.meta:
            v1_format['search_metadata']['max_id'] = response.meta['newest_id']
    
    return v1_format


if __name__ == '__main__':
    print("Testing tweepy migration...")
    print("="*50)
    test_transform_v2_to_v1_format()
