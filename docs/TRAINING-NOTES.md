# Training account and available evidence

Recorded on 2026-11-04, Asia/Riyadh. This note separates the developer's account, inspected source-code behavior, and evidence available in this workspace. It is not a training log or independent certification of an earlier experiment.

The current classifier's source and the upstream code license are recorded in [component sources and notices](THIRD-PARTY-NOTICES.md).

## Application development scope

The application development documented on 2026-11-07 builds on the imported pretrained classifier. @mohammedalmohawis's edition adds bilingual interaction, local speech, runtime and asset checks, and recognition-session lifecycle fixes. See the [implementation links](../README.md#application-development). The current classifier file has not been fine-tuned during this work. The earlier training account below concerns a separate reported experiment whose artifacts are unavailable.

## Developer's account

- @mohammedalmohawis reports that he previously trained the classifier from fresh weights on another computer.
- They describe approximately two weeks of overall work, finishing on 2026-11-04. An approximate start of 2026-10-21 was inferred from "two weeks"; it is not an independently established date. Exact training start/end timestamps were not supplied separately.
- They estimate 6–12 hours of training computation. This estimate is not supported by a supplied runtime log.
- They identify KArSL-502 as the dataset. The cited collection has 502 classes and 75,300 samples from three signers; these are dataset-level statistics, not verified counts actually consumed by this experiment.
- They describe training with a new STTransformer instance, Adam and CrossEntropyLoss, saving the best checkpoint as `.pth`.
- For the epoch count, they explicitly refer to `30epochs` in the existing model filename and acknowledge that no log confirms it. Therefore, 30 completed epochs are not recorded as verified.
- They describe an 80/20 random sample split within the existing training set, with testing from separate test files.
- The developer reports that the earlier computer failed. Its checkpoint, logs, and evaluation results are unavailable.

## What the inspected code establishes

- `src/modelling/train.py` creates a new model through `get_model_instance`, then optimizes it with Adam and CrossEntropyLoss; that entry point does not first load pretrained weights.
- `src/modelling/model.py` defines the architecture and checkpoint save/load helpers. The presence of training code does not establish which code produced the distributed classifier file.
- `src/data/dataloader.py` applies `random_split` to divide the training dataset into 80% training and 20% validation. Testing is loaded separately. This split does not itself enforce signer-disjoint evaluation, so no unseen-signer performance is established here.
- These observations describe available implementation paths. They do not prove that an earlier run used every default setting or all dataset samples.

## What is available in this workspace

- A pretrained ONNX classifier and three MediaPipe model assets, integrated as existing files and verified using their fixed SHA-256 identities.
- No locally verified new training run, saved training `.pth`, training dataset/features, epoch history, held-out test metrics or experiment logs for the claimed earlier run.
- The present application tests verify behavior and some runtime contracts. They are not measurements of sign-recognition accuracy or evidence that this workspace trained the classifier.

## Verified import of the present ONNX file (RUN-01)

- On 2026-11-03 (Asia/Riyadh; the file was written at 23:16), RUN-01 ran `scripts/download_assets.py`, which then fetched the four assets from the original project's repository at a pinned revision. The repository identifier was later omitted from shareable files under the recipient-reported permission (NAME-01) and removed from runtime setup (ASSET-02).
- Each downloaded file matched the SHA-256 value already pinned in `src/core/assets.py` before RUN-01; for the classifier `models/STTransformer-30epochs-signs_502_s_4_6.pth.onnx` this is `20d59d275983dd566bd520403441252ed1c4fded2d58bcddde58ccfa8d36d271`. Before that, the earliest local package held only 133-byte Git LFS pointer files at these paths. The detailed verification records are kept locally.
- The same bytes and hash are in use on 2026-11-04; ASSET-02 changed only how missing files are obtained.
- This establishes where the present file came from and that it is unchanged. It does not establish who trained it, when, or whether it is the output of the earlier run described above. `PERMISSIONS.md` and README continue to describe the classifier as reused pretrained material, which matches this import record.

Accordingly, training dates, duration and independent execution above remain developer-reported. Recognition accuracy, completed epoch count, actual sample counts and linkage between the claimed earlier run and the present ONNX file are not independently established. No dates, model bytes/hashes, results or third-party notices were changed to create this note.

Original dataset reference: https://hamzah-luqman.github.io/KArSL/

## Producing and verifying a new checkpoint

The commands below illustrate the intended research workflow. The current training entry point is blocked during import because `src/data/data_preparation.py` imports `face_kps_idx`, while `src/core/mediapipe_utils.py` defines `face_kps_mp_idx`. Repair and verify that import before attempting a run. The prepared dataset and face-symmetry map listed below are also required. Training and export have not been validated in this edition.

1. Obtain authorized KArSL-502 data from the [dataset authors](https://hamzah-luqman.github.io/KArSL/) and cite their paper. The training entry point expects the prepared MediaPipe arrays under `data/word-level-arabic-sign-language-preprcsd-keypoints/word-level-arabic-sign-language-preprcsd-keypoints/`. Each of the `train` and `test` splits requires `<split>_X.mmap`, `<split>_y.npz`, `<split>_X_shape.npy`, and `<split>_X_map_samples_lens.npy`. The current augmentation code also expects `data/face_mesh_symmetry_map.npy`. Use prepared arrays from a trusted source because the sample-length map is loaded with pickle enabled.
2. Use a Python 3.12 environment with the optional PyTorch dependencies. The commands below use the CPU profile in a separate environment on a compatible host such as x86-64 Linux. The pinned PyTorch version does not provide an Intel macOS wheel. Start with one epoch as a pipeline check and select the full training duration based on measured runtime and validation results.

   ```sh
   export UV_PROJECT_ENVIRONMENT="$PWD/.venv-research"
   export PYTHONPATH="$PWD/src" LOCAL_DEV=1 USE_CPU=1
   uv run --locked --extra torch-cpu python -m modelling.train \
     --selected_signs_from 1 --selected_signs_to 502 \
     --model_metadata t_4_2 --num_epochs 1
   ```

3. Keep the complete run log, dataset version and split, environment versions, configuration, and generated `.pth` under `data/checkpoints/`. Record the random seed if you add fixed seeding. Use separate held-out samples and report whether the evaluation holds out entire signers. The current random validation split is sample-based, and its loader can apply random augmentation during evaluation. Use deterministic evaluation transforms before treating results as a reproducible benchmark.
4. Export the checkpoint reported by the completed run. Set `CHECKPOINT` to that actual file path in the same shell:

   ```sh
   uv run --locked --extra torch-cpu python -m modelling.export \
     --checkpoint_path "$CHECKPOINT" --onnx_model_path "$CHECKPOINT.onnx"
   ```

5. Keep the SHA-256 hashes of the checkpoint and export. Before switching the app to the new classifier, verify that ONNX Runtime accepts input shaped `(1, 50, 736)`, returns 502 finite logits in the application vocabulary order, and agrees with the checkpoint on held-out samples. Update the pinned asset and validate startup and live recognition in a separate copy first. Describe the app as using this new run only after that integration is verified.

These commands are a runbook. No new run or export has been completed here.
