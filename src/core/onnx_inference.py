"""CPU inference without importing the optional PyTorch training stack."""
import numpy as np
import onnxruntime as ort


def load_onnx_model(path):
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    return ort.InferenceSession(str(path), sess_options=options, providers=['CPUExecutionProvider'])


def onnx_inference(session, input_data):
    values = np.asarray(input_data[0], dtype=np.float32)
    if values.ndim != 3 or values.shape[0] != 1 or values.shape[1] < 1 or values.shape[2] != 736:
        raise ValueError('Expected a non-empty sequence with shape (1, time, 736).')
    if not np.isfinite(values).all():
        raise ValueError('Keypoints must be finite.')
    values = values[:, -50:, :]
    if values.shape[1] < 50:
        values = np.concatenate([values, np.repeat(values[:, -1:, :], 50 - values.shape[1], axis=1)], axis=1)
    return session.run([session.get_outputs()[0].name], {session.get_inputs()[0].name: values})[0]


def class_probabilities(logits):
    values = np.asarray(logits, dtype=np.float32).reshape(-1)
    if values.size != 502 or not np.isfinite(values).all():
        raise ValueError('The model must produce 502 finite class logits.')
    exponentials = np.exp(values - values.max())
    return exponentials / exponentials.sum()
