import os

from django import template
from django.contrib.staticfiles.finders import find
from django.templatetags.static import static

register = template.Library()

_mtime_cache = {}


def _get_mtime(path):
    if path in _mtime_cache:
        return _mtime_cache[path]
    file_path = find(path)
    if file_path:
        try:
            mtime = int(os.path.getmtime(file_path))
            _mtime_cache[path] = mtime
            return mtime
        except OSError:
            return 0
    return 0


@register.simple_tag
def static_versioned(path):
    url = static(path)
    mtime = _get_mtime(path)
    if mtime:
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}v={mtime}"
    return url
