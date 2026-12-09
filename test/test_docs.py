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


def test_committed_evidence_and_fixtures_are_unsigned():
    for directory in ('docs/evidence/v0.2-sprint1', 'test/fixtures/stac'):
        for path in (ROOT / directory).glob('*.json'):
            text = path.read_text()
            assert not re.search(r'[?&](?:sig|token|se|sp|sv|X-Amz-Signature)=', text, flags=re.I), path
