import os, re

css_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'style.css')

with open(css_path, 'r', encoding='utf-8') as f:
    css = f.read()

print(f'Mevcut: {len(css.splitlines())} satir')

chunks = []

# EK RESPONSIVE (spacing icin sm/md/lg/xl)
breakpoints = [('sm', '640px'), ('md', '768px'), ('lg', '1024px'), ('xl', '1280px')]

for bp, px in breakpoints:
    responsive_classes = []
    for i in range(0, 41):
        v = i * 4
        responsive_classes.append(f'.{bp}\\\\:m-{i}{{margin:{v}px}}')
        responsive_classes.append(f'.{bp}\\\\:p-{i}{{padding:{v}px}}')
        responsive_classes.append(f'.{bp}\\\\:mt-{i}{{margin-top:{v}px}}')
        responsive_classes.append(f'.{bp}\\\\:mb-{i}{{margin-bottom:{v}px}}')
        responsive_classes.append(f'.{bp}\\\\:ml-{i}{{margin-left:{v}px}}')
        responsive_classes.append(f'.{bp}\\\\:mr-{i}{{margin-right:{v}px}}')
        responsive_classes.append(f'.{bp}\\\\:pt-{i}{{padding-top:{v}px}}')
        responsive_classes.append(f'.{bp}\\\\:pb-{i}{{padding-bottom:{v}px}}')
        responsive_classes.append(f'.{bp}\\\\:pl-{i}{{padding-left:{v}px}}')
        responsive_classes.append(f'.{bp}\\\\:pr-{i}{{padding-right:{v}px}}')
        responsive_classes.append(f'.{bp}\\\\:w-{i}{{width:{v}px}}')
        responsive_classes.append(f'.{bp}\\\\:h-{i}{{height:{v}px}}')
        responsive_classes.append(f'.{bp}\\\\:gap-{i}{{gap:{v}px}}')
        responsive_classes.append(f'.{bp}\\\\:hidden{{display:none}}')
        responsive_classes.append(f'.{bp}\\\\:block{{display:block}}')
        responsive_classes.append(f'.{bp}\\\\:flex{{display:flex}}')
        responsive_classes.append(f'.{bp}\\\\:grid{{display:grid}}')
        responsive_classes.append(f'.{bp}\\\\:text-center{{text-align:center}}')
        responsive_classes.append(f'.{bp}\\\\:text-left{{text-align:left}}')
        responsive_classes.append(f'.{bp}\\\\:text-right{{text-align:right}}')
        responsive_classes.append(f'.{bp}\\\\:w-full{{width:100%}}')
        for gc in range(1, 13):
            responsive_classes.append(f'.{bp}\\\\:grid-cols-{gc}{{grid-template-columns:repeat({gc},minmax(0,1fr))}}')
    chunks.append(f'\n/* EK RESPONSIVE {bp} ({px}) */')
    chunks.append(f'@media(min-width:{{px}}){{{chr(10).join(responsive_classes)}}}'.replace('{px}', px).replace('\\\\', '\\'))

# EK RENK TONLARI
colors_for_tones = [
    ('p', '#8dc63f'), ('sky', '#5b9bd5'), ('ok', '#4caf50'),
    ('warn', '#e8a400'), ('err', '#c1523c'), ('rose', '#e84a5f'),
    ('violet', '#7c5cbf'), ('teal', '#2a9d8f'), ('orange', '#f4845f'),
    ('slate', '#475569'), ('emerald', '#059669'), ('amber', '#f59e0b'),
    ('cyan', '#06b6d4'), ('indigo', '#6366f1'), ('fuchsia', '#d946ef'),
    ('lime', '#84cc16'), ('stone', '#78716c'), ('zinc', '#71717a')
]

