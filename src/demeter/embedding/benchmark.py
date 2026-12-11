"""Isolated CPU/CUDA encoder benchmarks; repeated chips are throughput inputs only.

The same accepted Sentinel-2 chip is passed to fresh subprocesses that initialize
the checksum-gated frozen Clay encoder and measure warm inference separately
from loading and input transfer. Repeated-chip batches test throughput and
memory, not independent observations or agricultural accuracy. Numeric agreement
and operator-supplied hourly prices support a provisional CPU/GPU worker choice;
this module deploys no service and does not measure catalog publication latency.

Clay/PyTorch are imported only inside measurement workers or numeric checks.
Actual benchmark and economic acceptance remain separate from unit-test fakes.

Author: Edward Hartnett, Intelligent Data Design, Inc.
"""

import json
import math
import multiprocessing
import platform
import resource
import statistics
import time
from pathlib import Path

from demeter.stac.transport import ServiceError


def summarize_timings(samples: list[float], *, batch_size: int, hourly_usd: float) -> dict:
    """Report nearest-rank p95, median throughput and warm cost per 1000 chips."""
    if (not samples or batch_size < 1 or not math.isfinite(hourly_usd) or hourly_usd < 0
            or any(not math.isfinite(x) or x <= 0 for x in samples)):
        raise ValueError('Invalid timing or hourly price')
    median = statistics.median(samples)
    throughput = batch_size / median
    return {'median_seconds': median, 'p95_seconds': sorted(samples)[math.ceil(0.95 * len(samples)) - 1],
            'chips_per_second': throughput, 'hourly_usd': hourly_usd,
            'usd_per_1000_chips': hourly_usd * 1000 / (3600 * throughput)}


def worker_decision(cpu: dict, gpu: list[dict], *, numeric_passed: bool) -> dict:
    """Apply the accepted throughput/cost rule to successful, numerically valid runs."""
    candidates = [r for r in gpu if r['status'] == 'ok']
    if not numeric_passed or cpu['status'] != 'ok' or not any(r['batch_size'] == 1 for r in candidates):
        return {'strategy': None, 'reason': 'incomplete_or_numeric_failure'}
    fastest = max(candidates, key=lambda r: r['chips_per_second'])
    eligible = [r for r in candidates if r['chips_per_second'] >= 2 * cpu['chips_per_second']
                and r['usd_per_1000_chips'] <= cpu['usd_per_1000_chips']]
    chosen = max(eligible, key=lambda r: r['chips_per_second']) if eligible else None
    return {'strategy': 'gpu-batch-worker' if chosen else 'cpu-process-worker',
            'gpu_batch_size': chosen['batch_size'] if chosen else None,
            'fastest_gpu_batch_size': fastest['batch_size'],
            'break_even_gpu_to_cpu_hourly_price_ratio': fastest['chips_per_second'] / cpu['chips_per_second'],
            'price_assumptions': 'operator-supplied; source/amortization must be reviewed separately',
            'provisional': True}


def _sync(device):
    """Wait for CUDA work before timing; CPU measurements need no synchronization."""
    if device == 'cuda':
        import torch
        torch.cuda.synchronize()


