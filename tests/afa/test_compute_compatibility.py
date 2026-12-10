from afa.compute.compatibility import CompatibilityState, evaluate_compatibility
from afa.compute.requirements import ComputeCapabilities, M3_CPU_Q4, WAN_H100


def fixture(provider, ram, cpu, scratch, *, gpu=()):
    return ComputeCapabilities(provider, ram, cpu, scratch, len(gpu), tuple(gpu), False, ("fixture:measured",))


def test_e48_class_is_compatible_for_m3_cpu_q4():
    result = evaluate_compatibility(M3_CPU_Q4, fixture("azure", 384, 48, 1800))
    assert result.state is CompatibilityState.COMPATIBLE


def test_kaggle_tpu_warns_when_scratch_unknown():
    result = evaluate_compatibility(M3_CPU_Q4, fixture("kaggle", 330, 96, None))
    assert result.state is CompatibilityState.COMPATIBLE_WITH_WARNINGS
    assert any("local_scratch_gib=UNKNOWN" in warning for warning in result.warnings)


def test_t4x2_and_h100_low_host_ram_are_incompatible_for_m3():
    t4 = fixture("kaggle", 29, 4, None, gpu=(16, 16))
    h100 = fixture("generic_gpu", 64, 16, 300, gpu=(80,))
    assert evaluate_compatibility(M3_CPU_Q4, t4).state is CompatibilityState.INCOMPATIBLE
    assert evaluate_compatibility(M3_CPU_Q4, h100).state is CompatibilityState.INCOMPATIBLE
    assert evaluate_compatibility(WAN_H100, h100).state in {CompatibilityState.COMPATIBLE, CompatibilityState.COMPATIBLE_WITH_WARNINGS}


def test_gpu_vram_is_not_pooled_for_single_model():
    t4 = fixture("kaggle", 29, 4, 100, gpu=(16, 16))
    assert t4.aggregate_vram_gib == 32
    assert t4.largest_single_gpu_vram_gib == 16
    assert t4.pooled_single_model_vram is False