chunks.append('\n/* EK RENK TONLARI */')
for name, base in colors_for_tones:
    tones = [50, 100, 200, 300, 400, 500, 600, 700, 800, 900, 950]
    for t in tones:
        if t <= 200:
            ratio = (200 - t) / 200 * 0.7 + 0.3
            r = int(255 * (1-ratio) + int(base[1:3],16) * ratio)
            g = int(255 * (1-ratio) + int(base[3:5],16) * ratio)
            b = int(255 * (1-ratio) + int(base[5:7],16) * ratio)
        else:
            ratio = (t - 500) / 450
            r = int(int(base[1:3],16) * (1-ratio) + 0 * ratio)
            g = int(int(base[3:5],16) * (1-ratio) + 0 * ratio)
            b = int(int(base[5:7],16) * (1-ratio) + 0 * ratio)
        r = max(0,min(255,r)); g = max(0,min(255,g)); b = max(0,min(255,b))
        hexcol = f'#{r:02x}{g:02x}{b:02x}'
        chunks.append(f'.text-{name}-{t}{{color:{hexcol}}}.bg-{name}-{t}{{background-color:{hexcol}}}.border-{name}-{t}{{border-color:{hexcol}}}')

# NEGATIF MARGIN
chunks.append('\n/* NEGATIF MARGIN */')
for i in range(1, 41):
    v = i * 4
    chunks.append(f'.-mt-{i}{{margin-top:-{v}px}}.-mb-{i}{{margin-bottom:-{v}px}}.-ml-{i}{{margin-left:-{v}px}}.-mr-{i}{{margin-right:-{v}px}}')

# MAX-WIDTH
chunks.append('\n/* MAX-WIDTH */')
chunks.append('.max-w-xs{max-width:320px}.max-w-sm{max-width:384px}.max-w-md{max-width:448px}.max-w-lg{max-width:512px}.max-w-xl{max-width:576px}.max-w-2xl{max-width:672px}.max-w-3xl{max-width:768px}.max-w-4xl{max-width:896px}.max-w-5xl{max-width:1024px}.max-w-6xl{max-width:1152px}.max-w-7xl{max-width:1280px}.max-w-full{max-width:100%}.max-w-screen-sm{max-width:640px}.max-w-screen-md{max-width:768px}.max-w-screen-lg{max-width:1024px}.max-w-screen-xl{max-width:1280px}.max-w-screen-2xl{max-width:1536px}')

# MIN-WIDTH
chunks.append('\n/* MIN-WIDTH */')
chunks.append('.min-w-0{min-width:0}.min-w-full{min-width:100%}.min-w-screen{min-width:100vw}.min-h-0{min-height:0}.min-h-full{min-height:100%}.min-h-screen{min-height:100vh}')

# INSET
chunks.append('\n/* INSET EK */')
for i in range(0, 13):
    v = i * 4
    chunks.append(f'.top-{i}{{top:{v}px}}.-top-{i}{{top:-{v}px}}.bottom-{i}{{bottom:{v}px}}.-bottom-{i}{{bottom:-{v}px}}.left-{i}{{left:{v}px}}.-left-{i}{{left:-{v}px}}.right-{i}{{right:{v}px}}.-right-{i}{{right:-{v}px}}')

# BORDER-WIDTH
chunks.append('\n/* BORDER-WIDTH */')
for i in range(0, 9):
    chunks.append(f'.border-t-{i}{{border-top-width:{i}px}}.border-b-{i}{{border-bottom-width:{i}px}}.border-l-{i}{{border-left-width:{i}px}}.border-r-{i}{{border-right-width:{i}px}}')

# BORDER-RADIUS EK
chunks.append('\n/* BORDER-RADIUS EK */')
for i in range(0, 33):
    v = i * 2
    chunks.append(f'.rounded-t-{i}{{border-top-left-radius:{v}px;border-top-right-radius:{v}px}}.rounded-b-{i}{{border-bottom-left-radius:{v}px;border-bottom-right-radius:{v}px}}.rounded-l-{i}{{border-top-left-radius:{v}px;border-bottom-left-radius:{v}px}}.rounded-r-{i}{{border-top-right-radius:{v}px;border-bottom-right-radius:{v}px}}')

# OPACITY EK
chunks.append('\n/* OPACITY EK */')
for i in range(0, 101, 5):
    chunks.append(f'.opacity-p-{i}{{opacity:{i/100}}}')

# Z-INDEX EK
chunks.append('\n/* Z-INDEX EK */')
for i in range(0, 101, 5):
    chunks.append(f'.z-p-{i}{{z-index:{i}}}')

