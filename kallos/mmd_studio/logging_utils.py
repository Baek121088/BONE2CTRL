"""Do not let Windows console encoding abort geometry import/export."""
import builtins
import sys

def safe_print(*values, **kwargs):
    try:
        builtins.print(*values, **kwargs)
    except UnicodeEncodeError:
        stream = kwargs.get('file') or sys.stdout
        encoding = getattr(stream, 'encoding', None) or 'ascii'
        escaped = [str(v).encode(encoding, errors='backslashreplace').decode(encoding) for v in values]
        builtins.print(*escaped, **kwargs)
