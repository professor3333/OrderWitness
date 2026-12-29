# Attribution

OrderWitness is licensed under [Apache-2.0](LICENSE). It builds on the data, projects and model below, each under
its own terms. None of their source, logs, images or weights is in this repository or its releases: only
identifiers, digests, locks and our own receipts and results.

## Data

The order-dependent pairs that seeded the benchmark come from iPFlakies by Wang, Chen and Lam (ICSE 2022 Companion,
[doi:10.1145/3510454.3516846](https://doi.org/10.1145/3510454.3516846)): the dataset `ipflakies_dataset`
([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417)), licensed
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

> Derived from ipflakies_dataset by Wang, Chen and Lam (doi:10.5281/zenodo.6176417), licensed CC BY 4.0. Modified:
> filtered to detected victims with a recorded polluter, grouped by repository and reordered by a seeded shuffle.

The benchmark manifests in `benchmark/public/` and `benchmark/locked/`, and the records in `results/screening/` and
`results/locked-set/`, derive from it under the same notice.

## Upstream projects

Each project below was replayed at the revision shown. Its source is fetched from upstream and checked by digest; it
is never redistributed. The license is the one in force at that revision, as its recipe records it. `NONE`, the SPDX
term, marks a project that declares no license at its revision: its tests were only run in an offline guest, and
nothing of it is published but identifiers and digests.

| Recipe | Repository | Revision | License |
|:--|:--|:--|:--|
| anonapi | https://github.com/sjoerdk/anonapi | `5e70dfd9fcb7dcc4e2345a6a153d9530f4886e73` | MIT |
| atlasclient | https://github.com/jpoullet2000/atlasclient | `02b3e7d9a6596d1123fc22b6bfed08d60105d19e` | Apache-2.0 |
| authnzerver | https://github.com/waqasbhatti/authnzerver | `bc735a1c9e1c084c40854a539a000d69a50ed486` | MIT |
| autoclasswrapper | https://github.com/pierrepo/autoclasswrapper | `af43dd833e5586386098d1793a59332e968069da` | BSD-3-Clause |
| base10 | https://github.com/mattdavis90/base10 | `93577e85215e4cd7f02a504ff6a23501d56a1748` | MIT |
| cherry | https://github.com/Windsooon/cherry | `bc6ae1f0284d837fb95279098538530312313534` | MIT |
| chuda | https://github.com/Varkal/chuda | `bd4d30c0f809d5349752ab2f322f30b01ab6b4a4` | MIT |
| clashogram | https://github.com/mehdisadeghi/clashogram | `5b8cc18adfc92ad381040ee25b750df462122939` | MIT |
| cloudnetpy | https://github.com/tukiains/cloudnetpy | `26f2607b890630146469cfa410fce99438ceee3f` | MIT |
| coinbase-commerce-python | https://github.com/coinbase/coinbase-commerce-python | `d306fc562309edb909c8ace501c63327a7635975` | Apache-2.0 |
| colltools | https://github.com/JakubTesarek/colltools | `e50f98ccda33ab409fcdba277a39f071824e24c7` | Apache-2.0 |
| ColonyScanalyser | https://github.com/Erik-White/ColonyScanalyser | `38034b7d62a7c4f72a9f6981d0218c23f22cc7c8` | GPL-3.0 |
| compilertools | https://github.com/JGoutin/compilertools | `7b898cb6970f5f25c5356b15a2efd0cb2e54d566` | BSD-2-Clause |
| config-better | https://github.com/kade-robertson/config-better | `c14638da3fe95a669a04db2602e1f6ea15591c36` | MIT |
| coo | https://github.com/wilfredinni/coo | `da9e75d46ed65599cd2223b029ac30c08496a80b` | MIT |
| cornice.ext.swagger | https://github.com/Cornices/cornice.ext.swagger | `17a63e86751c7d8f1b2b75d49056161c80f4cef2` | Apache-2.0 |
| crom | https://github.com/thegetty/crom | `98bb6be4e32b4c81eb7e0b5e841a915b015abaf0` | Apache-2.0 |
| devtracker | https://github.com/ConSou/devtracker | `ea892d6d48aa5d4627b429469b59ae3f0ce7f10f` | MIT |
| django-hug | https://github.com/jounderwood/django-hug | `778b16f568ce9fdb01f360b7bff89c9d8b6c2ef7` | MIT |
| docker-pretty-ps | https://github.com/politeauthority/docker-pretty-ps | `2fcc9db4e391df2b96ccc2e967b41b6263fdcc2d` | MIT |
| dynamic-conf | https://github.com/jnoortheen/dynamic-conf | `42257f06a66765ac4f5de1c6a4637f4db779c5ab` | MIT |
| dzonegit | https://github.com/oskar456/dzonegit | `8f952086aa41aee4ebb7432926ed8c6a9211ac9f` | MIT |
| easypy | https://github.com/weka-io/easypy | `9501c3ee03dcb1630e58cbb73b1647056907bcea` | BSD-3-Clause |
| elemental | https://github.com/cbsinteractive/elemental.git | `ca570c9f5fc43e20a4db23fc0137380f87be63f0` | MIT |
| engfmt | https://github.com/kenkundert/engfmt | `b908ef69aa7941e561019e24f969703f3234753b` | GPL-3.0-or-later |
| epsagon-python | https://github.com/epsagon/epsagon-python | `b985d8412848f9a0c98e2f15ae0967a6dba3517f` | MIT |
| fastapi-sqlalchemy | https://github.com/mfreeborn/fastapi-sqlalchemy | `8ddf0edab22873365441757107ce21234bc09f8f` | MIT |
| filestack-python | https://github.com/filestack/filestack-python | `1bd6749735e5c78dde767e0685ddfdf0cd7423e2` | Apache-2.0 |
| fissa | https://github.com/rochefort-lab/fissa | `2077a8c8a029948dcf1d4c352f785700f42aff9f` | GPL-3.0 |
| Flask-JWT-Router | https://github.com/joegasewicz/Flask-JWT-Router | `0fb1e256c81409be6f08d8be12f07e5f58b4f914` | GPL-3.0-or-later |
| flask-smorest | https://github.com/marshmallow-code/flask-smorest | `02e9e84def5ace80522c76b830fbef9930a28771` | MIT |
| freezegun | https://github.com/spulec/freezegun | `b46da782a7a051081fd51577749cfc0074db0cc6` | Apache-2.0 |
| HARK | https://github.com/econ-ark/HARK | `c9138af45fd0a0d97c718c8558f3ea8d9f2ae820` | Apache-2.0 |
| identixone-python | https://github.com/identixone/identixone-python | `232e5dfcf98ebe91a3ed433a265be161ee965a5e` | MIT |
| impedance.py | https://github.com/ECSHackWeek/impedance.py | `d1019c161be9e967ae227117b72acae4351e198f` | MIT |
| IOCynergy | https://github.com/omersaraf/IOCynergy | `1821423680f741d8ca06bcc6a02c8b21156f9ba0` | MIT |
| jackfruit | https://github.com/zzzzlzzzz/jackfruit | `350a41aa28e2bdc9367f9dd5e686b21125828589` | LGPL-3.0 |
| jupyter-sigplot | https://github.com/LGSInnovations/jupyter-sigplot | `498cda8f3648282cba84745d97e8973d2a02ed89` | Apache-2.0 |
| knack | https://github.com/microsoft/knack | `dc7b7d857ce3c11b2a3155b81f2470b3b579e7c9` | MIT |
| l293d | https://github.com/jamesevickery/l293d | `c026a9b58769f23d3e999234ba9df30fb021f949` | MIT |
| limitediterables | https://github.com/Poogles/limitediterables | `3ce3bc28d5c4092db3d5499ad60339c007f4c0e0` | MIT |
| ljson | https://github.com/daknuett/ljson | `1d3dc13001d9d2f61bcfbf9d5c5b16d44fb8076e` | AGPL-3.0 |
| logx | https://github.com/djrobstep/logx | `c53fabbc160fb8d70fa878684ea36f0c22fd5caa` | Unlicense |
| mdutils | https://github.com/didix21/mdutils | `2ef859ecc1e4f1a3e24f4150c96f61180bc57ceb` | MIT |
| metcli | https://github.com/ozzywalsh/metcli | `4658176034cea68955849bf488494c8ce3ffcbcd` | MIT |
| multiindex | https://github.com/sushobhit27/multiindex | `b631e60bd47558eca9067a0dc87f0e713cddc6f2` | MIT |
| myr-base | https://github.com/Vnet-as/myr-base | `56e347b4f4d70f53a6afe55e96c1f9e35f5454eb` | MIT |
| nodal | https://github.com/thimic/nodal | `261eeefd50298765c5722c5f7da72e6f2927bd3e` | MIT |
| observed | https://github.com/DanielSank/observed | `d99fb99ff2a470a86efb2763685e8e2c021e799f` | MIT |
| OccamTools | https://github.com/mortele/OccamTools | `26c47709f6b870c89403f03ade0950de9f301639` | GPL-3.0 |
| odinweb | https://github.com/python-odin/odinweb | `198424133584acc18cb41c8d18d91f803abc810f` | BSD-3-Clause |
| parse_it | https://github.com/naorlivne/parse_it | `886d7de0e74e67edc136411a5220e35c1149e743` | LGPL-3.0 |
| plai | https://github.com/matheusbsilva/plai | `1d3bfb0438bb6bd2f8d8e42f17207f9449319763` | NONE |
| plcx | https://github.com/Cognexa/plcx | `2756c0ba78c4c9e572d95ba002708957bc55d4fa` | MIT |
| policyuniverse | https://github.com/Netflix-Skunkworks/policyuniverse | `b633e572ecdba45d70398ac034fb44e0e4e7dbf8` | Apache-2.0 |
| py-vkontakte | https://github.com/sgaynetdinov/py-vkontakte | `b03246b8d4b6f5ee5ab7e5c67e09e1f14b85fd9c` | MIT |
| py_ev | https://github.com/JBielan/py_ev | `0a2d48235b8ff2268254c151a179a2ece40cbd37` | MIT |
| pydbvolve | https://github.com/Teamworksapp/pydbvolve | `e18bb8cf98997c52de0cf30a8e106c480ba0bb57` | MIT |
| PyJsonFriendly | https://github.com/maboualidev/PyJsonFriendly | `8b1ee498bc7a27024851b5101bf09913031e2477` | Apache-2.0 |
| pyMeterBus | https://github.com/ganehag/pyMeterBus | `bc853aa38ac6b10301bdf97f13ac25b36985316f` | BSD-3-Clause |
| pyradigm | https://github.com/raamana/pyradigm | `01d47cf34a9af4bb104e2891559059a522221b4d` | MIT |
| PySyncDroid | https://github.com/DusanMadar/PySyncDroid | `9a217a54f4286af8e7505c184eb2a6775f52d815` | MIT |
| python-aws-dataclasses | https://github.com/hypoport/python-aws-dataclasses | `30bfe90457a83957d10ec18fe7d61439b5b74280` | Apache-2.0 |
| python-httpproblem | https://github.com/cbornet/python-httpproblem | `0b08139277e9cba02339eeb0996c0910d047274a` | MIT |
| pythondi | https://github.com/teamhide/pythondi | `913e6a60fc5d02c3db385ad322f970ecec36969b` | Apache-2.0 |
| pytidy | https://github.com/taxpon/pytidy | `0a0a54b80b53dadd8ecc8ff2db42444741b75865` | MIT |
| pytm | https://github.com/izar/pytm | `724df0c6346706e9c3678bee11e23d9609d8fa4c` | MIT |
| pyTrnsysType | https://github.com/samuelduchesne/pyTrnsysType | `6cf552e4ccd66f7b728e84654e580befe2061114` | MIT |
| qgrid | https://github.com/quantopian/qgrid | `877b420d3bd83297bbcc97202b914001a85afff2` | Apache-2.0 |
| QTAF | https://github.com/Tencent/QTAF | `c9141e8fbdfd89f5f13dd59dfab17f9e8193dcf8` | BSD-3-Clause |
| ReactOBus | https://github.com/ivoire/ReactOBus | `841d5c0442ffe92fcaec278e07053afe5b93d925` | AGPL-3.0-or-later |
| rxpy-backpressure | https://github.com/daliclass/rxpy-backpressure | `b1a7bddfb370884135d6f2e7d9a3dd332a90d7cc` | MIT |
| saga | https://github.com/saga-vcs/saga | `7beaae8831696ce813aa85620387e416719198db` | NONE |
| schematics_to_swagger | https://github.com/Alexei-Kornienko/schematics_to_swagger | `d9c1c9e43a25c5a4ff60701b3bf22fc039c815c2` | MIT |
| scikit-hep | https://github.com/scikit-hep/scikit-hep | `e78234da9e754e380a7d871afb56b20baa73b99b` | BSD-3-Clause |
| SCout | https://github.com/holzkohlengrill/SCout | `8fd1eca0607b27d6e0c537b2ea1211d23356edff` | MIT |
| sporco | https://github.com/bwohlberg/sporco | `efd9237ec0d254e2ff630ad0ac17eb8dc566c586` | BSD-3-Clause |
| sqs-polling | https://github.com/ohke/sqs-polling | `34d1375cf73e05211c73cd43bdd120ce076181c8` | MIT |
| Tale | https://github.com/irmen/Tale | `a2a26443465ab6978b32d9253e833471500e7b68` | LGPL-3.0 |
| terrascan | https://github.com/cesar-rodriguez/terrascan | `fd4ca9d23e694185fd5cb9ddf357b52b15adc6ca` | Apache-2.0 |
| tokendito | https://github.com/dowjones/tokendito | `f5d8e5171ddcca0c62925263ddb80535f51aded3` | Apache-2.0 |
| vcdriver | https://github.com/Osirium/vcdriver | `2f311df9a73c82b5837d01bac16a10eb4db955eb` | MIT |
| Verifone | https://github.com/vilkasgroup/Verifone | `5509c08767a9b482cfe5a9572854cf4c73ad6c02` | MIT |
| wcraas_common | https://github.com/WCraaS/wcraas_common | `af209ab412c18473edfaaf2871eef9c0357b91e9` | MIT |
| webssh | https://github.com/huashengdun/webssh | `51d527fe75a62aed239126a6697749a30baecb30` | MIT |
| wellpathpy | https://github.com/Zabamund/wellpathpy | `f29b14a9a1c46e77ea98b141e3cdc43674654ea2` | LGPL-3.0 |
| wopmars | https://github.com/aitgon/wopmars | `33680f94163d82ce43557cf7f87a5f9ead496fdc` | MIT |
| zanna | https://github.com/MirkoRossini/zanna | `4c28b5ea3940fba69bee3fdf965a039c9b8f45c5` | BSD-3-Clause |

## Model

The optional local decision models are two sizes of Qwen2.5-Coder-Instruct at Q4_K_M:
- qwen2.5-coder-1.5b-instruct: the file `qwen2.5-coder-1.5b-instruct-q4_k_m.gguf` from
  [Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF](https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF) at revision
  `f86cb2c1fa58255f8052cc32aeede1b7482d4361`, SHA-256
  `cc324af070c2ecbfd324a30884d2f951a7ff756aba85cb811a6ec436933bb046`, licensed Apache-2.0;
- qwen2.5-coder-7b-instruct: the file `qwen2.5-coder-7b-instruct-q4_k_m.gguf` from
  [Qwen/Qwen2.5-Coder-7B-Instruct-GGUF](https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct-GGUF) at revision
  `13fb94bfda8c8cf22497dc57b78f391a9acb426a`, SHA-256
  `509287f78cb4d4cf6b3843734733b914b2c158e43e22a7f4bf5e963800894d3c`, licensed Apache-2.0.

Users download them themselves; they are never redistributed. They run on
[llama.cpp](https://github.com/ggml-org/llama.cpp) (MIT), installed separately.

## Libraries

At run time OrderWitness depends on [pydantic](https://github.com/pydantic/pydantic) (MIT) and
[cryptography](https://github.com/pyca/cryptography) (Apache-2.0 or BSD-3-Clause), installed from PyPI at the
versions locked in `uv.lock`. Neither is bundled in a release.

## Seccomp profile

The guests' seccomp profile derives from the container engine's default profile, `profiles/seccomp/default.json`
by the [Moby project](https://github.com/moby/profiles), licensed
[Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0). The file is kept verbatim in
`images/seccomp/moby-default-docker-v29.8.2.json`, as vendored in `moby/moby` at tag `docker-v29.8.2`, SHA-256
`536529b665dd0972c37bfb569f5d4ac8a53592e7b00752bc39ff063ca9864c74`.

Modified: fourteen syscalls are removed from every rule that allows them, and the one rule left with no syscall is
dropped, as `orderwitness.sandbox.seccomp` derives it ([ADR 0046](docs/decisions/0046-guest-seccomp-profile.md)). The
result ships as `orderwitness/sandbox/guest-seccomp.json`.