# GAP EK
chunks.append('\n/* GAP EK */')
for i in range(0, 41):
    v = i * 4
    chunks.append(f'.gap-x-{i}{{column-gap:{v}px}}.gap-y-{i}{{row-gap:{v}px}}')

# PLACE/ALIGN/JUSTIFY
chunks.append('\n/* PLACE/ALIGN/JUSTIFY */')
chunks.append('.place-items-center{place-items:center}.place-items-start{place-items:start}.place-items-end{place-items:end}.place-items-stretch{place-items:stretch}')
chunks.append('.place-content-center{place-content:center}.place-content-start{place-content:start}.place-content-end{place-content:end}.place-content-between{place-content:space-between}.place-content-around{place-content:space-around}.place-content-evenly{place-content:space-evenly}')
chunks.append('.place-self-auto{place-self:auto}.place-self-start{place-self:start}.place-self-end{place-self:end}.place-self-center{place-self:center}.place-self-stretch{place-self:stretch}')
chunks.append('.content-center{align-content:center}.content-start{align-content:flex-start}.content-end{align-content:flex-end}.content-between{align-content:space-between}.content-around{align-content:space-around}.content-evenly{align-content:space-evenly}.content-baseline{align-content:baseline}')

# SHADOW EK
chunks.append('\n/* SHADOW EK */')
chunks.append('.shadow-xs{box-shadow:0 1px 2px rgba(0,0,0,.05)}.shadow-sm{box-shadow:0 1px 3px rgba(0,0,0,.1),0 1px 2px rgba(0,0,0,.06)}.shadow-md{box-shadow:0 4px 6px rgba(0,0,0,.07),0 2px 4px rgba(0,0,0,.06)}.shadow-lg{box-shadow:0 10px 15px rgba(0,0,0,.1),0 4px 6px rgba(0,0,0,.05)}.shadow-xl{box-shadow:0 20px 25px rgba(0,0,0,.1),0 10px 10px rgba(0,0,0,.04)}.shadow-2xl{box-shadow:0 25px 50px rgba(0,0,0,.15)}.shadow-inner{box-shadow:inset 0 2px 4px rgba(0,0,0,.06)}.shadow-outline{box-shadow:0 0 0 3px rgba(141,198,63,.4)}.shadow-none{box-shadow:none}')
chunks.append('.shadow-primary{box-shadow:0 4px 14px rgba(141,198,63,.25)}.shadow-success{box-shadow:0 4px 14px rgba(76,175,80,.25)}.shadow-warning{box-shadow:0 4px 14px rgba(232,164,0,.25)}.shadow-danger{box-shadow:0 4px 14px rgba(193,82,60,.25)}.shadow-info{box-shadow:0 4px 14px rgba(91,155,213,.25)}')

# TRANSITION PROPERTY
chunks.append('\n/* TRANSITION PROPERTY */')
chunks.append('.transition-none{transition-property:none}.transition-all{transition-property:all}.transition{transition-property:color,background-color,border-color,text-decoration-color,fill,stroke,opacity,box-shadow,transform,filter,backdrop-filter}.transition-colors{transition-property:color,background-color,border-color,text-decoration-color,fill,stroke}.transition-opacity{transition-property:opacity}.transition-shadow{transition-property:box-shadow}.transition-transform{transition-property:transform}')

# DURATION EK
chunks.append('\n/* DURATION EK */')
for ms in [50, 75, 100, 150, 200, 300, 500, 700, 1000]:
    chunks.append(f'.duration-{ms}{{transition-duration:{ms}ms}}')

