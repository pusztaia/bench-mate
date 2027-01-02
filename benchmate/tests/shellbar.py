"""Test helper (1.5, phase 2b): the pages no longer carry the app bar and the area switches as markup, ui/shell-bar.js renders them from one list.
`expand(html)` gives a page's HTML as the browser builds it (header and switches filled in), so the tests that read that markup keep reading it.
The generator is the real script, evaluated in Node (vm); nothing here talks to a network."""
import json
import re
import subprocess
from functools import lru_cache
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / 'web'
JS = r'''
const vm=require('vm'),fs=require('fs');
const ctx={};ctx.globalThis=ctx;vm.createContext(ctx);vm.runInContext(fs.readFileSync(process.argv[1],'utf8'),ctx);
const g=ctx.gmShell, out={areas:g.areas,bars:{},subs:{},labels:{shots:g.subnavLabel('shots'),inventory:g.subnavLabel('inventory'),knowledge:g.subnavLabel('knowledge')}};
for(const a of g.areas) out.bars[a]=g.barHtml(a);
const cur={shots:['viewer','analysis','insights','usage'],inventory:['beans','milk','gear'],knowledge:['wheel','water']};
for(const k in cur){out.subs[k]={};for(const c of cur[k]) out.subs[k][c]=g.subnavHtml(k,c);}
console.log(JSON.stringify(out));
'''


@lru_cache(maxsize=1)
def shell():
    out = subprocess.run(['node', '-e', JS, str(WEB / 'ui' / 'shell-bar.js')], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def expand(html):
    s = shell()
    html = re.sub(r'<header class="gm-bar" data-area="(\w+)"></header>\s*<script src="ui/shell-bar\.js"></script>',
                  lambda m: '<header class="gm-bar">' + s['bars'][m.group(1)] + '</header>', html)

    def sub(m):
        group, current = m.group(1), m.group(2)
        return f'<nav class="gm-subnav" aria-label="{s["labels"][group]}">\n      {s["subs"][group][current]}\n    </nav>'
    return re.sub(r'<nav class="gm-subnav" aria-label="[^"]*" data-subnav="(\w+)" data-current="(\w+)"></nav>', sub, html)


def inline_files(html):
    """1.5.21: the big pages keep their stylesheet and scripts in files (beans.css, beans-page.js ...); the tests that read a page's markup, styles and
    logic as one text get them put back where the tags are."""
    def css(m):
        f = WEB / m.group(1)
        return '<style>\n' + f.read_text(encoding='utf-8') + '</style>' if f.is_file() else m.group(0)

    def js(m):
        f = WEB / m.group(2)
        return f'<script{m.group(1)}>\n' + f.read_text(encoding='utf-8') + '</script>' if f.is_file() else m.group(0)
    html = re.sub(r'<link rel="stylesheet" href="((?:beans|dashboard|diagnose|shot-insights|shot-usage|generator|milk|gear)\.css)">', css, html)
    return re.sub(r'<script( type="module")? src="((?:(?:beans|dashboard|diagnose|insights|usage|generator|milk|gear)-page(?:-\d)?|profile-view)\.js)"></script>', js, html)


def read_source(name):
    """A page as one text with its files put back (the bar and the switches not expanded); any other file as it is."""
    text = (WEB / name).read_text(encoding='utf-8')
    return inline_files(text) if name.endswith('.html') else text


def read_page(name):
    html = inline_files((WEB / name).read_text(encoding='utf-8'))
    tag = '<script src="./profile-page.js"></script>'
    if tag in html:   # 1.5 phase 5a: the Profiles page's logic moved unchanged to profile-page.js; the tests keep reading it as one page
        html = html.replace(tag, '<script>' + chr(10) + (WEB / 'profile-page.js').read_text(encoding='utf-8') + '</script>')
    return expand(html)
