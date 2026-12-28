Declared 2026-12-28T05:43:16Z, before either candidate was frozen or verified.

| Incident | Role | Handle | Why | Expected verdict |
|---|---|---|---|---|
| colonyscanalyser-test-init | claim | attr:colonyscanalyser.base:Unique.id_count | a job named it and the verifier already supported it on the screening image | mechanism_supported |
| colonyscanalyser-test-init | control | attr:colonyscanalyser.base:Unique._id | the attribute the victim's assertion reads, through the `id` property; but each instance holds its own, and the class never has one | order_witness_only |

**The claim is not a prediction.** The same handle was signed as supported earlier today
([`source-roots`](../source-roots/README.md)). It is verified again because a bundle needs the image the recipe builds,
whose ID differs. The control has not been run in any form.

The incident is [`colonyscanalyser-test-init`](../source-roots/colonyscanalyser-test-init.incident.json), confirmed again
on the recipe's image. The polluter is the one the job found,
`tests/unit/test_image_file.py::TestImageFile::TestProperties::test_image[timestamp_image2-False]`. The image is the
recipe's, `orderwitness-guest:ColonyScanalyser-38034b7` (`sha256:c44bf69a…`). Seeds are chosen by the verifier. Any
verdict is published.

An inherited view of the counter, `ImageFile.id_count`, was considered as the control and dropped: its module is not
loaded when the victim runs alone, so its transfer trials could only be invalid.