# ANIMATION EK
chunks.append('\n/* ANIMATION EK */')
chunks.append('@keyframes bounceIn{0%{transform:scale(.3);opacity:0}50%{transform:scale(1.05)}70%{transform:scale(.9)}100%{transform:scale(1);opacity:1}}')
chunks.append('@keyframes bounceOut{20%{transform:scale(1.1)}100%{transform:scale(.3);opacity:0}}')
chunks.append('@keyframes fadeInDown{from{opacity:0;transform:translateY(-20px)}to{opacity:1;transform:translateY(0)}}')
chunks.append('@keyframes fadeInUp{from{opacity:0;transform:translateY(20px)}to{opacity:1;transform:translateY(0)}}')
chunks.append('@keyframes fadeInLeft{from{opacity:0;transform:translateX(-20px)}to{opacity:1;transform:translateX(0)}}')
chunks.append('@keyframes fadeInRight{from{opacity:0;transform:translateX(20px)}to{opacity:1;transform:translateX(0)}}')
chunks.append('@keyframes fadeOutUp{from{opacity:1;transform:translateY(0)}to{opacity:0;transform:translateY(-20px)}}')
chunks.append('@keyframes fadeOutDown{from{opacity:1;transform:translateY(0)}to{opacity:0;transform:translateY(20px)}}')
chunks.append('@keyframes zoomInDown{from{opacity:0;transform:scale(.5) translateY(-50px)}to{opacity:1;transform:scale(1) translateY(0)}}')
chunks.append('@keyframes slideInUp{from{transform:translateY(100%)}to{transform:translateY(0)}}')
chunks.append('@keyframes slideOutDown{from{transform:translateY(0)}to{transform:translateY(100%)}}')
chunks.append('.animate-bounceIn{animation:bounceIn .5s ease}')
chunks.append('.animate-bounceOut{animation:bounceOut .5s ease}')
chunks.append('.animate-fadeInDown{animation:fadeInDown .3s ease}')
chunks.append('.animate-fadeInUp{animation:fadeInUp .3s ease}')
chunks.append('.animate-fadeInLeft{animation:fadeInLeft .3s ease}')
chunks.append('.animate-fadeInRight{animation:fadeInRight .3s ease}')
chunks.append('.animate-fadeOutUp{animation:fadeOutUp .3s ease}')
chunks.append('.animate-fadeOutDown{animation:fadeOutDown .3s ease}')
chunks.append('.animate-zoomInDown{animation:zoomInDown .4s ease}')
chunks.append('.animate-slideInUp{animation:slideInUp .3s ease}')
chunks.append('.animate-slideOutDown{animation:slideOutDown .3s ease}')

# ANIMATION DURATION
for ms in [100, 200, 300, 500, 700, 1000, 2000, 3000, 5000]:
    chunks.append(f'.animate-duration-{ms}{{animation-duration:{ms}ms}}')

# ANIMATION DELAY
for ms in [100, 200, 300, 500, 700, 1000, 2000]:
    chunks.append(f'.animate-delay-{ms}{{animation-delay:{ms}ms}}')

# TRANSFORM ORIGIN
chunks.append('\n/* TRANSFORM ORIGIN */')
chunks.append('.origin-center{transform-origin:center}.origin-top{transform-origin:top}.origin-top-right{transform-origin:top right}.origin-right{transform-origin:right}.origin-bottom-right{transform-origin:bottom right}.origin-bottom{transform-origin:bottom}.origin-bottom-left{transform-origin:bottom left}.origin-left{transform-origin:left}.origin-top-left{transform-origin:top left}')

# SCALE EK
chunks.append('\n/* SCALE EK */')
for i in range(50, 201, 5):
    v = i / 100
    chunks.append(f'.scale-x-{i}{{transform:scaleX({v})}}.scale-y-{i}{{transform:scaleY({v})}}')

# SKEW
chunks.append('\n/* SKEW */')
for i in range(0, 13):
    v = i * 2
    chunks.append(f'.skew-x-{v}{{transform:skewX({v}deg)}}.skew-y-{v}{{transform:skewY({v}deg)}}.-skew-x-{v}{{transform:skewX(-{v}deg)}}.-skew-y-{v}{{transform:skewY(-{v}deg)}}')

