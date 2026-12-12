import json
from decimal import Decimal
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def download(url, params=None, headers=None, limit=2_000_000):
    if params:
        url += "?" + urlencode(params)
    request = Request(url)
    for name, value in (headers or {}).items():
        request.add_unredirected_header(name, value)
    with urlopen(request, timeout=8) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Market provider response exceeded the size limit.")
    return data


def json_data(url, params, headers=None):
    return json.loads(download(url, params, headers), parse_float=Decimal)
