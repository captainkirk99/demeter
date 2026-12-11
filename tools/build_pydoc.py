#!/usr/bin/env python3
"""Generate docs/api pydoc HTML for every demeter module, or check it is fresh.

Import-safe Demeter modules are rendered with pydoc alongside the Clay v0.4
Markdown guide and a main index. This tool documents how Clay fits into the
pipeline; it never loads a checkpoint, runs inference, or downloads imagery.
The optional ML modules must therefore keep their heavy imports lazy.

``--check`` rebuilds into a temporary directory and fails when the committed
docs/api tree differs. Docstring coverage is enforced separately in test_docs.
Usage: ``python tools/build_pydoc.py [--check]``.

Author: Edward Hartnett, Intelligent Data Design, Inc.
"""

import argparse
import importlib
import inspect
import pydoc
import re
import sys
import tempfile
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'docs' / 'api'
ADDR_NOISE = re.compile(r' at 0x[0-9a-fA-F]+')
CLISEP = "add_parser\\('([^']+)'(?:,\\s*help='([^']*)')?"


def modules() -> list[str]:
    """Return every importable demeter module name, source tree first."""
    sys.path.insert(0, str(ROOT / 'src'))
    names = ['demeter']
    for package in sorted((ROOT / 'src/demeter').iterdir()):
        if not package.is_dir() or not (package / '__init__.py').is_file():
            continue
        names.append(f'demeter.{package.name}')
        names.extend(f'demeter.{package.name}.{p.stem}'
                     for p in sorted(package.glob('*.py')) if p.stem != '__init__')
    return names


def cli_commands() -> list[tuple[str, str, str]]:
    """Return (cli, name, help) for each subcommand of every demeter cli.py."""
    commands = []
    for package in sorted((ROOT / 'src/demeter').iterdir()):
        cli = package / 'cli.py'
        if not cli.is_file():
            continue
        script = {'stac': 'demeter-stac', 'embedding': 'demeter-embed',
                  'store': 'demeter-store'}.get(package.name, f'demeter-{package.name}')
        for name, help in re.findall(CLISEP, cli.read_text()):
            commands.append((script, name, help or ''))
    return commands


def render(name: str) -> str:
    """Render one module to pydoc HTML with paths normalized for CI checks."""
    module = importlib.import_module(name)
    renderer = pydoc.HTMLDoc()
    body = '<nav><a href="index.html">Documentation main page</a></nav>'
    body += renderer.docmodule(module)
    helpers = []
    for member_name, member in inspect.getmembers(module):
        if (member_name.startswith('_') and not member_name.startswith('__')
                and getattr(member, '__module__', None) == name):
            if inspect.isfunction(member):
                helpers.append(renderer.docroutine(member, member_name))
            elif inspect.isclass(member):
                helpers.append(renderer.docclass(member, member_name))
    if helpers:
        body += '<h2>Internal helpers</h2>' + '\n'.join(helpers)
    page = renderer.page(name, body)
    source_url = ('https://github.com/captainkirk99/demeter/blob/main/src/'
                  + name.replace('.', '/')
                  + ('/__init__.py' if hasattr(module, '__path__') else '.py'))
    page = re.sub(r'href="file:[^"]*"', f'href="{source_url}"', page)
    source_path = Path(module.__file__).resolve()
    page = page.replace(str(source_path), source_path.relative_to(ROOT / 'src').as_posix())
    page = ADDR_NOISE.sub(' at 0x…', page)
    return '\n'.join(line.rstrip() for line in page.splitlines()) + '\n'