# FILTER EK
chunks.append('\n/* FILTER EK */')
chunks.append('.filter-none{filter:none}.blur-none{filter:blur(0)}.blur-sm{filter:blur(4px)}.blur{filter:blur(8px)}.blur-md{filter:blur(12px)}.blur-lg{filter:blur(16px)}.blur-xl{filter:blur(24px)}.blur-2xl{filter:blur(40px)}.blur-3xl{filter:blur(64px)}')
chunks.append('.brightness-0{filter:brightness(0)}.brightness-50{filter:brightness(.5)}.brightness-75{filter:brightness(.75)}.brightness-90{filter:brightness(.9)}.brightness-100{filter:brightness(1)}.brightness-110{filter:brightness(1.1)}.brightness-125{filter:brightness(1.25)}.brightness-150{filter:brightness(1.5)}.brightness-200{filter:brightness(2)}')
chunks.append('.contrast-0{filter:contrast(0)}.contrast-50{filter:contrast(.5)}.contrast-75{filter:contrast(.75)}.contrast-100{filter:contrast(1)}.contrast-125{filter:contrast(1.25)}.contrast-150{filter:contrast(1.5)}.contrast-200{filter:contrast(2)}')
chunks.append('.grayscale-0{filter:grayscale(0)}.grayscale{filter:grayscale(1)}.hue-rotate-0{filter:hue-rotate(0deg)}.hue-rotate-15{filter:hue-rotate(15deg)}.hue-rotate-30{filter:hue-rotate(30deg)}.hue-rotate-60{filter:hue-rotate(60deg)}.hue-rotate-90{filter:hue-rotate(90deg)}.hue-rotate-180{filter:hue-rotate(180deg)}')
chunks.append('.invert-0{filter:invert(0)}.invert{filter:invert(1)}.saturate-0{filter:saturate(0)}.saturate-50{filter:saturate(.5)}.saturate-100{filter:saturate(1)}.saturate-150{filter:saturate(1.5)}.saturate-200{filter:saturate(2)}.sepia-0{filter:sepia(0)}.sepia{filter:sepia(1)}')

# MIX-BLEND-MODE
chunks.append('\n/* MIX-BLEND-MODE */')
chunks.append('.mix-blend-normal{mix-blend-mode:normal}.mix-blend-multiply{mix-blend-mode:multiply}.mix-blend-screen{mix-blend-mode:screen}.mix-blend-overlay{mix-blend-mode:overlay}.mix-blend-darken{mix-blend-mode:darken}.mix-blend-lighten{mix-blend-mode:lighten}.mix-blend-color-dodge{mix-blend-mode:color-dodge}.mix-blend-color-burn{mix-blend-mode:color-burn}.mix-blend-hard-light{mix-blend-mode:hard-light}.mix-blend-soft-light{mix-blend-mode:soft-light}.mix-blend-difference{mix-blend-mode:difference}.mix-blend-exclusion{mix-blend-mode:exclusion}.mix-blend-hue{mix-blend-mode:hue}.mix-blend-saturation{mix-blend-mode:saturation}.mix-blend-color{mix-blend-mode:color}.mix-blend-luminosity{mix-blend-mode:luminosity}')

# BACKGROUND EK
chunks.append('\n/* BACKGROUND EK */')
chunks.append('.bg-fixed{background-attachment:fixed}.bg-local{background-attachment:local}.bg-scroll{background-attachment:scroll}')
chunks.append('.bg-clip-border{background-clip:border-box}.bg-clip-padding{background-clip:padding-box}.bg-clip-content{background-clip:content-box}.bg-clip-text{background-clip:text;-webkit-background-clip:text;color:transparent}')
chunks.append('.bg-bottom{background-position:bottom}.bg-center{background-position:center}.bg-left{background-position:left}.bg-left-bottom{background-position:left bottom}.bg-left-top{background-position:left top}.bg-right{background-position:right}.bg-right-bottom{background-position:right bottom}.bg-right-top{background-position:right top}.bg-top{background-position:top}')
chunks.append('.bg-repeat{background-repeat:repeat}.bg-no-repeat{background-repeat:no-repeat}.bg-repeat-x{background-repeat:repeat-x}.bg-repeat-y{background-repeat:repeat-y}.bg-repeat-round{background-repeat:round}.bg-repeat-space{background-repeat:space}')
chunks.append('.bg-auto{background-size:auto}.bg-cover{background-size:cover}.bg-contain{background-size:contain}')

