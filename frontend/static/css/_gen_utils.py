# -*- coding: utf-8 -*-
"""Duyarli yardimci sinif uretici — style.css icin (gecici arac)."""
import io

bps = [('sm', 576), ('md', 768), ('lg', 992), ('xl', 1200), ('xxl', 1536)]
sp = {0: '0px', 1: '4px', 2: '8px', 3: '12px', 4: '16px', 5: '20px',
      6: '24px', 7: '32px', 8: '40px', 9: '48px', 10: '64px', 11: '80px', 12: '96px'}
txt = {'xs': '.72rem', 'sm': '.82rem', 'md': '.95rem', 'base': '1rem',
       'lg': '1.15rem', 'xl': '1.35rem', '2xl': '1.7rem', '3xl': '2.1rem', '4xl': '2.8rem'}
fw = {'normal': '400', 'medium': '500', 'semibold': '600', 'bold': '700', 'black': '800'}
hues = {
    'g': ['50', '100', '200', '300', '400', '500', '600', '700', '800', '900'],
    't': ['50', '100', '200', '300', '400', '500', '600', '700', '800', '900'],
    's': ['50', '100', '200', '300', '400', '500', '600', '700', '800'],
    'r': ['50', '100', '200', '300', '400', '500', '600', '700', '800'],
    'y': ['100', '200', '300', '400', '500', '600'],
    'e': ['100', '300', '400', '500', '600', '700'],
    'n': ['50', '100', '200', '300', '400', '500', '600', '700', '800', '900'],
}

u = {}
u.update({
    'block': 'display:block', 'flex': 'display:flex', 'inline-flex': 'display:inline-flex',
    'grid-display': 'display:grid', 'hidden': 'display:none',
    'flex-row': 'flex-direction:row', 'flex-col': 'flex-direction:column',
    'justify-center': 'justify-content:center', 'justify-between': 'justify-content:space-between',
    'justify-end': 'justify-content:flex-end', 'justify-start': 'justify-content:flex-start',
    'items-center': 'align-items:center', 'items-start': 'align-items:flex-start',
    'items-end': 'align-items:flex-end', 'items-stretch': 'align-items:stretch',
    'items-baseline': 'align-items:baseline',
    'self-center': 'align-self:center', 'self-start': 'align-self:flex-start', 'self-end': 'align-self:flex-end',
})
for k, v in sp.items():
    u['gap-%d' % k] = 'gap:%s' % v
for k, v in sp.items():
    u['mt-%d' % k] = 'margin-top:%s' % v
    u['mb-%d' % k] = 'margin-bottom:%s' % v
    u['ml-%d' % k] = 'margin-left:%s' % v
    u['mr-%d' % k] = 'margin-right:%s' % v
for k in [1, 2, 3, 4]:
    u['-mt-%d' % k] = 'margin-top:-%dpx' % (k * 4)
    u['-ml-%d' % k] = 'margin-left:-%dpx' % (k * 4)
for k in range(1, 13):
    u['w-%d' % k] = 'width:%dpx' % (k * 32)
for k, v in sp.items():
    u['p-%d' % k] = 'padding:%s' % v
    u['px-%d' % k] = 'padding-left:%s;padding-right:%s' % (v, v)
    u['py-%d' % k] = 'padding-top:%s;padding-bottom:%s' % (v, v)
    u['pt-%d' % k] = 'padding-top:%s' % v
    u['pb-%d' % k] = 'padding-bottom:%s' % v
for n in range(1, 7):
    u['grid-cols-%d' % n] = 'grid-template-columns:repeat(%d,1fr)' % n
    u['col-span-%d' % n] = 'grid-column:span %d' % n
for k, v in txt.items():
    u['text-%s' % k] = 'font-size:%s' % v
for k, v in fw.items():
    u['font-%s' % k] = 'font-weight:%s' % v
