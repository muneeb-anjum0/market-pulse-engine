EMBEDDER = None
DEVICE = 'cpu'
CUDA_ACTIVE = False


def configure(embedder, device, cuda_active):
    global EMBEDDER, DEVICE, CUDA_ACTIVE
    EMBEDDER = embedder
    DEVICE = device
    CUDA_ACTIVE = cuda_active
