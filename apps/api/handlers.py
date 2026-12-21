from packages.engine.system import inventory


def health() -> dict:
    # Liveness is independent of optional media tools and accelerator drivers.
    return {"service": "dubstudio", "stage": "A0", "status": "ok"}


def system() -> dict:
    return inventory()
