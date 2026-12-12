Declared 2026-12-12T03:23:36Z, before any candidate was frozen or verified.

| Incident | Role | Handle | Why | Expected verdict |
|---|---|---|---|---|
| clashogram-lang | claim | env:LANG | supported in the held-out controller-side check | mechanism_supported |
| clashogram-lang | control | env:LANGUAGE | the class's setUp changes it for every test, but the victim sets it again itself; the held-out check's declared near-miss | order_witness_only |

The polluter is the one the incident was drafted with, `test_everything.py::MessageFactoryTestCase::test_format_time_fa`.
The image is the recipe's, `orderwitness-guest:clashogram-5b8cc18`. Seeds are chosen by the verifier. Any verdict is
published.
