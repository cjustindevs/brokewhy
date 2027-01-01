"""Which public projects were used to adjust the ranking (dev), and which were kept for the final test."""
import hashlib
def side(name): return "dev" if int(hashlib.md5(name.encode()).hexdigest(), 16) % 2 else "test"
