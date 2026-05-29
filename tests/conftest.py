# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""
Shared test configuration and fixtures.
Disable X-Ray tracing for test environment.
"""
import os

# Disable X-Ray SDK tracing to avoid context/credential errors in tests
os.environ['AWS_XRAY_SDK_ENABLED'] = 'false'
os.environ['AWS_DEFAULT_REGION'] = 'us-east-1'
os.environ['AWS_ACCESS_KEY_ID'] = 'testing'
os.environ['AWS_SECRET_ACCESS_KEY'] = 'testing'
os.environ['AWS_SECURITY_TOKEN'] = 'testing'
os.environ['AWS_SESSION_TOKEN'] = 'testing'
