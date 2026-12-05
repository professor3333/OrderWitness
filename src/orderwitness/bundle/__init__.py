"""Evidence bundles: a signed verdict packaged so a maintainer can review and replay it offline.

Everything in a bundle derives from the signed verdict, so its signature is the
only trust anchor. The recipe and the report are re-derived on load; a bundle
whose files disagree with its verdict is rejected.
"""