u.update({
    'rounded-sm': 'border-radius:var(--rs)', 'rounded': 'border-radius:var(--r)',
    'rounded-lg': 'border-radius:var(--rl)', 'rounded-xl': 'border-radius:var(--rxl)',
    'rounded-full': 'border-radius:var(--rf)',
    'shadow-sm': 'box-shadow:var(--sh-1)', 'shadow': 'box-shadow:var(--sh-2)',
    'shadow-md': 'box-shadow:var(--sh-3)', 'shadow-lg': 'box-shadow:var(--sh-4)',
    'text-left': 'text-align:left', 'text-center': 'text-align:center', 'text-right': 'text-align:right',
    'flex-1': 'flex:1 1 0%', 'flex-auto': 'flex:1 1 auto',
    'w-full': 'width:100%', 'h-full': 'height:100%', 'min-w-0': 'min-width:0',
    'aspect-1-1': 'aspect-ratio:1/1', 'aspect-4-3': 'aspect-ratio:4/3', 'aspect-16-9': 'aspect-ratio:16/9',
    'obj-cover': 'object-fit:cover', 'obj-contain': 'object-fit:contain',
    'overflow-auto': 'overflow:auto', 'overflow-hidden': 'overflow:hidden',
    'overflow-x-auto': 'overflow-x:auto', 'overflow-y-auto': 'overflow-y:auto',
    'z-10': 'z-index:10', 'z-20': 'z-index:20', 'z-30': 'z-index:30', 'z-40': 'z-index:40', 'z-50': 'z-index:50',
    'order-1': 'order:1', 'order-2': 'order:2', 'order-3': 'order:3',
    'relative': 'position:relative', 'sticky-top': 'position:sticky;top:0',
    'leading-tight': 'line-height:1.15', 'leading-snug': 'line-height:1.35', 'leading-loose': 'line-height:1.85',
    'uppercase': 'text-transform:uppercase', 'lowercase': 'text-transform:lowercase',
    'truncate': 'overflow:hidden;text-overflow:ellipsis;white-space:nowrap',
    'opacity-50': 'opacity:.5', 'opacity-75': 'opacity:.75',
})

colors = {}
for h, shades in hues.items():
    for s in shades:
        colors['text-%s-%s' % (h, s)] = 'color:var(--%s-%s)' % (h, s)
        colors['bg-%s-%s' % (h, s)] = 'background-color:var(--%s-%s)' % (h, s)
        colors['border-%s-%s' % (h, s)] = 'border-color:var(--%s-%s)' % (h, s)

def esc(name):
    return name.replace(':', '\\:')

lines = []
lines.append('')
lines.append('/* ============================================================')
lines.append('   URETTI YARDIMCILAR — DUYARLI VE DURUM VARYANTLARI')
lines.append('   (jeneratur: _gen_utils.py — duzenli, tekrarsiz, gercek kullanim)')
lines.append('   ============================================================ */')

# 1) Temel yardimcilar
lines.append('/* --- Temel yardimcilar --- */')
for name, decl in sorted(u.items()):
    lines.append('.%s{%s}' % (name, decl))
for name, decl in sorted(colors.items()):
    lines.append('.%s{%s}' % (name, decl))

# 2) Durum varyantlari
lines.append('/* --- Durum varyantlari --- */')
state_subset = ['flex', 'hidden', 'items-center', 'justify-between', 'rounded-lg', 'shadow-md',
                'text-center', 'w-full', 'opacity-50', 'bg-g-100', 'text-g-600', 'bg-t-100',
                'text-r-500', 'bg-r-50', 'text-e-600', 'bg-e-100', 'text-s-500', 'bg-s-100',
                'p-2', 'p-4', 'p-6', 'px-4', 'py-2', 'gap-2', 'gap-4', 'mt-2', 'mt-4', 'mb-4']
for name in state_subset:
    decl = u.get(name) or colors.get(name)
    if not decl:
        continue
    lines.append('.hover\\:%s:hover{%s}' % (name, decl))
    lines.append('.focus\\:%s:focus{%s}' % (name, decl))
for name in ['scale-hover-x', 'press-x']:
    pass
for name in ['flex', 'hidden', 'opacity-50', 'rounded-lg', 'text-center']:
    lines.append('.active\\:%s:active{%s}' % (name, u[name]))

# 3) Karanlik mod varyantlari
lines.append('/* --- Karanlik mod varyantlari --- */')
dark_subset = ['bg-t-50', 'bg-t-100', 'bg-t-200', 'text-n-900', 'text-n-600', 'text-n-500',
               'border-t-200', 'shadow-sm', 'shadow', 'shadow-md', 'shadow-lg', 'bg-g-100',
               'text-g-600', 'bg-s-100', 'text-s-600', 'bg-r-50', 'text-r-500', 'bg-e-100', 'text-e-600']
for name in dark_subset:
    decl = colors.get(name) or u.get(name)
    lines.append('[data-theme=dark] .dark\\:%s{%s}' % (name, decl))

# 4) Duyarli varyantlar (min-width)
lines.append('/* --- Duyarli varyantlar (min-width) --- */')
resp_names = sorted(list(u.keys()) + list(colors.keys()))
for bpn, px in bps:
    lines.append('')
    lines.append('/* --- %s (%dpx ve uzeri) --- */' % (bpn, px))
    lines.append('@media(min-width:%dpx){' % px)
    chunk = []
    for name in resp_names:
        decl = u.get(name) or colors.get(name)
        chunk.append('.%s\\:%s{%s}' % (bpn, name, decl))
    # her satira 4 kural
    for i in range(0, len(chunk), 4):
        lines.append(' '.join(chunk[i:i + 4]))
    lines.append('}')

out = '\n'.join(lines) + '\n'
with io.open('frontend/static/css/_part_16.css', 'w', encoding='utf-8') as f:
    f.write(out)
print('uretilen satir:', len(lines))
