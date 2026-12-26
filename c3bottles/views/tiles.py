import time
from collections import OrderedDict

import requests
from flask import Blueprint, Response, request

from c3bottles import app

map_source = app.config.get("MAP_SOURCE", {})

bp = Blueprint("tiles", __name__)

EXCLUDED_RESPONSE_HEADERS = {"content-encoding", "content-length", "transfer-encoding", "connection"}


class LRUCache:
    def __init__(self, capacity: int, ttl: float | None = None):
        if capacity < 1:
            raise ValueError("capacity must be at least 1")
        if ttl is not None and ttl <= 0:
            raise ValueError("ttl must be positive")
        self.capacity = capacity
        self.ttl = ttl
        self._items = OrderedDict()

    def get(self, key, default=None):
        if key not in self:
            return default
        self._items.move_to_end(key)
        return self._items[key][0]

    def set(self, key, value):
        expires_at = time.monotonic() + self.ttl if self.ttl else None
        self._items[key] = (value, expires_at)
        self._items.move_to_end(key)
        self._purge_expired()
        while len(self._items) > self.capacity:
            self._items.popitem(last=False)

    def __contains__(self, key):
        if key not in self._items:
            return False
        if self._is_expired(self._items[key]):
            del self._items[key]
            return False
        return True

    def __len__(self):
        self._purge_expired()
        return len(self._items)

    @staticmethod
    def _is_expired(entry):
        expires_at = entry[1]
        return expires_at is not None and time.monotonic() >= expires_at

    def _purge_expired(self):
        for key in [k for k, entry in self._items.items() if self._is_expired(entry)]:
            del self._items[key]


cache = LRUCache(capacity=100, ttl=30)

api_key = map_source.get("apikey")

def get_tile_access_token() -> str:
    if api_key is None:
        return ""

    tile_access_token = cache.get('tile_access_token')

    if tile_access_token is None:
        url = map_source.get("apiurl")
        if url is None:
            return ""
        r = requests.get(url, headers={'X-Api-Key': api_key})
        r.raise_for_status()
        tile_access_token = r.cookies.get('c3nav_tile_access')
        if tile_access_token is None:
            tile_access_token = ''
        cache.set('tile_access_token', tile_access_token)

    return tile_access_token


@bp.route("/tiles/<id>/<z>/<x>/<y>")
def proxy(id: str, z: str, x: str, y: str):
  base_url = map_source.get("basetileurl")
  if base_url is None:
      return Response("Missing basetileurl", status=500)

  r = requests.get(
      f'{base_url}/{id}/{z}/{x}/{y}/0.webp',
      headers={
          'If-None-Match': request.headers.get('If-None-Match', None),
          'User-Agent': 'netbox_c3nav',
      },
      cookies={
          'c3nav_tile_access': get_tile_access_token()
      }
  )
  headers = {k: v for k, v in r.headers.items() if k.lower() not in EXCLUDED_RESPONSE_HEADERS}
  headers['X-Proxied-By'] = 'c3pfand'
  return Response(r.content, status=r.status_code, headers=headers)
