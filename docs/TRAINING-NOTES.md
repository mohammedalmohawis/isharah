# Training workflow and model status

This guide describes the optional training tools and their current prerequisites. The deployed classifier's source, revision, and SHA-256 identity are recorded in [component sources and notices](THIRD-PARTY-NOTICES.md).

## Current model

The application uses the imported pretrained ONNX classifier. A new training run or fine-tuned checkpoint has not been integrated in this edition. Application tests cover behavior and runtime contracts. Recognition accuracy and completed training epochs have not been established for this edition.

## Training implementation

- `src/modelling/train.py` creates a new model through `get_model_instance`, then trains it with Adam and CrossEntropyLoss.
- `src/modelling/model.py` defines the architecture and checkpoint save/load helpers.
- `src/data/dataloader.py` divides the training dataset into 80% training and 20% validation with `random_split`. Testing is loaded separately. The validation split is sample-based and does not enforce separation by signer.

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