def _measure(chip, checkpoint, device, hourly_usd):
    """Load Clay and measure batch timings/memory in one isolated device process.

    Return load/input costs, warm batch results and a reference CLS vector for
    cross-device checks. Larger CUDA-batch OOMs are recorded, not hidden.
    """
    import torch
    from demeter.embedding.model import build_datacube, compare_vectors, embed_chip, encoder_tokens, load_encoder

    torch.set_num_threads(min(8, torch.get_num_threads()))
    encoder = load_encoder(checkpoint, device=device)
    started = time.perf_counter()
    cube = build_datacube(chip, device='cpu')
    preparation = time.perf_counter() - started
    started = time.perf_counter()
    cube = {key: value.to(device) for key, value in cube.items()}
    _sync(device)
    transfer = time.perf_counter() - started
    results = []
    reference = None
    repeats = None
    for batch_size in ([1] if device == 'cpu' else [1, 4, 8]):
        try:
            batch = {key: value.repeat(batch_size, *([1] * (value.ndim - 1)))
                     if key in ('pixels', 'time', 'latlon') else value for key, value in cube.items()}
            if device == 'cuda':
                torch.cuda.reset_peak_memory_stats()
            for _ in range(5):
                encoder_tokens(encoder, batch)
            samples = []
            for _ in range(30):
                _sync(device)
                started = time.perf_counter()
                encoder_tokens(encoder, batch)
                _sync(device)
                samples.append(time.perf_counter() - started)
            vector = embed_chip(encoder, batch)
            if batch_size == 1:
                reference = vector[0]
                repeats = compare_vectors(reference, embed_chip(encoder, batch)[0], same_device=True)
            consistency = [compare_vectors(reference, v) for v in vector]
            record = {'batch_size': batch_size, 'status': 'ok',
                      **summarize_timings(samples, batch_size=batch_size, hourly_usd=hourly_usd),
                      'batch_numeric_passed': all(c['passed'] for c in consistency)}
            if device == 'cuda':
                free, total = torch.cuda.mem_get_info()
                record.update(peak_cuda_allocated_bytes=torch.cuda.max_memory_allocated(),
                              peak_cuda_reserved_bytes=torch.cuda.max_memory_reserved(),
                              free_cuda_bytes_after=free, total_cuda_bytes=total)
            results.append(record)
        except torch.cuda.OutOfMemoryError:
            results.append({'batch_size': batch_size, 'status': 'oom'})
            if batch_size == 1:
                break
            del batch
            torch.cuda.empty_cache()
    payload = {'device': device, 'batches': results, 'repeated_inputs': True,
               'warmup_iterations': 5, 'measured_iterations': 30, 'cpu_threads': torch.get_num_threads(),
               'preparation_seconds': preparation, 'input_transfer_seconds': transfer,
               'load': encoder.demeter_metrics, 'repeat_comparison': repeats,
               'vector': reference.tolist() if reference is not None else None,
               'peak_rss': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
               'peak_rss_unit': 'bytes' if platform.system() == 'Darwin' else 'KiB',
               'torch_cuda_runtime': torch.version.cuda,
               'gpu_name': torch.cuda.get_device_name() if device == 'cuda' else None}
    started = time.perf_counter()
    json.dumps(payload, allow_nan=False)
    payload['serialization_seconds'] = time.perf_counter() - started
    return payload


def _worker(connection, chip, checkpoint, device, hourly_usd):
    """Send one measurement or safe error over IPC, always closing the connection."""
    try:
        result = _measure(chip, checkpoint, device, hourly_usd)
        connection.send({'status': 'ok', **result})
    except Exception as exc:
        connection.send({'status': 'error', 'device': device,
                         'reason': exc.code if isinstance(exc, ServiceError) else type(exc).__name__})
    finally:
        connection.close()


def _device_benchmark(chip, checkpoint, device, hourly_usd):
    """Run one spawned measurement worker, enforcing timeout and process cleanup."""
    context = multiprocessing.get_context('spawn')
    receiving, sending = context.Pipe(duplex=False)
    process = context.Process(target=_worker, args=(sending, chip, checkpoint, device, hourly_usd))
    process.start()
    sending.close()
    try:
        if not receiving.poll(3600):
            raise ServiceError('benchmark_worker_timeout')
        try:
            result = receiving.recv()
        except EOFError:
            raise ServiceError('benchmark_worker_exited') from None
        process.join(timeout=10)
        return result
    finally:
        receiving.close()
        if process.is_alive():
            process.terminate()
        process.join()


def benchmark_chip(chip: dict, checkpoint: Path, *, cpu_hourly_usd: float, gpu_hourly_usd: float) -> dict:
    """Benchmark a single public chip in fresh sequential CPU and CUDA processes.

    No imagery is persisted: spawn IPC transfers only the bounded public array.
    Both batch-1 devices and numeric comparisons must pass for a worker decision.
    GPU batch-4/8 OOMs are evidence, not batch-1 success substitutes.
    """
    from demeter.embedding.model import compare_vectors

    for rate in (cpu_hourly_usd, gpu_hourly_usd):
        if not math.isfinite(rate) or rate < 0:
            raise ValueError('Hourly costs must be finite and nonnegative')
    cpu = _device_benchmark(chip, checkpoint, 'cpu', cpu_hourly_usd)
    gpu = _device_benchmark(chip, checkpoint, 'cuda', gpu_hourly_usd)
    first, second = cpu.pop('vector', None), gpu.pop('vector', None)
    comparison = compare_vectors(first, second) if first is not None and second is not None else {'passed': False}
    numeric = comparison['passed'] and all(
        r.get('status') == 'ok' and (r.get('repeat_comparison') or {}).get('passed', False)
        and all(b.get('batch_numeric_passed', False) for b in r['batches'] if b['status'] == 'ok')
        for r in (cpu, gpu))
    cpu_batch = next((b for b in cpu.get('batches', []) if b['batch_size'] == 1), {'status': 'error'})
    decision = worker_decision(cpu_batch, gpu.get('batches', []), numeric_passed=numeric)
    return {'status': 'ok' if decision['strategy'] else 'error', 'cpu': cpu, 'cuda': gpu,
            'comparison': comparison, 'worker_decision': decision}
