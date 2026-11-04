-include .env
export

SRC_DIR = src
# Optional research tooling uses its own uv environment so it never rewrites the launcher's .venv.
RUN_CMD = cd $(SRC_DIR) && UV_PROJECT_ENVIRONMENT=../.venv-research uv run -m

ARGS_CHECKPOINT :=
ARGS_CHECKPOINT += $(if $(checkpoint_path),--checkpoint_path $(checkpoint_path))
ARGS_CHECKPOINT += $(if $(onnx_model_path),--onnx_model_path $(onnx_model_path))
ARGS_CHECKPOINT += $(if $(num_signs),--num_signs $(num_signs))
ARGS_CHECKPOINT += $(if $(model_metadata),--model_metadata $(model_metadata))

ARGS_TRAIN :=
ARGS_TRAIN += $(if $(selected_signs_from),--selected_signs_from $(selected_signs_from))
ARGS_TRAIN += $(if $(selected_signs_to),--selected_signs_to $(selected_signs_to))
ARGS_TRAIN += $(if $(signers),--signers $(signers))
ARGS_TRAIN += $(if $(model_metadata),--model_metadata $(model_metadata))

ARGS_MMAP := $(ARGS_TRAIN)
ARGS_MMAP += $(if $(splits),--splits $(splits))

ARGS_NPZ := $(ARGS_MMAP)
ARGS_NPZ += $(if $(filter 1,$(adjusted)),--adjusted)

ARGS_TRAIN += $(if $(num_epochs),--num_epochs $(num_epochs))

.PHONY: prepare_npz_kps preprocess_mmap_data train parallel_train export_onnx onnx_benchmark visualize_metrics visualization_dashboard run docker_run docker_run_force_build

prepare_npz_kps:
	$(RUN_CMD) data.prepare_npz_kps $(ARGS_NPZ)

preprocess_mmap_data:
	$(RUN_CMD) data.mmap_dataset_preprocessing $(ARGS_MMAP)

train:
	$(RUN_CMD) modelling.train $(ARGS_TRAIN)

parallel_train:
	$(RUN_CMD) modelling.parallel_train $(ARGS_TRAIN)

export_onnx:
	$(RUN_CMD) modelling.export $(ARGS_CHECKPOINT)

onnx_benchmark:
	$(RUN_CMD) modelling.onnx_benchmark $(ARGS_CHECKPOINT)

visualize_metrics:
	$(RUN_CMD) modelling.visualize_model_performance $(ARGS_CHECKPOINT)

visualization_dashboard:
	$(RUN_CMD) streamlit run modelling/dashboard/app.py

# The supported way to run the application (pip + requirements-runtime.txt in .venv).
run:
	zsh Start-Isharah.command

docker_run:
	docker compose up

docker_run_force_build:
	docker compose up --build --force-recreate

cpu_%: export USE_CPU=1
cpu_%: %
	@:

local_%: export LOCAL_DEV=1
local_%: %
	@:

