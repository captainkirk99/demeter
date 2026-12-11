"""Check pydoc coverage, published guides and safe documentation of Clay's role."""

# Author: Edward Hartnett, Intelligent Data Design, Inc.

import ast
import re
import runpy
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_python_docstring_coverage():
    """Require pydoc docstrings on every maintained module and named function."""
    missing = []
    for directory in ('src', 'tools', 'test'):
        for path in sorted((ROOT / directory).rglob('*.py')):
            tree = ast.parse(path.read_text(), filename=str(path))
            nodes = [tree, *(node for node in ast.walk(tree)
                             if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)))]
            for node in nodes:
                if not (ast.get_docstring(node) or '').strip():
                    missing.append(f'{path.relative_to(ROOT)}:{getattr(node, "lineno", 1)} '
                                   f'{getattr(node, "name", "<module>")}')
    assert not missing, 'Missing pydoc docstrings:\n' + '\n'.join(missing)


def test_module_pages_are_html():
    """Reject terminal pydoc output masquerading as generated HTML pages."""
    for path in sorted((ROOT / 'docs/api').glob('demeter*.html')):
        text = path.read_text()
        assert '<html' in text.lower(), path
        assert '\b' not in text, path
    model = (ROOT / 'docs/api/demeter.embedding.model.html').read_text()
    assert 'Internal helpers' in model and '_device' in model
    assert 'https://github.com/captainkirk99/demeter/blob/main/src/demeter/embedding/model.py' in model
    assert 'file:' not in model


def test_markdown_links():
    """Resolve repository-relative Markdown links without contacting external sites."""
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
    """Keep the generated entry page complete for every source module and CLI."""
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
    """Keep sensor milestones distinct from actually released model capabilities."""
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
    """Preserve the shared illustration and its placement before the API title."""
    assert (ROOT / 'README.md').read_text().startswith('![Demeter](docs/images/demeter.png)')
    index = (ROOT / 'docs/api/index.html').read_text()
    assert index.index('<img src="demeter.png"') < index.index('<h1>')
    assert (ROOT / 'docs/api/demeter.png').read_bytes() == (ROOT / 'docs/images/demeter.png').read_bytes()


def test_clay_guide_is_published():
    """Link the generated Clay guide with examples, attribution and source references."""
    index = (ROOT / 'docs/api/index.html').read_text()
    assert 'href="clay_v0_4.html"' in index
    guide = (ROOT / 'docs/api/clay_v0_4.html').read_text()
    assert '<h1>Clay initialization and use in v0.4</h1>' in guide
    assert '<pre><code>' in guide
    assert 'load_encoder(checkpoint, device=device)' in guide
    assert 'href="https://github.com/captainkirk99/demeter/blob/main/src/demeter/embedding/model.py"' in guide
    assert 'planned, not implemented' in guide
    assert 'Edward Hartnett, Intelligent Data Design, Inc.' in guide


def test_clay_guide_matches_markdown():
    """Check guide freshness, source paths, example syntax and safe HTML escaping."""
    render = runpy.run_path(str(ROOT / 'tools/build_pydoc.py'))['render_guide']
    source = (ROOT / 'docs/clay_v0_4.md').read_text()
    assert (ROOT / 'docs/api/clay_v0_4.html').read_text() == render(source)
    for target in re.findall(r'https://github.com/captainkirk99/demeter/blob/main/([^\s)]+)', source):
        assert (ROOT / target).is_file(), target
    for example in re.findall(r'```python\n(.*?)\n```', source, re.S):
        ast.parse(example)
    rendered = render('# Title\n\nUse `x < y` and [source](https://example.com/code).\n\n'
                      '```python\nx = "<script>"\n```\n\n<script>unsafe</script>')
    assert '<h1>Title</h1>' in rendered
    assert '<code>x &lt; y</code>' in rendered
    assert '<a href="https://example.com/code">source</a>' in rendered
    assert '<pre><code>x = &quot;&lt;script&gt;&quot;\n</code></pre>' in rendered
    assert '<script>' not in rendered


def test_committed_evidence_and_fixtures_are_unsigned():
    """Reject signed asset URLs in the original committed evidence/fixture trees."""
    for directory in ('docs/evidence/v0.2-sprint1', 'test/fixtures/stac'):
        for path in (ROOT / directory).glob('*.json'):
            text = path.read_text()
            assert not re.search(r'[?&](?:sig|token|se|sp|sv|X-Amz-Signature)=', text, flags=re.I), path
