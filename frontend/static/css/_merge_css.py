import os, glob

base = os.path.dirname(os.path.abspath(__file__))
css_path = os.path.join(base, 'style.css')

with open(css_path, 'r', encoding='utf-8') as f:
    original = f.read()

# Tüm chunk dosyalarını oku
merged = original
chunk_files = sorted(glob.glob(os.path.join(base, '_chunks*.tmp')))
print(f'Bulunan chunk dosyalari: {len(chunk_files)}')

for cf in chunk_files:
    with open(cf, 'r', encoding='utf-8') as f:
        content = f.read()
    merged += '\n' + content
    print(f'  {os.path.basename(cf)}: {len(content.splitlines())} satir eklendi')

# Son ekleme - genişletilmiş stiller
final_extra = '''
/* ============================================================
   SON EK: TABLE, LIST, FORM, NAVBAR, SIDEBAR, FOOTER
   ============================================================ */
.table-clean{width:100%;border-collapse:separate;border-spacing:0}
.table-clean th,.table-clean td{padding:12px 16px;text-align:left;border-bottom:1px solid var(--surface-300)}
.table-clean th{background:var(--surface-100);font-weight:600;font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--surface-600);position:sticky;top:0}
.table-clean tbody tr{transition:background var(--ts)}
.table-clean tbody tr:hover{background:var(--surface-100)}
.table-clean tbody tr:last-child td{border-bottom:none}
.table-striped tbody tr:nth-child(even){background:var(--surface-50)}
.table-bordered th,.table-bordered td{border:1px solid var(--surface-300)}
.table-borderless th,.table-borderless td{border:none}
.table-sm th,.table-sm td{padding:8px 12px;font-size:13px}
.table-lg th,.table-lg td{padding:16px 20px;font-size:15px}
.table-responsive{overflow-x:auto;-webkit-overflow-scrolling:touch}

/* List Groups */
.list-group{display:flex;flex-direction:column;border:1px solid var(--surface-300);border-radius:var(--r);overflow:hidden}
.list-group-item{display:flex;align-items:center;gap:12px;padding:12px 16px;border-bottom:1px solid var(--surface-300);transition:background var(--ts)}
.list-group-item:last-child{border-bottom:none}
.list-group-item:hover{background:var(--surface-100)}
.list-group-item.active{background:rgba(141,198,63,.1);color:var(--p);font-weight:600}
.list-group-item-icon{width:20px;text-align:center;flex-shrink:0}
.list-group-item-content{flex:1}
.list-group-item-badge{margin-left:auto}
.list-group-flush{border:none;border-radius:0}
.list-group-flush .list-group-item{border:1px solid var(--surface-300);border-radius:var(--rs);margin-bottom:4px}
.list-group-flush .list-group-item:last-child{margin-bottom:0}
.list-group-horizontal{flex-direction:row}
.list-group-horizontal .list-group-item{border-bottom:none;border-right:1px solid var(--surface-300)}
.list-group-horizontal .list-group-item:last-child{border-right:none}

/* Navbar */
.navbar{display:flex;align-items:center;justify-content:space-between;padding:16px 24px;background:#fff;border-bottom:1px solid var(--surface-300)}
[data-theme=dark] .navbar{background:var(--surface-100)}
.navbar-brand{font-family:var(--mf);font-size:20px;font-weight:700;color:var(--p);text-decoration:none}
.navbar-nav{display:flex;align-items:center;gap:4px;list-style:none;margin:0;padding:0}
.navbar-link{display:flex;align-items:center;gap:6px;padding:8px 16px;border-radius:var(--rs);font-size:14px;font-weight:500;color:var(--surface-700);text-decoration:none;transition:all var(--ts)}
.navbar-link:hover{background:var(--surface-100);color:var(--ink-900)}
.navbar-link.active{background:rgba(141,198,63,.1);color:var(--p)}
.navbar-actions{display:flex;align-items:center;gap:8px}
.navbar-search{width:240px}
.navbar-sticky{position:sticky;top:0;z-index:200}

/* Sidebar */
.sidebar{width:260px;background:#fff;border-right:1px solid var(--surface-300);min-height:100vh;display:flex;flex-direction:column}
[data-theme=dark] .sidebar{background:var(--surface-100)}
.sidebar-header{padding:20px 24px;border-bottom:1px solid var(--surface-300)}
.sidebar-nav{flex:1;overflow-y:auto;padding:12px 0}
.sidebar-section{padding:12px 24px 8px;font-size:11px;font-weight:700;color:var(--surface-500);text-transform:uppercase;letter-spacing:.06em}
.sidebar-link{display:flex;align-items:center;gap:12px;padding:10px 24px;font-size:14px;color:var(--surface-700);text-decoration:none;transition:all var(--ts);border-right:3px solid transparent}
.sidebar-link:hover{background:var(--surface-100);color:var(--ink-900)}
.sidebar-link.active{background:rgba(141,198,63,.08);color:var(--p);border-right-color:var(--p);font-weight:600}
.sidebar-icon{width:20px;text-align:center;flex-shrink:0;font-size:16px}
.sidebar-badge{margin-left:auto;font-size:11px}
.sidebar-collapsed{width:64px}
.collapsed .sidebar-text,.collapsed .sidebar-section,.collapsed .sidebar-badge{display:none}
.collapsed .sidebar-link{justify-content:center;padding:12px}
.sidebar-footer{padding:12px 24px;border-top:1px solid var(--surface-300)}

/* Footer */
.footer{padding:32px 24px;border-top:1px solid var(--surface-300);background:#fff}
[data-theme=dark] .footer{background:var(--surface-100)}
.footer-content{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:32px;max-width:1200px;margin:0 auto}
.footer-section h4{font-size:14px;font-weight:700;margin-bottom:12px;color:var(--ink-900)}
.footer-section ul{list-style:none;padding:0;margin:0}
.footer-section li{margin-bottom:8px}
.footer-section a{font-size:13px;color:var(--surface-600);text-decoration:none;transition:color var(--ts)}
.footer-section a:hover{color:var(--p)}
.footer-bottom{display:flex;align-items:center;justify-content:space-between;padding-top:24px;margin-top:24px;border-top:1px solid var(--surface-300);max-width:1200px;margin-left:auto;margin-right:auto;font-size:13px;color:var(--surface-500)}
.footer-socials{display:flex;gap:12px}
.footer-social-link{width:36px;height:36px;border-radius:50%;display:flex;align-items:center;justify-content:center;background:var(--surface-100);color:var(--surface-600);transition:all var(--ts);text-decoration:none}
.footer-social-link:hover{background:var(--p);color:#fff;transform:translateY(-2px)}
'''

merged += final_extra

# Duplicate selector'ları düzelt - basit bir çözüm: sonra gelen öncekinin üzerine yazar, bu yüzden CSS'de doğrudan bir sorun olmaz

with open(css_path, 'w', encoding='utf-8') as f:
    f.write(merged)

lines = merged.splitlines()
print(f'\n=== SONUCI ===')
print(f'Olusturulan CSS: {len(lines)} satir, {len(merged)} karakter')

# Parantez kontrolü
oc = merged.count('{')
cc = merged.count('}')
print(f'Parantez: {oc} acik, {cc} kapali, fark={oc-cc}')

# Temizlik
for cf in chunk_files:
    os.remove(cf)
    print(f'  Silindi: {os.path.basename(cf)}')

print('\nTamamlandi!')
