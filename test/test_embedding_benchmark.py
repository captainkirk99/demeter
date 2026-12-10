# Author: Edward Hartnett, Intelligent Data Design, Inc.

import pytest

from demeter.embedding.benchmark import summarize_timings, worker_decision


def test_timings_and_cost_units():
    result = summarize_timings([1.0] * 29 + [2.0], batch_size=4, hourly_usd=3.6)
    assert result['p95_seconds'] == 1
    assert result['chips_per_second'] == 4
    assert result['usd_per_1000_chips'] == pytest.approx(0.25)


@pytest.mark.parametrize('cpu_rate,gpu_rate,expected', [(1, 3, 'gpu-batch-worker'), (1, 5, 'cpu-process-worker')])
def test_worker_cost_rule(cpu_rate, gpu_rate, expected):
    cpu = {'batch_size': 1, 'status': 'ok', **summarize_timings([1], batch_size=1, hourly_usd=cpu_rate)}
    gpu = {'batch_size': 4, 'status': 'ok', **summarize_timings([1], batch_size=4, hourly_usd=gpu_rate)}
    gpu_one = {'batch_size': 1, 'status': 'ok', **summarize_timings([1], batch_size=1, hourly_usd=gpu_rate)}
    assert worker_decision(cpu, [gpu_one, gpu], numeric_passed=True)['strategy'] == expected
    assert worker_decision(cpu, [gpu_one, gpu], numeric_passed=False)['strategy'] is None


def test_invalid_measurements():
    with pytest.raises(ValueError):
        summarize_timings([], batch_size=1, hourly_usd=1)
    with pytest.raises(ValueError):
        summarize_timings([1], batch_size=1, hourly_usd=float('nan'))
