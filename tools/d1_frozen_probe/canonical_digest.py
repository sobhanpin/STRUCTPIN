"""Canonical digest of compiled engine code: co_filename is replaced by a package-relative name in every
nested code object, so the same source gives the same digest wherever it was compiled or frozen."""
import hashlib, marshal, types

def _canon(code, rel):
    consts = tuple(_canon(c, rel) if isinstance(c, types.CodeType) else c for c in code.co_consts)
    return code.replace(co_filename=rel, co_consts=consts)

def canonical_bytes(code, rel):
    return marshal.dumps(_canon(code, rel))

def digest_of_module(code, rel):
    return hashlib.sha256(canonical_bytes(code, rel)).hexdigest()
