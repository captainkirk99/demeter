"""demeter-embed: run a public Sentinel-2 chip or benchmark CPU and CUDA.

The run command connects bounded, quality-screened optical input preparation
to the frozen Clay encoder, checks repeated CLS vectors numerically, and writes
a schema-1 observation candidate with model/input provenance. benchmark uses
the same chip for isolated CPU/CUDA measurements. Neither command detects crop
stress, flooding, or fire; a successful embedding is an intermediate feature.
Optional ML imports are deferred until execution so help remains lightweight.

Author: Edward Hartnett, Intelligent Data Design, Inc.

Usage: demeter-embed run --start UTC --end UTC --checkpoint FILE --device cpu|cuda
--output JSON; demeter-embed benchmark additionally requires --cpu-hourly-usd
and --gpu-hourly-usd. Checkpoints and imagery are never downloaded implicitly.
"""

import argparse
import math
import sys
import time
from pathlib import Path

from demeter.embedding import CONDITIONING, PREPROCESSING_VERSION
from demeter.stac.schema import parse_time, timestamp, utc_now, write_json
from demeter.stac.transport import ServiceError


def parser() -> argparse.ArgumentParser:
    """Build an import-safe CLI parser without importing optional ML packages."""
    root = argparse.ArgumentParser(description=__doc__)
    commands = root.add_subparsers(dest='command', required=True)
    run = commands.add_parser('run', help='Embed one usable public Sentinel-2 chip')
    benchmark = commands.add_parser('benchmark', help='Measure CPU and CUDA latency, memory and modeled cost')
    for command in (run, benchmark):
        command.add_argument('--start', required=True)
        command.add_argument('--end', required=True)
        command.add_argument('--item-id')
        command.add_argument('--checkpoint', type=Path, required=True)
        command.add_argument('--output', type=Path, required=True)
    run.add_argument('--device', choices=('cpu', 'cuda'), required=True)
    benchmark.add_argument('--cpu-hourly-usd', type=float, required=True)
    benchmark.add_argument('--gpu-hourly-usd', type=float, required=True)
    return root


def main(argv: list[str] | None = None) -> int:
    """Write strict unsigned JSON; exit 0 success, 1 operation failure, 2 bad input."""
    args = parser().parse_args(argv)
    output = {'schema_version': 1, 'preprocessing_version': PREPROCESSING_VERSION,
              'conditioning': CONDITIONING, 'generated_at': timestamp(utc_now()), 'status': 'error'}
    code = 1
    try:
        start, end = parse_time(args.start), parse_time(args.end)
        if start >= end or not args.checkpoint.is_file() or not args.output.parent.is_dir():
            raise ValueError('Invalid bounds, checkpoint, or output directory')
        if args.command == 'benchmark' and any(
                not math.isfinite(rate) or rate < 0 for rate in (args.cpu_hourly_usd, args.gpu_hourly_usd)):
            raise ValueError('Hourly costs must be finite and nonnegative')
        from demeter.embedding import model
        model.require_embedding()
        model.verify_checkpoint(args.checkpoint)
        from demeter.embedding.chip import select_scene
        started = time.perf_counter()
        chip = select_scene(start=start, end=end, item_id=args.item_id)
        output.update(chip['provenance'], acquisition_and_preprocessing_seconds=time.perf_counter() - started,
                      **model.environment())
        if args.command == 'run':
            encoder = model.load_encoder(args.checkpoint, device=args.device)
            started = time.perf_counter()
            datacube = model.build_datacube(chip, device=args.device)
            vector = model.embed_chip(encoder, datacube)
            repeat = model.embed_chip(encoder, datacube)
            comparison = model.compare_vectors(vector, repeat, same_device=True)
            if not comparison['passed']:
                raise ServiceError('repeat_numeric_mismatch')
            output.update(status='ok', device=args.device, pooling='cls', embedding_dimension=1024,
                          embedding=vector[0].tolist(), repeat_comparison=comparison,
                          load=encoder.demeter_metrics,
                          two_pass_inference_and_input_transfer_seconds=time.perf_counter() - started)
        else:
            from demeter.embedding.benchmark import benchmark_chip
            output.update(benchmark_chip(chip, args.checkpoint, cpu_hourly_usd=args.cpu_hourly_usd,
                                         gpu_hourly_usd=args.gpu_hourly_usd))
        code = 0 if output['status'] == 'ok' else 1
    except ServiceError as exc:
        output.update(status='error', reason=exc.code)
        if hasattr(exc, 'rejections'):
            output['rejections'] = exc.rejections
        code = 2 if exc.code == 'install_embedding_extra_in_separate_environment' else 1
    except (ValueError, KeyError, TypeError):
        output.update(status='error', reason='invalid_input')
        code = 2
    except OSError:
        output.update(status='error', reason='local_io_error')
    except RuntimeError:
        output.update(status='error', reason='model_runtime_error')
    try:
        write_json(output, args.output)
    except (OSError, ValueError):
        print('Unable to write embedding output', file=sys.stderr)
        return 2
    if code:
        print(output.get('reason', 'benchmark_failed'), file=sys.stderr)
    return code


if __name__ == '__main__':
    raise SystemExit(main())
