"""Compatibility for the pinned upstream desktop/phone callback mismatch."""
import inspect
from functools import wraps


def adapt_progress(callback):
    if callback is None:
        return None
    signature = inspect.signature(callback)
    try:
        signature.bind('files', 0, 1)
    except TypeError:
        signature.bind('files')
        def report(what, done, total):
            return callback(what)
        return report
    return callback


def fix_datapack(module):
    original = module.build
    @wraps(original)
    def build(*args, **kwargs):
        kwargs['progress'] = adapt_progress(kwargs.get('progress'))
        return original(*args, **kwargs)
    module.build = build
