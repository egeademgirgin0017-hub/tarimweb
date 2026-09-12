import os

def gen_css2():
    chunks = []
    
    # WIDTH / HEIGHT
    chunks.append('\n/* ============================================================\n   WIDTH / HEIGHT UTILITIES\n   ============================================================ */')
    for i in range(0, 21):
        v = i * 4
        chunks.append(f'.w-{i}{{width:{v}px}}.h-{i}{{height:{v}px}}.min-w-{i}{{min-width:{v}px}}.min-h-{i}{{min-height:{v}px}}.max-w-{i}{{max-width:{v}px}}.max-h-{i}{{max-height:{v}px}}')
    chunks.append('.w-auto{width:auto}.h-auto{height:auto}.w-screen{width:100vw}.h-screen{height:100vh}.w-full{width:100%}.h-full{height:100%}.w-fit{width:fit-content}.h-fit{height:fit-content}')
    chunks.append('.w-1\\/2{width:50%}.w-1\\/3{width:33.333%}.w-2\\/3{width:66.666%}.w-1\\/4{width:25%}.w-3\\/4{width:75%}.w-1\\/5{width:20%}.w-2\\/5{width:40%}.w-3\\/5{width:60%}.w-4\\/5{width:80%}.w-1\\/6{width:16.666%}.w-5\\/6{width:83.333%}')
    chunks.append('.h-1\\/2{height:50%}.h-1\\/3{height:33.333%}.h-2\\/3{height:66.666%}.h-1\\/4{height:25%}.h-3\\/4{height:75%}.h-1\\/5{height:20%}.h-2\\/5{height:40%}.h-3\\/5{height:60%}.h-4\\/5{height:80%}')
    
    # FLEX
    chunks.append('\n/* ============================================================\n   FLEX UTILITIES\n   ============================================================ */')
    chunks.append('.flex{display:flex}.inline-flex{display:inline-flex}.flex-row{flex-direction:row}.flex-row-reverse{flex-direction:row-reverse}.flex-col{flex-direction:column}.flex-col-reverse{flex-direction:column-reverse}.flex-wrap{flex-wrap:wrap}.flex-nowrap{flex-wrap:nowrap}.flex-wrap-reverse{flex-wrap:wrap-reverse}')
    chunks.append('.flex-1{flex:1 1 0%}.flex-auto{flex:1 1 auto}.flex-initial{flex:0 1 auto}.flex-none{flex:none}')
    chunks.append('.justify-start{justify-content:flex-start}.justify-end{justify-content:flex-end}.justify-center{justify-content:center}.justify-between{justify-content:space-between}.justify-around{justify-content:space-around}.justify-evenly{justify-content:space-evenly}')
    chunks.append('.items-start{align-items:flex-start}.items-end{align-items:flex-end}.items-center{align-items:center}.items-baseline{align-items:baseline}.items-stretch{align-items:stretch}')
    chunks.append('.self-auto{align-self:auto}.self-start{align-self:flex-start}.self-end{align-self:flex-end}.self-center{align-self:center}.self-stretch{align-self:stretch}')
    for i in range(0, 13):
        chunks.append(f'.grow-{i}{{flex-grow:{i}}}.shrink-{i}{{flex-shrink:{i}}}')
    for i in range(0, 13):
        o = i
        chunks.append(f'.order-{o}{{order:{o}}}')
    chunks.append('.order-first{order:-9999}.order-last{order:9999}')
    
    # GRID
    chunks.append('\n/* ============================================================\n   GRID UTILITIES\n   ============================================================ */')
    chunks.append('.grid{display:grid}.inline-grid{display:inline-grid}')
    for i in range(1, 13):
        n = i
        chunks.append(f'.grid-cols-{n}{{grid-template-columns:repeat({n},minmax(0,1fr))}}.grid-rows-{n}{{grid-template-rows:repeat({n},minmax(0,1fr))}}')
    chunks.append('.grid-flow-row{grid-auto-flow:row}.grid-flow-col{grid-auto-flow:column}.grid-flow-row-dense{grid-auto-flow:row dense}.grid-flow-col-dense{grid-auto-flow:column dense}')
    chunks.append('.col-auto{grid-column:auto}.col-span-full{grid-column:1/-1}.row-auto{grid-row:auto}.row-span-full{grid-row:1/-1}')
    for i in range(1, 13):
        n = i
        chunks.append(f'.col-span-{n}{{grid-column:span {n} / span {n}}}.row-span-{n}{{grid-row:span {n} / span {n}}}')
    for i in range(1, 13):
        n = i
        chunks.append(f'.col-start-{n}{{grid-column-start:{n}}}.col-end-{n}{{grid-column-end:{n}}}.row-start-{n}{{grid-row-start:{n}}}.row-end-{n}{{grid-row-end:{n}}}')
    
    # TYPOGRAPHY
    chunks.append('\n/* ============================================================\n   TYPOGRAPHY\n   ============================================================ */')
    chunks.append('.text-xs{font-size:.75rem;line-height:1rem}.text-sm{font-size:.875rem;line-height:1.25rem}.text-base{font-size:1rem;line-height:1.5rem}.text-lg{font-size:1.125rem;line-height:1.75rem}.text-xl{font-size:1.25rem;line-height:1.75rem}.text-2xl{font-size:1.5rem;line-height:2rem}.text-3xl{font-size:1.875rem;line-height:2.25rem}.text-4xl{font-size:2.25rem;line-height:2.5rem}.text-5xl{font-size:3rem;line-height:1}.text-6xl{font-size:3.75rem;line-height:1}.text-7xl{font-size:4.5rem;line-height:1}.text-8xl{font-size:6rem;line-height:1}.text-9xl{font-size:8rem;line-height:1}')
    chunks.append('.font-thin{font-weight:100}.font-extralight{font-weight:200}.font-light{font-weight:300}.font-normal{font-weight:400}.font-medium{font-weight:500}.font-semibold{font-weight:600}.font-bold{font-weight:700}.font-extrabold{font-weight:800}.font-black{font-weight:900}')
    chunks.append('.text-left{text-align:left}.text-center{text-align:center}.text-right{text-align:right}.text-justify{text-align:justify}')
    chunks.append('.uppercase{text-transform:uppercase}.lowercase{text-transform:lowercase}.capitalize{text-transform:capitalize}.normal-case{text-transform:none}')
    chunks.append('.italic{font-style:italic}.not-italic{font-style:normal}.underline{text-decoration:underline}.line-through{text-decoration:line-through}.no-underline{text-decoration:none}')
    chunks.append('.leading-none{line-height:1}.leading-tight{line-height:1.25}.leading-snug{line-height:1.375}.leading-normal{line-height:1.5}.leading-relaxed{line-height:1.625}.leading-loose{line-height:2}')
    chunks.append('.tracking-tighter{letter-spacing:-0.05em}.tracking-tight{letter-spacing:-0.025em}.tracking-normal{letter-spacing:0}.tracking-wide{letter-spacing:0.025em}.tracking-wider{letter-spacing:0.05em}.tracking-widest{letter-spacing:0.1em}')
    chunks.append('.whitespace-normal{white-space:normal}.whitespace-nowrap{white-space:nowrap}.whitespace-pre{white-space:pre}.whitespace-pre-line{white-space:pre-line}.whitespace-pre-wrap{white-space:pre-wrap}')
    chunks.append('.break-normal{word-break:normal;overflow-wrap:normal}.break-words{overflow-wrap:break-word}.break-all{word-break:break-all}')
    chunks.append('.truncate{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}')
    chunks.append('.line-clamp-1{display:-webkit-box;-webkit-line-clamp:1;-webkit-box-orient:vertical;overflow:hidden}.line-clamp-2{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}.line-clamp-3{display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}.line-clamp-4{display:-webkit-box;-webkit-line-clamp:4;-webkit-box-orient:vertical;overflow:hidden}.line-clamp-5{display:-webkit-box;-webkit-line-clamp:5;-webkit-box-orient:vertical;overflow:hidden}.line-clamp-6{display:-webkit-box;-webkit-line-clamp:6;-webkit-box-orient:vertical;overflow:hidden}')
    
    # COLORS
    chunks.append('\n/* ============================================================\n   COLOR UTILITIES\n   ============================================================ */')
    color_map = [
        ('p','var(--p)'),('pl','var(--pl)'),('pd','var(--pd)'),('sky','var(--sky)'),
        ('ok','var(--ok)'),('warn','var(--warn)'),('err','var(--err)'),('info','var(--info)'),
        ('surface','var(--surface-100)'),('paper','var(--paper-0)'),('ink','var(--ink-900)'),
        ('white','#fff'),('black','#000'),('transparent','transparent'),('current','currentColor'),
        ('field','var(--field-700)'),('sprout','var(--sprout-400)'),('wheat','var(--wheat-300)'),
        ('clay','var(--clay-400)'),('rose','#e84a5f'),('violet','#7c5cbf'),('teal','#2a9d8f'),
        ('orange','#f4845f'),('slate','#475569'),('emerald','#059669'),('amber','#f59e0b'),
        ('cyan','#06b6d4'),('indigo','#6366f1'),('fuchsia','#d946ef'),('lime','#84cc16')
    ]
    for name, val in color_map:
        chunks.append(f'.text-{name}{{color:{val}}}.bg-{name}{{background-color:{val}}}')
    
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '_chunks2.tmp'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(chunks))
    print(f'Part2: {len(chunks)} satir')

if __name__ == '__main__':
    gen_css2()
