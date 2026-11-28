# Synthetic example: settings derived from the detected machine.
import os


def threads():
    return max(1, (os.cpu_count() or 2) - 1)


def pick_device(devices, requested=None):
    if requested is not None:
        return devices[requested]
    return max(devices, key=lambda d: d.free_memory)


MODEL_DIR = os.environ.get("MODEL_DIR", "models")
