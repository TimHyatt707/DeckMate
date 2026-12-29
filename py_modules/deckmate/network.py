import ssl
from functools import lru_cache

import certifi


@lru_cache(maxsize=1)
def tls_context():
    """Include the certificate bundle that Decky supplies to its own downloader."""
    context = ssl.create_default_context()
    context.load_verify_locations(cafile=certifi.where())
    return context
