# Author: Edward Hartnett, Intelligent Data Design, Inc.

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_markdown_links():
    paths = [ROOT / 'README.md', *ROOT.glob('docs/*.md'), *ROOT.glob('docs/plan/*.md')]
    errors = []
    for path in paths:
        prose = re.sub(r'```.*?```', '', path.read_text(), flags=re.S)
        for href in re.findall(r'\[[^\]]*\]\(([^)]+)\)', prose):
            if '://' in href or href.startswith(('#', 'mailto:')):
                continue
            target = href.split('#')[0]
            if target and not (path.parent / target).exists():
                errors.append(f'{path.relative_to(ROOT)}: {target}')
    assert not errors, '\n'.join(errors)


def test_api_index_lists_modules_and_commands():
    index = ROOT / 'docs/api/index.html'
    assert index.exists(), 'docs/api/index.html missing; run tools/build_pydoc.py'
    text = index.read_text()
    for package in sorted((ROOT / 'src/demeter').iterdir()):
        if not package.is_dir() or not (package / '__init__.py').is_file():
            continue
        for module in sorted(package.glob('*.py')):
            if module.stem == '__init__':
                continue
            name = f'demeter.{package.name}.{module.stem}'
            assert name in text, name
    for command in ('search', 'probe', 'watch', 'report', 's1-chip-check',
                    'run', 'benchmark', 'init', 'ingest', 'list', 'show'):
        assert command in text, command


def test_readme_data_source_milestones():
    from demeter.stac.schema import PAIRS
    text = (ROOT / 'README.md').read_text()
    assert '| Fetch milestone |' in text
    assert '| Planned use milestone |' in text
    for _, collection in PAIRS:
        assert f'`{collection}`' in text
    assert 'central-valley-example.geojson' in text
    assert 'Kansas' in text
    assert 'not released capabilities' in text


def test_readme_and_api_image():
    assert (ROOT / 'README.md').read_text().startswith('![Demeter](docs/images/demeter.png)')
    index = (ROOT / 'docs/api/index.html').read_text()
    assert index.index('<img src="demeter.png"') < index.index('<h1>')
    assert (ROOT / 'docs/api/demeter.png').read_bytes() == (ROOT / 'docs/images/demeter.png').read_bytes()


def test_committed_evidence_and_fixtures_are_unsigned():
    for directory in ('docs/evidence/v0.2-sprint1', 'test/fixtures/stac'):
        for path in (ROOT / directory).glob('*.json'):
            text = path.read_text()
            assert not re.search(r'[?&](?:sig|token|se|sp|sv|X-Amz-Signature)=', text, flags=re.I), path
