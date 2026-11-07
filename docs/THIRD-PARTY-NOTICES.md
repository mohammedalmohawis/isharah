# Component sources and notices

Isharah's application development is described in the [README](../README.md#application-development). This file records the components it integrates and the notices associated with them.

## Recognition implementation and classifier

The STTransformer architecture, pretrained ONNX classifier, and portions of the processing and training implementation originate from an existing Word-level Arabic Sign Language project. This private edition relies on the recipient-reported direct permission for that author's own material described in [PERMISSIONS.md](../PERMISSIONS.md) and [LICENSE](../LICENSE).

The application currently uses `models/STTransformer-30epochs-signs_502_s_4_6.pth.onnx`, imported from that project's pinned revision `da49b778226c43fc7b0dc791d1062f9195b4086c` on 2026-11-03. Its SHA-256 is `20d59d275983dd566bd520403441252ed1c4fded2d58bcddde58ccfa8d36d271`, matching the identity in [assets.py](../src/core/assets.py). The current edition uses those weights as imported. The [training notes](TRAINING-NOTES.md) record the evidence and the developer's account of an earlier training experiment.

The recipient reports additional permission for the private edition in [PERMISSIONS.md](../PERMISSIONS.md). Distribution terms for the binary assets have not been independently established. The source repository excludes the classifier and landmarker binaries.

## MediaPipe landmarkers

The face, hand, and pose landmarker assets are existing MediaPipe models. See the [MediaPipe documentation](https://ai.google.dev/edge/mediapipe/solutions/guide) for the underlying project. Their identities are pinned in [assets.py](../src/core/assets.py). Isharah uses these models to extract the landmark coordinates consumed by the classifier.

## KArSL-502

The recognition vocabulary follows [KArSL-502](https://hamzah-luqman.github.io/KArSL/). Its authors provide the dataset and request citation of their publication.

Sidig, Ala Addin I., Hamzah Luqman, Sabri Mahmoud, and Mohamed Mohandes. *KArSL: Arabic Sign Language Database*. ACM Transactions on Asian and Low-Resource Language Information Processing, 20(1), 2021, pages 1–19.

The dataset videos and prepared training arrays are separate research inputs and are excluded from this source repository.

## Referenced preprocessing code

[mediapipe_utils.py](../src/core/mediapipe_utils.py) retains a source reference to the [Kaggle preprocessing notebook](https://www.kaggle.com/code/abd0kamel/mutemotion-wlasl-translation-model?scriptVersionId=154920607&cellId=17) used by the reused implementation. That attribution remains next to the relevant code.

## Software dependencies

Runtime and optional research packages are listed in [pyproject.toml](../pyproject.toml), [requirements-runtime.txt](../requirements-runtime.txt), and [uv.lock](../uv.lock). Each package retains its own license and notices in its distribution. This file describes the principal reused project components, model assets, and dataset reference.
