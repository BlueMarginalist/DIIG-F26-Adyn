"""Inline every local asset of a rendered Quarto dashboard into one HTML file.

Usage: python3 make_standalone.py <rendered.html> <out.html>
Local CSS/JS/images from <name>_files/ and the logo are embedded; libraries Quarto's
OJS runtime fetches from cdn.jsdelivr.net and Google Fonts still load online.
"""
import base64, mimetypes, os, re, sys

src, out = sys.argv[1], sys.argv[2]
root = os.path.dirname(os.path.abspath(src))
html = open(src, encoding="utf-8").read()

def read(rel, base=root):
    return open(os.path.join(base, rel), "rb").read()

def data_url(path, mime=None):
    mime = mime or mimetypes.guess_type(path)[0] or "application/octet-stream"
    return f"data:{mime};base64," + base64.b64encode(open(path, "rb").read()).decode()

def inline_css_urls(css, css_dir):
    def sub(m):
        u = m.group(1).strip("'\"")
        if u.startswith(("data:", "http:", "https:", "#")):
            return m.group(0)
        p = os.path.normpath(os.path.join(css_dir, u.split("?")[0].split("#")[0]))
        return f'url("{data_url(p)}")' if os.path.isfile(p) else m.group(0)
    return re.sub(r"url\(([^)]+)\)", sub, css)

def js_module_with_inlined_imports(path):
    """Replace relative ES-module imports with data: URLs (recursively)."""
    code = open(path, encoding="utf-8").read()
    d = os.path.dirname(path)
    def sub(m):
        dep = os.path.normpath(os.path.join(d, m.group(2)))
        dep_code = js_module_with_inlined_imports(dep)
        url = "data:text/javascript;base64," + base64.b64encode(dep_code.encode()).decode()
        return f"{m.group(1)}\"{url}\""
    return re.sub(r"""(\bfrom\s*|\bimport\s*)["'](\.{1,2}/[^"']+\.js)["']""", sub, code)

def safe_script(code):
    return code.replace("</script", "<\\/script")

# 1) stylesheets
def link_sub(m):
    tag = m.group(0)
    href = re.search(r'href="([^"]+)"', tag).group(1)
    path = os.path.join(root, href)
    if not os.path.isfile(path):
        return tag
    css = inline_css_urls(open(path, encoding="utf-8").read(), os.path.dirname(path))
    attrs = "".join(f' {a}="{v}"' for a, v in re.findall(r'\s(class|id|data-mode)="([^"]*)"', tag))
    # keep Quarto's colour-scheme switching attributes on the <style> element
    return f"<style{attrs}>\n{css}\n</style>"
html = re.sub(r'<link[^>]+href="[^"]*_files/[^"]+\.css"[^>]*>', link_sub, html)

# 2) scripts
def script_sub(m):
    tag = m.group(0)
    srcattr = re.search(r'src="([^"]+)"', tag).group(1)
    path = os.path.join(root, srcattr)
    if not os.path.isfile(path):
        return m.group(0)
    is_module = 'type="module"' in tag
    code = js_module_with_inlined_imports(path) if is_module else open(path, encoding="utf-8").read()
    if path.endswith("quarto-ojs-runtime.js"):
        # The runtime refuses to start on file:// because local FileAttachments can't be fetched.
        # This dashboard has none (data is embedded via ojs_define), so allow it.
        code, n = re.subn(r'if \(window\.location\.protocol === "file:"\) \{\s*displayFileProtocolError\(\);\s*return;\s*\}', "", code)
        assert n == 1, "file:// guard not found in OJS runtime"
    # Embed as a base64 data: URL rather than inline text, so sequences like "<!--" or
    # "</script" inside the library can't confuse the HTML parser.
    url = "data:text/javascript;base64," + base64.b64encode(code.encode()).decode()
    return f'<script{" type=\"module\"" if is_module else ""} src="{url}"></script>'
html = re.sub(r'<script[^>]+src="[^"]*_files/[^"]+\.js"[^>]*>\s*</script>', script_sub, html)

# 3) images (logo etc.)
def img_sub(m):
    p = os.path.join(root, m.group(1))
    return f'src="{data_url(p)}"' if os.path.isfile(p) else m.group(0)
html = re.sub(r'src="((?!data:|https?:)[^"]+\.(?:svg|png|jpg|jpeg|gif))"', img_sub, html)

# 4) Quarto's OJS bootstrap refuses file:// (alert) and can run before the inlined runtime
#    module has finished initialising. Drop the alert and wait for window._ojs.runtime.
def boot_sub(m):
    body = re.sub(r'if \(window\.location\.protocol === "file:"\)[^\n]*\n', "", m.group(1))
    return ('<script type="module">\n(function boot(){\n'
            '  if (!(window._ojs && window._ojs.runtime)) return setTimeout(boot, 25);\n'
            + body + '})();\n</script>')
html, n = re.subn(r'<script type="module">\n(if \(window\.location\.protocol === "file:"\).*?interpretFromScriptTags\(\);\n)</script>',
                  boot_sub, html, flags=re.S)
assert n == 1, "OJS bootstrap script not found"

# 5) Jupyter-widget loaders (requirejs/jquery) are unused by this dashboard; drop them
html = re.sub(r'<script src="https://cdn\.jsdelivr\.net/npm/(?:requirejs|jquery)@[^"]*"[^>]*></script>\s*', "", html)
html = re.sub(r'<script type="application/javascript">define\(\'jquery\'.*?</script>\s*', "", html, flags=re.S)

left = re.findall(r'(?:href|src)="([^"]*_files/[^"]*)"', html)
if left:
    sys.exit(f"Unresolved local references: {left}")
open(out, "w", encoding="utf-8").write(html)
print(f"wrote {out} ({os.path.getsize(out)/1e6:.1f} MB)")
