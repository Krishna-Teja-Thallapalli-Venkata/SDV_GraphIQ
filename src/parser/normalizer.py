CANONICAL_NAMES = {
    "kuksa": "kuksa-databroker",
    "kuksa-databroker": "kuksa-databroker",
    "databroker": "kuksa-databroker",
    "kanto": "kanto-container-runtime",
    "chariott": "chariott-provider",
    "telemetry-service": "telemetry-service",
    "service_a": "service-a",
    "service_b": "service-b",
    "service_c": "service-c",
    "seat-adjuster": "seat-adjuster",
    "sensor-service": "sensor-service",
}


def canonicalize(name: str) -> str:
    return CANONICAL_NAMES.get(name, name)