# SCROLL-SNAP
chunks.append('\n/* SCROLL-SNAP */')
chunks.append('.snap-x{scroll-snap-type:x mandatory}.snap-y{scroll-snap-type:y mandatory}.snap-both{scroll-snap-type:both mandatory}.snap-mandatory{scroll-snap-type:x mandatory}.snap-proximity{scroll-snap-type:x proximity}.snap-none{scroll-snap-type:none}')
chunks.append('.snap-start{scroll-snap-align:start}.snap-end{scroll-snap-align:end}.snap-center{scroll-snap-align:center}.snap-align-none{scroll-snap-align:none}')
chunks.append('.snap-normal{scroll-snap-stop:normal}.snap-always{scroll-snap-stop:always}')

# TOUCH-ACTION
chunks.append('\n/* TOUCH-ACTION */')
chunks.append('.touch-auto{touch-action:auto}.touch-none{touch-action:none}.touch-pan-x{touch-action:pan-x}.touch-pan-left{touch-action:pan-left}.touch-pan-right{touch-action:pan-right}.touch-pan-y{touch-action:pan-y}.touch-pan-up{touch-action:pan-up}.touch-pan-down{touch-action:pan-down}.touch-pinch-zoom{touch-action:pinch-zoom}.touch-manipulation{touch-action:manipulation}')

# FILL / STROKE
chunks.append('\n/* FILL / STROKE */')
chunks.append('.fill-current{fill:currentColor}.stroke-current{stroke:currentColor}.stroke-0{stroke-width:0}.stroke-1{stroke-width:1}.stroke-2{stroke-width:2}')

# COLUMNS
chunks.append('\n/* COLUMNS */')
for i in range(1, 13):
    chunks.append(f'.columns-{i}{{columns:{i}}}')

# SCROLL-MARGIN
chunks.append('\n/* SCROLL-MARGIN */')
for i in range(0, 21):
    v = i * 4
    chunks.append(f'.scroll-m-{i}{{scroll-margin:{v}px}}.scroll-mx-{i}{{scroll-margin-left:{v}px;scroll-margin-right:{v}px}}.scroll-my-{i}{{scroll-margin-top:{v}px;scroll-margin-bottom:{v}px}}.scroll-mt-{i}{{scroll-margin-top:{v}px}}.scroll-mb-{i}{{scroll-margin-bottom:{v}px}}')

# SCROLL-PADDING
chunks.append('\n/* SCROLL-PADDING */')
for i in range(0, 21):
    v = i * 4
    chunks.append(f'.scroll-p-{i}{{scroll-padding:{v}px}}.scroll-px-{i}{{scroll-padding-left:{v}px;scroll-padding-right:{v}px}}.scroll-py-{i}{{scroll-padding-top:{v}px;scroll-padding-bottom:{v}px}}.scroll-pt-{i}{{scroll-padding-top:{v}px}}.scroll-pb-{i}{{scroll-padding-bottom:{v}px}}')

# ANIMATION EK (timing/fill/direction/play)
chunks.append('\n/* ANIMATION EK */')
chunks.append('.animate-linear{animation-timing-function:linear}.animate-ease-in{animation-timing-function:var(--ease-in)}.animate-ease-out{animation-timing-function:var(--ease-out)}.animate-ease-in-out{animation-timing-function:var(--ease-in-out)}.animate-bounce-ease{animation-timing-function:var(--ease-bounce)}')
chunks.append('.animate-infinite{animation-iteration-count:infinite}.animate-once{animation-iteration-count:1}.animate-twice{animation-iteration-count:2}.animate-thrice{animation-iteration-count:3}')
chunks.append('.animate-fill-none{animation-fill-mode:none}.animate-fill-forwards{animation-fill-mode:forwards}.animate-fill-backwards{animation-fill-mode:backwards}.animate-fill-both{animation-fill-mode:both}')
chunks.append('.animate-normal{animation-direction:normal}.animate-reverse{animation-direction:reverse}.animate-alternate{animation-direction:alternate}.animate-alternate-reverse{animation-direction:alternate-reverse}')
chunks.append('.animate-running{animation-play-state:running}.animate-paused{animation-play-state:paused}')

