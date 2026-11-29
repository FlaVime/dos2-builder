"""The real Documents folder: on many PCs it is moved to OneDrive or another drive, so ~/Documents is wrong there."""
import ctypes
import os
import uuid
from ctypes import wintypes

_FOLDERID_DOCUMENTS = uuid.UUID("{FDD39AD0-238F-46AF-ADB4-6C85480369C7}")


def _known_documents() -> str | None:
    try:
        guid = (ctypes.c_byte * 16).from_buffer_copy(_FOLDERID_DOCUMENTS.bytes_le)
        out = ctypes.c_wchar_p()
        shell32 = ctypes.windll.shell32
        shell32.SHGetKnownFolderPath.argtypes = [ctypes.c_void_p, wintypes.DWORD, wintypes.HANDLE,
                                                 ctypes.POINTER(ctypes.c_wchar_p)]
        if shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(out)) != 0:
            return None
        path = out.value
        ctypes.windll.ole32.CoTaskMemFree(out)
        return path if path and os.path.isdir(path) else None
    except (AttributeError, OSError):
        return None


_docs: str | None = None


def documents() -> str:
    global _docs
    if _docs is None:
        _docs = _known_documents() or os.path.join(os.path.expanduser("~"), "Documents")
    return _docs
