"""The independent verifier: re-checks a candidate, runs every arm and signs the verdict.

It runs as its own program (``ow-verifier``) with a signing key the controller
never reads. ``keys`` handles that private key and must only be imported by the
verifier; ``signing`` and ``manifest`` are what anyone needs to check a verdict.
"""
