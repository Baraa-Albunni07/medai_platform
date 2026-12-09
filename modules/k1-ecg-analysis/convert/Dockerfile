# One-off tool: download the pretrained Keras model by Ribeiro et al. (2020)
# and convert it to ONNX, so the K1 service needs only ONNX Runtime (no
# TensorFlow). Run with: docker compose --profile tools run --rm k1-model
FROM python:3.11-slim

# TensorFlow 2.15 still reads the 2020 HDF5 model (Keras 2); tf2onnx 1.16
# supports it. Versions pinned for a reproducible conversion.
RUN pip install --no-cache-dir \
    tensorflow-cpu==2.15.1 \
    tf2onnx==1.16.1 \
    onnx==1.16.2 \
    onnxruntime==1.18.1 \
    h5py==3.11.0 \
    "numpy<2"

WORKDIR /app
COPY convert.py ./
ENV PYTHONUNBUFFERED=1 TF_CPP_MIN_LOG_LEVEL=2
CMD ["python", "convert.py", "/models"]