def render_guide(source: str) -> str:
    """Render the guide's Markdown headings, paragraphs, HTTPS links and code.

    This deliberately small subset needs no Markdown dependency. Raw HTML is
    escaped, including inside fenced code; only HTTPS prose links are emitted.
    """
    def inline(text):
        """Escape prose and render its inline code and HTTPS Markdown links."""
        return re.sub(
            r'`([^`]+)`|\[([^\]]+)\]\((https://[^\s)]+)\)',
            lambda match: (f'<code>{match[1]}</code>' if match[1] is not None
                           else f'<a href="{match[3]}">{match[2]}</a>'),
            escape(text))

    parts = []
    for block in re.split(r'(^```[^\n]*\n.*?^```[ \t]*$)', source, flags=re.M | re.S):
        if block.startswith('```'):
            code = block.split('\n', 1)[1].rsplit('```', 1)[0]
            parts.append(f'<pre><code>{escape(code)}</code></pre>')
            continue
        if '```' in block:
            raise ValueError('Unclosed code fence in guide')
        for paragraph in block.strip().split('\n\n'):
            if not paragraph.strip():
                continue
            heading = re.fullmatch(r'(#{1,6}) (.+)', paragraph)
            tag = f'h{len(heading[1])}' if heading else 'p'
            text = heading[2] if heading else ' '.join(paragraph.splitlines())
            parts.append(f'<{tag}>{inline(text)}</{tag}>')
    return ('<!DOCTYPE html><html><head><meta charset="utf-8">'
            '<title>Clay initialization and use in v0.4</title></head><body>'
            '<nav><a href="index.html">Documentation main page</a></nav>'
            + '\n'.join(parts) + '</body></html>\n')


def index_html(rendered: dict[str, str]) -> str:
    """Build the main documentation page listing modules and CLI commands."""
    rows = []
    for name in rendered:
        module = sys.modules[name]
        summary = (module.__doc__ or '').strip().splitlines()
        summary = summary[0] if summary else '(undocumented)'
        rows.append(f'<tr><td><a href="{name}.html">{name}</a></td><td>{escape(summary)}</td></tr>')
    commands = ''.join(
        f'<tr><td><tt>{escape(script)} {escape(name)}</tt></td><td>{escape(help)}</td></tr>'
        for script, name, help in cli_commands())
    return ('<!DOCTYPE html><html><head><meta charset="utf-8">'
            '<title>Demeter API documentation</title></head><body>'
            '<img src="demeter.png" alt="Demeter" style="max-width:100%;height:auto">'
            '<h1>Demeter API documentation</h1>'
            '<p>Generated by <tt>tools/build_pydoc.py</tt> from pydoc docstrings and Markdown guides.</p>'
            '<h2>Guides</h2><p><a href="clay_v0_4.html">Clay initialization and use in v0.4</a></p>'
            f'<h2>Modules</h2><table>{"".join(rows)}</table>'
            f'<h2>Command line</h2><table>{commands}</table>'
            '</body></html>\n')


def build(dest: Path) -> dict[str, str]:
    """Write module HTML and index.html under dest; return the file map."""
    names = modules()
    files = {f'{name}.html': render(name) for name in names}
    files['index.html'] = index_html({name: files[f'{name}.html'] for name in names})
    files['clay_v0_4.html'] = render_guide((ROOT / 'docs/clay_v0_4.md').read_text())
    dest.mkdir(parents=True, exist_ok=True)
    (dest / 'demeter.png').write_bytes((ROOT / 'docs/images/demeter.png').read_bytes())
    for path in dest.glob('*.html'):
        path.unlink()
    for filename, text in files.items():
        (dest / filename).write_text(text)
    return files


def check() -> list[str]:
    """Return filenames whose committed docs/api content differs from a rebuild."""
    with tempfile.TemporaryDirectory() as tmp:
        rebuilt = build(Path(tmp))
    committed = {p.name: p.read_text() for p in OUT.glob('*.html')} if OUT.exists() else {}
    stale = [name for name in rebuilt if committed.get(name) != rebuilt[name]]
    stale += [name for name in committed if name not in rebuilt]
    image = OUT / 'demeter.png'
    if not image.exists() or image.read_bytes() != (ROOT / 'docs/images/demeter.png').read_bytes():
        stale.append('demeter.png')
    return sorted(stale)


def main(argv: list[str] | None = None) -> int:
    """Build docs/api (default) or verify it is current (--check)."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='fail if docs/api is stale')
    args = parser.parse_args(argv)
    if args.check:
        stale = check()
        for name in stale:
            print(f'stale: {name}', file=sys.stderr)
        if stale:
            print('Run tools/build_pydoc.py and commit the result.', file=sys.stderr)
        return int(bool(stale))
    build(OUT)
    print(f'Wrote {len(list(OUT.glob("*.html")))} pages to {OUT}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
