from afa.providers.profiles import KAGGLE_PROFILES, kaggle_profiles


def test_kaggle_profiles_and_deadline_policy_are_metadata_only():
    profiles = kaggle_profiles()
    tpu = profiles["KAGGLE_TPU_M3"]
    assert tpu["cpu_logical"] == 96 and tpu["ram_gib"] == 330
    assert tpu["m3_backend"] == {"type": "CPU"}
    assert tpu["deadline_policy"]["safe_pause_at_minutes"] == 520
    assert tpu["runtime_reprobe_required"] is True


def test_t4x2_never_claims_pooled_32_gib():
    t4 = KAGGLE_PROFILES["KAGGLE_T4X2"]
    assert t4["gpu_count"] == 2
    assert t4["per_gpu_vram_gib"] == 16
    assert t4["aggregate_vram_gib"] == 32
    assert t4["pooled_single_model_vram"] is False

