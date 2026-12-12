"""
#############################################################################
### Limiter element file
###
### @file limiter.py
### @Sebastian Russo
### @date: 2025
#############################################################################

This module contains the element to limit the number of requests per minute to
the endpoints in the server
"""

import hashlib
import secrets

#Third party libraries
from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address

#Shared rate limiter instance
_key = secrets.token_bytes(32)


def _counter_key(request: Request) -> str:
    # Only a short-lived process-local counter key reaches the limiter.
    return hashlib.blake2b(get_remote_address(request).encode(), key=_key, digest_size=16).hexdigest()


limiter = Limiter(key_func=_counter_key)
