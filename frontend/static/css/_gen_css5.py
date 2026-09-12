import os

def gen_css5():
    chunks = []
    
    # DARK MODE EXTENDED
    chunks.append('\n/* ============================================================\n   DARK MODE EXTENDED\n   ============================================================ */')
    chunks.append('[data-theme=dark] .dark\\:bg-surface{background-color:var(--surface-100)}')
    chunks.append('[data-theme=dark] .dark\\:bg-paper{background-color:var(--paper-0)}')
    chunks.append('[data-theme=dark] .dark\\:text-ink{color:var(--ink-900)}')
    chunks.append('[data-theme=dark] .dark\\:text-white{color:#fff}')
    chunks.append('[data-theme=dark] .dark\\:border-surface{border-color:var(--surface-300)}')
    chunks.append('[data-theme=dark] .dark\\:shadow-none{box-shadow:none}')
    chunks.append('[data-theme=dark] .dark\\:invert{filter:invert(1)}')
    chunks.append('[data-theme=dark] .dark\\:brightness-75{filter:brightness(.75)}')
    chunks.append('[data-theme=dark] .dark\\:brightness-90{filter:brightness(.9)}')
    chunks.append('[data-theme=dark] .dark\\:brightness-110{filter:brightness(1.1)}')
    chunks.append('[data-theme=dark] .dark\\:brightness-125{filter:brightness(1.25)}')
    chunks.append('[data-theme=dark] .dark\\:brightness-150{filter:brightness(1.5)}')
    chunks.append('[data-theme=dark] .dark\\:contrast-75{filter:contrast(.75)}')
    chunks.append('[data-theme=dark] .dark\\:contrast-100{filter:contrast(1)}')
    chunks.append('[data-theme=dark] .dark\\:contrast-125{filter:contrast(1.25)}')
    chunks.append('[data-theme=dark] .dark\\:contrast-150{filter:contrast(1.5)}')
    chunks.append('[data-theme=dark] .dark\\:saturate-50{filter:saturate(.5)}')
    chunks.append('[data-theme=dark] .dark\\:saturate-100{filter:saturate(1)}')
    chunks.append('[data-theme=dark] .dark\\:saturate-150{filter:saturate(1.5)}')
    chunks.append('[data-theme=dark] .dark\\:saturate-200{filter:saturate(2)}')
    chunks.append('[data-theme=dark] .dark\\:grayscale{filter:grayscale(1)}')
    chunks.append('[data-theme=dark] .dark\\:hue-rotate-15{filter:hue-rotate(15deg)}')
    chunks.append('[data-theme=dark] .dark\\:hue-rotate-30{filter:hue-rotate(30deg)}')
    chunks.append('[data-theme=dark] .dark\\:hue-rotate-60{filter:hue-rotate(60deg)}')
    chunks.append('[data-theme=dark] .dark\\:hue-rotate-90{filter:hue-rotate(90deg)}')
    chunks.append('[data-theme=dark] .dark\\:sepia{filter:sepia(1)}')
    chunks.append('[data-theme=dark] .dark\\:blur-sm{filter:blur(4px)}')
    chunks.append('[data-theme=dark] .dark\\:blur{filter:blur(8px)}')
    chunks.append('[data-theme=dark] .dark\\:blur-md{filter:blur(12px)}')
    chunks.append('[data-theme=dark] .dark\\:blur-lg{filter:blur(16px)}')
    chunks.append('[data-theme=dark] .dark\\:blur-xl{filter:blur(24px)}')
    chunks.append('[data-theme=dark] .dark\\:blur-2xl{filter:blur(40px)}')
    chunks.append('[data-theme=dark] .dark\\:blur-3xl{filter:blur(64px)}')
    
    # PRINT STYLES
    chunks.append('\n/* ============================================================\n   PRINT STYLES\n   ============================================================ */')
    chunks.append('@media print{')
    chunks.append('.no-print,.nav,.sidebar,.topbar,.btn,.modal-overlay,.toast-container,.loading-overlay{display:none!important}')
    chunks.append('body{background:#fff!important;color:#000!important;font-size:12pt!important}')
    chunks.append('.card{box-shadow:none!important;border:1px solid #ccc!important;break-inside:avoid}')
    chunks.append('a{color:#000!important;text-decoration:underline!important}')
    chunks.append('a[href]::after{content:" (" attr(href) ")";font-size:10pt;color:#666}')
    chunks.append('h1,h2,h3,h4,h5,h6{break-after:avoid}')
    chunks.append('table{break-inside:avoid}')
    chunks.append('img{break-inside:avoid;max-width:100%!important}')
    chunks.append('@page{margin:2cm}')
    chunks.append('}')
    
    # ACCESSIBILITY
    chunks.append('\n/* ============================================================\n   ACCESSIBILITY\n   ============================================================ */')
    chunks.append('.sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}')
    chunks.append('.sr-only-focusable:active,.sr-only-focusable:focus{position:static;width:auto;height:auto;overflow:visible;clip:auto;white-space:normal}')
    chunks.append('.skip-link{position:absolute;top:-40px;left:0;background:var(--p);color:#fff;padding:8px 16px;z-index:9999;text-decoration:none;border-radius:0 0 var(--r) var(--r);transition:top .3s}')
    chunks.append('.skip-link:focus{top:0}')
    chunks.append('*:focus-visible{outline:2px solid var(--p);outline-offset:2px}')
    chunks.append('button:focus-visible,input:focus-visible,select:focus-visible,textarea:focus-visible{outline:2px solid var(--p);outline-offset:2px;box-shadow:0 0 0 4px rgba(141,198,63,.2)}')
    chunks.append('.focus-ring:focus{box-shadow:0 0 0 3px rgba(141,198,63,.4)}')
    chunks.append('.focus-ring-sm:focus{box-shadow:0 0 0 2px rgba(141,198,63,.3)}')
    chunks.append('.focus-ring-lg:focus{box-shadow:0 0 0 4px rgba(141,198,63,.5)}')
    chunks.append('.focus-ring-inner:focus{box-shadow:inset 0 0 0 2px rgba(141,198,63,.3)}')
    chunks.append('.focus-ring-none:focus{outline:none;box-shadow:none}')
    chunks.append('.focus-ring-white:focus{box-shadow:0 0 0 3px rgba(255,255,255,.5)}')
    chunks.append('.focus-ring-dark:focus{box-shadow:0 0 0 3px rgba(0,0,0,.3)}')
    chunks.append('.focus-ring-primary:focus{box-shadow:0 0 0 3px rgba(141,198,63,.4)}')
    chunks.append('.focus-ring-success:focus{box-shadow:0 0 0 3px rgba(76,175,80,.4)}')
    chunks.append('.focus-ring-warning:focus{box-shadow:0 0 0 3px rgba(232,164,0,.4)}')
    chunks.append('.focus-ring-danger:focus{box-shadow:0 0 0 3px rgba(193,82,60,.4)}')
    chunks.append('.focus-ring-info:focus{box-shadow:0 0 0 3px rgba(91,155,213,.4)}')
    
    # REDUCED MOTION
    chunks.append('\n/* Reduced Motion */')
    chunks.append('@media(prefers-reduced-motion:reduce){')
    chunks.append('*,*::before,*::after{animation-duration:.01ms!important;animation-iteration-count:1!important;transition-duration:.01ms!important;scroll-behavior:auto!important}')
    chunks.append('}')
    
    # HIGH CONTRAST
    chunks.append('\n/* High Contrast */')
    chunks.append('@media(prefers-contrast:high){')
    chunks.append('.card{border:2px solid #000}')
    chunks.append('.btn{border:2px solid currentColor}')
    chunks.append('}')
    
    # CONTAINER QUERIES
    chunks.append('\n/* ============================================================\n   CONTAINER QUERIES\n   ============================================================ */')
    chunks.append('.container-query{container-type:inline-size;container-name:main}')
    chunks.append('@container main(min-width:400px){.cq\\:flex-row{flex-direction:row}.cq\\:grid-cols-2{grid-template-columns:repeat(2,1fr)}}')
    chunks.append('@container main(min-width:600px){.cq\\:grid-cols-3{grid-template-columns:repeat(3,1fr)}.cq\\:text-lg{font-size:1.125rem}}')
    chunks.append('@container main(min-width:800px){.cq\\:grid-cols-4{grid-template-columns:repeat(4,1fr)}.cq\\:text-xl{font-size:1.25rem}}')
    
    # ASPECT RATIO
    chunks.append('\n/* Aspect Ratio */')
    chunks.append('.aspect-auto{aspect-ratio:auto}.aspect-square{aspect-ratio:1/1}.aspect-video{aspect-ratio:16/9}.aspect-4-3{aspect-ratio:4/3}.aspect-3-2{aspect-ratio:3/2}.aspect-21-9{aspect-ratio:21/9}.aspect-2-1{aspect-ratio:2/1}.aspect-3-4{aspect-ratio:3/4}.aspect-9-16{aspect-ratio:9/16}')
    
    # OBJECT FIT
    chunks.append('\n/* Object Fit */')
    chunks.append('.object-contain{object-fit:contain}.object-cover{object-fit:cover}.object-fill{object-fit:fill}.object-none{object-fit:none}.object-scale-down{object-fit:scale-down}')
    chunks.append('.object-bottom{object-position:object-position-bottom}.object-center{object-position:center}.object-left{object-position:left}.object-right{object-position:right}.object-top{object-position:top}')
    
    # POINTER EVENTS
    chunks.append('\n/* Pointer Events */')
    chunks.append('.pointer-events-none{pointer-events:none}.pointer-events-auto{pointer-events:auto}')
    chunks.append('.select-none{user-select:none}.select-text{user-select:text}.select-all{user-select:all}.select-auto{user-select:auto}')
    chunks.append('.resize-none{resize:none}.resize-y{resize:vertical}.resize-x{resize:horizontal}.resize{resize:both}')
    chunks.append('.appearance-none{appearance:none;-webkit-appearance:none}')
    chunks.append('.backdrop-blur-sm{backdrop-filter:blur(4px)}.backdrop-blur{backdrop-filter:blur(8px)}.backdrop-blur-md{backdrop-filter:blur(12px)}.backdrop-blur-lg{backdrop-filter:blur(16px)}.backdrop-blur-xl{backdrop-filter:blur(24px)}.backdrop-blur-2xl{backdrop-filter:blur(40px)}.backdrop-blur-3xl{backdrop-filter:blur(64px)}')
    chunks.append('.backdrop-brightness-50{backdrop-filter:brightness(.5)}.backdrop-brightness-75{backdrop-filter:brightness(.75)}.backdrop-brightness-90{backdrop-filter:brightness(.9)}.backdrop-brightness-100{backdrop-filter:brightness(1)}.backdrop-brightness-110{backdrop-filter:brightness(1.1)}.backdrop-brightness-125{backdrop-filter:brightness(1.25)}.backdrop-brightness-150{backdrop-filter:brightness(1.5)}.backdrop-brightness-200{backdrop-filter:brightness(2)}')
    chunks.append('.backdrop-contrast-50{backdrop-filter:contrast(.5)}.backdrop-contrast-75{backdrop-filter:contrast(.75)}.backdrop-contrast-100{backdrop-filter:contrast(1)}.backdrop-contrast-125{backdrop-filter:contrast(1.25)}.backdrop-contrast-150{backdrop-filter:contrast(1.5)}.backdrop-contrast-200{backdrop-filter:contrast(2)}')
    chunks.append('.backdrop-grayscale{backdrop-filter:grayscale(1)}.backdrop-hue-rotate-15{backdrop-filter:hue-rotate(15deg)}.backdrop-hue-rotate-30{backdrop-filter:hue-rotate(30deg)}.backdrop-hue-rotate-60{backdrop-filter:hue-rotate(60deg)}.backdrop-hue-rotate-90{backdrop-filter:hue-rotate(90deg)}.backdrop-hue-rotate-180{backdrop-filter:hue-rotate(180deg)}')
    chunks.append('.backdrop-invert{backdrop-filter:invert(1)}.backdrop-opacity-0{backdrop-filter:opacity(0)}.backdrop-opacity-5{backdrop-filter:opacity(.05)}.backdrop-opacity-10{backdrop-filter:opacity(.1)}.backdrop-opacity-20{backdrop-filter:opacity(.2)}.backdrop-opacity-25{backdrop-filter:opacity(.25)}.backdrop-opacity-30{backdrop-filter:opacity(.3)}.backdrop-opacity-40{backdrop-filter:opacity(.4)}.backdrop-opacity-50{backdrop-filter:opacity(.5)}.backdrop-opacity-60{backdrop-filter:opacity(.6)}.backdrop-opacity-70{backdrop-filter:opacity(.7)}.backdrop-opacity-75{backdrop-filter:opacity(.75)}.backdrop-opacity-80{backdrop-filter:opacity(.8)}.backdrop-opacity-90{backdrop-filter:opacity(.9)}.backdrop-opacity-95{backdrop-filter:opacity(.95)}.backdrop-opacity-100{backdrop-filter:opacity(1)}')
    chunks.append('.backdrop-saturate-0{backdrop-filter:saturate(0)}.backdrop-saturate-50{backdrop-filter:saturate(.5)}.backdrop-saturate-100{backdrop-filter:saturate(1)}.backdrop-saturate-150{backdrop-filter:saturate(1.5)}.backdrop-saturate-200{backdrop-filter:saturate(2)}')
    chunks.append('.backdrop-sepia{backdrop-filter:sepia(1)}')
    
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '_chunks5.tmp'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(chunks))
    print(f'Part5: {len(chunks)} satir')

if __name__ == '__main__':
    gen_css5()