# WILL-CHANGE
chunks.append('\n/* WILL-CHANGE */')
chunks.append('.will-change-auto{will-change:auto}.will-change-scroll{will-change:scroll-position}.will-change-contents{will-change:contents}.will-change-transform{will-change:transform}.will-change-opacity{will-change:opacity}')

# CLIP-PATH
chunks.append('\n/* CLIP-PATH */')
chunks.append('.clip-path-circle{clip-path:circle(50% at 50% 50%)}.clip-path-ellipse{clip-path:ellipse(50% 30% at 50% 50%)}.clip-path-polygon{clip-path:polygon(0 0,100% 0,100% 75%,50% 100%,0 75%)}.clip-path-inset{clip-path:inset(10px 20px 30px 40px round 8px)}')

# ISOLATION
chunks.append('\n/* ISOLATION */')
chunks.append('.isolate{isolation:isolate}.isolation-auto{isolation:auto}')

# OVERFLOW EK
chunks.append('\n/* OVERFLOW EK */')
chunks.append('.overscroll-auto{overscroll-behavior:auto}.overscroll-contain{overscroll-behavior:contain}.overscroll-none{overscroll-behavior:none}')
chunks.append('.overscroll-y-auto{overscroll-behavior-y:auto}.overscroll-y-contain{overscroll-behavior-y:contain}.overscroll-y-none{overscroll-behavior-y:none}')
chunks.append('.overscroll-x-auto{overscroll-behavior-x:auto}.overscroll-x-contain{overscroll-behavior-x:contain}.overscroll-x-none{overscroll-behavior-x:none}')

# LIST-STYLE
chunks.append('\n/* LIST-STYLE */')
chunks.append('.list-none{list-style-type:none}.list-disc{list-style-type:disc}.list-decimal{list-style-type:decimal}.list-square{list-style-type:square}.list-circle{list-style-type:circle}')
chunks.append('.list-inside{list-style-position:inside}.list-outside{list-style-position:outside}')

# CARET / ACCENT / SCROLL-BEHAVIOR
chunks.append('\n/* CARET/ACCENT/SCROLL */')
chunks.append('.caret-transparent{caret-color:transparent}.caret-current{caret-color:currentColor}.caret-primary{caret-color:var(--p)}')
chunks.append('.accent-auto{accent-color:auto}.accent-primary{accent-color:var(--p)}')
chunks.append('.scroll-auto{scroll-behavior:auto}.scroll-smooth{scroll-behavior:smooth}')

# TABLE-LAYOUT / CAPTION-SIDE / EMPTY-CELLS
chunks.append('\n/* TABLE EK */')
chunks.append('.table-auto{table-layout:auto}.table-fixed{table-layout:fixed}')
chunks.append('.caption-top{caption-side:top}.caption-bottom{caption-side:bottom}')
chunks.append('.empty-cells-show{empty-cells:show}.empty-cells-hide{empty-cells:hide}')

# RESIZE
chunks.append('\n/* RESIZE */')
chunks.append('.resize-none{resize:none}.resize-y{resize:vertical}.resize-x{resize:horizontal}.resize{resize:both}')

# BOX-DECORATION
chunks.append('\n/* BOX-DECORATION */')
chunks.append('.decoration-slice{box-decoration-break:slice}.decoration-clone{box-decoration-break:clone}')

# APPEARANCE
chunks.append('\n/* APPEARANCE */')
chunks.append('.appearance-auto{appearance:auto}.appearance-none{appearance:none}')

chunks_text = '\n'.join(chunks)

# CSS'e ekle
final_css = css + chunks_text

with open(css_path, 'w', encoding='utf-8') as f:
    f.write(final_css)

lines = final_css.splitlines()
oc = final_css.count('{')
cc = final_css.count('}')
print(f'\n=== SONUCI ===')
print(f'Olusturulan CSS: {len(lines)} satir, {len(final_css)} karakter')
print(f'Parantez: {oc} acik, {cc} kapali, fark={oc-cc}')
print(f'Eklenen: {len(chunks)} satir')

if len(lines) >= 10000:
    print('\n*** 10,000 SATIRA ULASILDI! ***')
else:
    print(f'\n*** 10,000 satira {10000 - len(lines)} satir kaldi ***')
