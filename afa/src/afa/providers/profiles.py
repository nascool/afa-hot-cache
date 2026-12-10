"""Static provider profile metadata that must be re-probed at runtime."""

from copy import deepcopy

KAGGLE_PROFILES = {
    "KAGGLE_TPU_M3": {
        "role": ["M3_CHIEF_CPU"],
        "cpu_logical": 96,
        "ram_gib": 330,
        "local_scratch_gib": None,
        "accelerator": {"type": "TPU", "subtype": "v3-8"},
        "m3_backend": {"type": "CPU"},
        "save_run_hard_limit_hours": 9,
        "deadline_policy": {
            "hard_limit_minutes": 540,
            "no_new_long_task_at_minutes": 495,
            "checkpoint_at_minutes": 510,
            "verify_at_minutes": 515,
            "safe_pause_at_minutes": 520,
        },
        "runtime_reprobe_required": True,
    },
    "KAGGLE_T4X2": {
        "role": ["CUDA_WORKER"],
        "cpu_logical": 4,
        "ram_gib": 29,
        "accelerators": ["NVIDIA_T4_16GB", "NVIDIA_T4_16GB"],
        "gpu_count": 2,
        "per_gpu_vram_gib": 16,
        "aggregate_vram_gib": 32,
        "pooled_single_model_vram": False,
        "runtime_reprobe_required": True,
    },
    "KAGGLE_CPU": {
        "role": ["LIGHT_WORKER", "WATCHDOG"],
        "cpu_logical": None,
        "ram_gib": None,
        "accelerator": None,
        "runtime_reprobe_required": True,
    },
}

AZURE_TARGET_SKUS = {
    "PRIMARY": {
        "sku": "Standard_E48d_v5",
        "expected_requirements": {"vcpus": 48, "ram_gib": 384, "temp_disk_gib": 1800},
        "availability": "UNKNOWN",
        "quota_status": "UNKNOWN",
    },
    "FALLBACK": {
        "sku": "Standard_M16ms",
        "expected_requirements": {"vcpus": 16, "ram_gib": 437.5, "temp_disk_gib": 512},
        "availability": "UNKNOWN",
        "quota_status": "UNKNOWN",
    },
}

AZURE_CANDIDATE_REGIONS = ["eastus", "eastus2", "centralus", "westus2", "westus3"]


def kaggle_profiles() -> dict[str, object]:
    return deepcopy(KAGGLE_PROFILES)

