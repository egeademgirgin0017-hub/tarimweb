import os

def gen_css4():
    chunks = []
    
    # RESPONSIVE BREAKPOINTS
    chunks.append('\n/* ============================================================\n   RESPONSIVE UTILITIES\n   ============================================================ */')
    
    # sm (640px)
    chunks.append('\n/* sm: 640px */')
    chunks.append('@media(min-width:640px){')
    chunks.append('.sm\\:block{display:block}.sm\\:inline{display:inline}.sm\\:inline-block{display:inline-block}.sm\\:flex{display:flex}.sm\\:inline-flex{display:inline-flex}.sm\\:grid{display:grid}.sm\\:hidden{display:none}')
    chunks.append('.sm\\:flex-row{flex-direction:row}.sm\\:flex-col{flex-direction:column}.sm\\:flex-wrap{flex-wrap:wrap}.sm\\:flex-nowrap{flex-wrap:nowrap}')
    chunks.append('.sm\\:justify-start{justify-content:flex-start}.sm\\:justify-end{justify-content:flex-end}.sm\\:justify-center{justify-content:center}.sm\\:justify-between{justify-content:space-between}')
    chunks.append('.sm\\:items-start{align-items:flex-start}.sm\\:items-end{align-items:flex-end}.sm\\:items-center{align-items:center}.sm\\:items-stretch{align-items:stretch}')
    for i in range(1, 13):
        n = i
        chunks.append(f'.sm\\:col-span-{n}{{grid-column:span {n} / span {n}}}.sm\\:grid-cols-{n}{{grid-template-columns:repeat({n},minmax(0,1fr))}}')
    for i in range(0, 41):
        v = i * 4
        chunks.append(f'.sm\\:mt-{i}{{margin-top:{v}px}}.sm\\:mb-{i}{{margin-bottom:{v}px}}.sm\\:ml-{i}{{margin-left:{v}px}}.sm\\:mr-{i}{{margin-right:{v}px}}.sm\\:pt-{i}{{padding-top:{v}px}}.sm\\:pb-{i}{{padding-bottom:{v}px}}.sm\\:pl-{i}{{padding-left:{v}px}}.sm\\:pr-{i}{{padding-right:{v}px}}')
    chunks.append('.sm\\:text-left{text-align:left}.sm\\:text-center{text-align:center}.sm\\:text-right{text-align:right}')
    chunks.append('.sm\\:text-xs{font-size:.75rem}.sm\\:text-sm{font-size:.875rem}.sm\\:text-base{font-size:1rem}.sm\\:text-lg{font-size:1.125rem}.sm\\:text-xl{font-size:1.25rem}.sm\\:text-2xl{font-size:1.5rem}.sm\\:text-3xl{font-size:1.875rem}.sm\\:text-4xl{font-size:2.25rem}')
    for i in range(0, 21):
        v = i * 4
        chunks.append(f'.sm\\:w-{i}{{width:{v}px}}.sm\\:h-{i}{{height:{v}px}}')
    chunks.append('.sm\\:w-full{width:100%}.sm\\:h-full{height:100%}')
    chunks.append('}')
    
    # md (768px)
    chunks.append('\n/* md: 768px */')
    chunks.append('@media(min-width:768px){')
    chunks.append('.md\\:block{display:block}.md\\:inline{display:inline}.md\\:inline-block{display:inline-block}.md\\:flex{display:flex}.md\\:inline-flex{display:inline-flex}.md\\:grid{display:grid}.md\\:hidden{display:none}')
    chunks.append('.md\\:flex-row{flex-direction:row}.md\\:flex-col{flex-direction:column}.md\\:flex-wrap{flex-wrap:wrap}.md\\:flex-nowrap{flex-wrap:nowrap}')
    chunks.append('.md\\:justify-start{justify-content:flex-start}.md\\:justify-end{justify-content:flex-end}.md\\:justify-center{justify-content:center}.md\\:justify-between{justify-content:space-between}')
    chunks.append('.md\\:items-start{align-items:flex-start}.md\\:items-end{align-items:flex-end}.md\\:items-center{align-items:center}.md\\:items-stretch{align-items:stretch}')
    for i in range(1, 13):
        n = i
        chunks.append(f'.md\\:col-span-{n}{{grid-column:span {n} / span {n}}}.md\\:grid-cols-{n}{{grid-template-columns:repeat({n},minmax(0,1fr))}}')
    for i in range(0, 41):
        v = i * 4
        chunks.append(f'.md\\:mt-{i}{{margin-top:{v}px}}.md\\:mb-{i}{{margin-bottom:{v}px}}.md\\:ml-{i}{{margin-left:{v}px}}.md\\:mr-{i}{{margin-right:{v}px}}.md\\:pt-{i}{{padding-top:{v}px}}.md\\:pb-{i}{{padding-bottom:{v}px}}.md\\:pl-{i}{{padding-left:{v}px}}.md\\:pr-{i}{{padding-right:{v}px}}')
    chunks.append('.md\\:text-left{text-align:left}.md\\:text-center{text-align:center}.md\\:text-right{text-align:right}')
    chunks.append('.md\\:text-xs{font-size:.75rem}.md\\:text-sm{font-size:.875rem}.md\\:text-base{font-size:1rem}.md\\:text-lg{font-size:1.125rem}.md\\:text-xl{font-size:1.25rem}.md\\:text-2xl{font-size:1.5rem}.md\\:text-3xl{font-size:1.875rem}.md\\:text-4xl{font-size:2.25rem}')
    chunks.append('}')
    
    # lg (1024px)
    chunks.append('\n/* lg: 1024px */')
    chunks.append('@media(min-width:1024px){')
    chunks.append('.lg\\:block{display:block}.lg\\:inline{display:inline}.lg\\:inline-block{display:inline-block}.lg\\:flex{display:flex}.lg\\:inline-flex{display:inline-flex}.lg\\:grid{display:grid}.lg\\:hidden{display:none}')
    chunks.append('.lg\\:flex-row{flex-direction:row}.lg\\:flex-col{flex-direction:column}.lg\\:flex-wrap{flex-wrap:wrap}.lg\\:flex-nowrap{flex-wrap:nowrap}')
    chunks.append('.lg\\:justify-start{justify-content:flex-start}.lg\\:justify-end{justify-content:flex-end}.lg\\:justify-center{justify-content:center}.lg\\:justify-between{justify-content:space-between}')
    chunks.append('.lg\\:items-start{align-items:flex-start}.lg\\:items-end{align-items:flex-end}.lg\\:items-center{align-items:center}.lg\\:items-stretch{align-items:stretch}')
    for i in range(1, 13):
        n = i
        chunks.append(f'.lg\\:col-span-{n}{{grid-column:span {n} / span {n}}}.lg\\:grid-cols-{n}{{grid-template-columns:repeat({n},minmax(0,1fr))}}')
    for i in range(0, 41):
        v = i * 4
        chunks.append(f'.lg\\:mt-{i}{{margin-top:{v}px}}.lg\\:mb-{i}{{margin-bottom:{v}px}}.lg\\:ml-{i}{{margin-left:{v}px}}.lg\\:mr-{i}{{margin-right:{v}px}}.lg\\:pt-{i}{{padding-top:{v}px}}.lg\\:pb-{i}{{padding-bottom:{v}px}}.lg\\:pl-{i}{{padding-left:{v}px}}.lg\\:pr-{i}{{padding-right:{v}px}}')
    chunks.append('.lg\\:text-left{text-align:left}.lg\\:text-center{text-align:center}.lg\\:text-right{text-align:right}')
    chunks.append('.lg\\:text-xs{font-size:.75rem}.lg\\:text-sm{font-size:.875rem}.lg\\:text-base{font-size:1rem}.lg\\:text-lg{font-size:1.125rem}.lg\\:text-xl{font-size:1.25rem}.lg\\:text-2xl{font-size:1.5rem}.lg\\:text-3xl{font-size:1.875rem}.lg\\:text-4xl{font-size:2.25rem}')
    chunks.append('}')
    
    # xl (1280px)
    chunks.append('\n/* xl: 1280px */')
    chunks.append('@media(min-width:1280px){')
    chunks.append('.xl\\:block{display:block}.xl\\:inline{display:inline}.xl\\:inline-block{display:inline-block}.xl\\:flex{display:flex}.xl\\:inline-flex{display:inline-flex}.xl\\:grid{display:grid}.xl\\:hidden{display:none}')
    chunks.append('.xl\\:flex-row{flex-direction:row}.xl\\:flex-col{flex-direction:column}.xl\\:flex-wrap{flex-wrap:wrap}.xl\\:flex-nowrap{flex-wrap:nowrap}')
    chunks.append('.xl\\:justify-start{justify-content:flex-start}.xl\\:justify-end{justify-content:flex-end}.xl\\:justify-center{justify-content:center}.xl\\:justify-between{justify-content:space-between}')
    chunks.append('.xl\\:items-start{align-items:flex-start}.xl\\:items-end{align-items:flex-end}.xl\\:items-center{align-items:center}.xl\\:items-stretch{align-items:stretch}')
    for i in range(1, 13):
        n = i
        chunks.append(f'.xl\\:col-span-{n}{{grid-column:span {n} / span {n}}}.xl\\:grid-cols-{n}{{grid-template-columns:repeat({n},minmax(0,1fr))}}')
    chunks.append('}')
    
    # 2xl (1536px)
    chunks.append('\n/* 2xl: 1536px */')
    chunks.append('@media(min-width:1536px){')
    chunks.append('.xl2\\:block{display:block}.xl2\\:inline{display:inline}.xl2\\:flex{display:flex}.xl2\\:grid{display:grid}.xl2\\:hidden{display:none}')
    chunks.append('.xl2\\:flex-row{flex-direction:row}.xl2\\:flex-col{flex-direction:column}')
    chunks.append('}')
    
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '_chunks4.tmp'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(chunks))
    print(f'Part4: {len(chunks)} satir')

if __name__ == '__main__':
    gen_css4()
