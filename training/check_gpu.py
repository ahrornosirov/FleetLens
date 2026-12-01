"""Run on the Windows RTX machine before installing/training models."""
import json
import platform
import sys


def main():
    try:
        import torch
    except ImportError:
        sys.exit('PyTorch is missing. Install torch/torchvision using the official Windows CUDA selector first.')
    result = {'python': sys.version, 'platform': platform.platform(), 'torch': torch.__version__,
              'cuda_runtime': torch.version.cuda, 'cuda_available': torch.cuda.is_available()}
    print(json.dumps(result, indent=2))
    if not torch.cuda.is_available():
        sys.exit('CUDA is unavailable. Resolve the NVIDIA driver / PyTorch wheel installation before training.')
    print('GPU:', torch.cuda.get_device_name(0))
    print('Capability:', torch.cuda.get_device_capability(0))
    print('VRAM GiB:', round(torch.cuda.get_device_properties(0).total_memory / 1024**3, 2))
    # Availability alone does not establish that this GPU architecture can execute kernels.
    x = torch.randn(512, 512, device='cuda', requires_grad=True)
    (x @ x.T).square().mean().backward()
    torch.cuda.synchronize()
    if not torch.isfinite(x.grad).all().item():
        sys.exit('CUDA backward computation produced non-finite gradients.')
    print('PASS: CUDA matrix operation and gradient computation completed.')


if __name__ == '__main__':
    main()
