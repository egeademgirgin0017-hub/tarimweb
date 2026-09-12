import os

def gen_css3():
    chunks = []
    
    # BORDER
    chunks.append('\n/* ============================================================\n   BORDER UTILITIES\n   ============================================================ */')
    chunks.append('.border{border:1px solid var(--surface-300)}.border-0{border:0}.border-2{border-width:2px}.border-4{border-width:4px}.border-8{border-width:8px}')
    chunks.append('.border-t{border-top:1px solid var(--surface-300)}.border-b{border-bottom:1px solid var(--surface-300)}.border-l{border-left:1px solid var(--surface-300)}.border-r{border-right:1px solid var(--surface-300)}')
    chunks.append('.border-t-0{border-top:0}.border-b-0{border-bottom:0}.border-l-0{border-left:0}.border-r-0{border-right:0}')
    chunks.append('.border-solid{border-style:solid}.border-dashed{border-style:dashed}.border-dotted{border-style:dotted}.border-double{border-style:double}.border-none{border-style:none}')
    for i in range(0, 9):
        v = i * 2 if i > 0 else 1
        if i == 0:
            chunks.append('.rounded-none{border-radius:0}')
        else:
            chunks.append(f'.rounded-{i}{{border-radius:{v}px}}')
    chunks.append('.rounded-full{border-radius:9999px}.rounded-t-none{border-top-left-radius:0;border-top-right-radius:0}.rounded-b-none{border-bottom-left-radius:0;border-bottom-right-radius:0}')
    
    # OPACITY
    chunks.append('\n/* Opacity */')
    for i in range(0, 11):
        v = i * 10
        chunks.append(f'.opacity-{i}{{opacity:{v/100}}}')
    
    # Z-INDEX
    chunks.append('\n/* Z-Index */')
    for i in range(0, 11):
        chunks.append(f'.z-{i}{{z-index:{i*10}}}')
    chunks.append('.z-auto{z-index:auto}.z-top{z-index:9999}')
    
    # POSITION
    chunks.append('\n/* Position */')
    chunks.append('.static{position:static}.fixed{position:fixed}.absolute{position:absolute}.relative{position:relative}.sticky{position:sticky}')
    chunks.append('.inset-0{inset:0}.inset-x-0{left:0;right:0}.inset-y-0{top:0;bottom:0}')
    chunks.append('.top-0{top:0}.bottom-0{bottom:0}.left-0{left:0}.right-0{right:0}')
    for i in range(0, 13):
        v = i * 4
        chunks.append(f'.top-{i}{{top:{v}px}}.bottom-{i}{{bottom:{v}px}}.left-{i}{{left:{v}px}}.right-{i}{{right:{v}px}}')
    
    # DISPLAY
    chunks.append('\n/* Display */')
    chunks.append('.block{display:block}.inline-block{display:inline-block}.inline{display:inline}.hidden{display:none}.contents{display:contents}.list-item{display:list-item}')
    chunks.append('.table{display:table}.table-row{display:table-row}.table-cell{display:table-cell}.table-caption{display:table-caption}')
    
    # CURSOR
    chunks.append('\n/* Cursor */')
    chunks.append('.cursor-auto{cursor:auto}.cursor-default{cursor:default}.cursor-pointer{cursor:pointer}.cursor-wait{cursor:wait}.cursor-text{cursor:text}.cursor-move{cursor:cursor-move}.cursor-not-allowed{cursor:not-allowed}.cursor-grab{cursor:grab}.cursor-grabbing{cursor:grabbing}.cursor-col-resize{cursor:col-resize}.cursor-row-resize{cursor:row-resize}.cursor-n-resize{cursor:n-resize}.cursor-e-resize{cursor:e-resize}.cursor-s-resize{cursor:s-resize}.cursor-w-resize{cursor:w-resize}')
    
    # OVERFLOW
    chunks.append('\n/* Overflow */')
    chunks.append('.overflow-auto{overflow:auto}.overflow-hidden{overflow:hidden}.overflow-visible{overflow:visible}.overflow-scroll{overflow:scroll}')
    chunks.append('.overflow-x-auto{overflow-x:auto}.overflow-x-hidden{overflow-x:hidden}.overflow-y-auto{overflow-y:auto}.overflow-y-hidden{overflow-y:hidden}')
    
    # TRANSITION
    chunks.append('\n/* Transition */')
    chunks.append('.transition-none{transition:none}.transition-all{transition:all var(--t-base)}.transition-colors{transition:color var(--t-base),background-color var(--t-base),border-color var(--t-base)}.transition-opacity{transition:opacity var(--t-base)}.transition-shadow{transition:box-shadow var(--t-base)}.transition-transform{transition:transform var(--t-base)}')
    chunks.append('.duration-75{transition-duration:75ms}.duration-100{transition-duration:100ms}.duration-150{transition-duration:150ms}.duration-200{transition-duration:200ms}.duration-300{transition-duration:300ms}.duration-500{transition-duration:500ms}.duration-700{transition-duration:700ms}.duration-1000{transition-duration:1000ms}')
    chunks.append('.ease-linear{transition-timing-function:linear}.ease-in{transition-timing-function:var(--ease-in)}.ease-out{transition-timing-function:var(--ease-out)}.ease-in-out{transition-timing-function:var(--ease-in-out)}')
    
    # TRANSFORM
    chunks.append('\n/* Transform */')
    chunks.append('.transform{transform:translateX(var(--tw-translate-x,0)) translateY(var(--tw-translate-y,0)) rotate(var(--tw-rotate,0)) scaleX(var(--tw-scale-x,1)) scaleY(var(--tw-scale-y,1))}')
    chunks.append('.scale-0{transform:scale(0)}.scale-50{transform:scale(.5)}.scale-75{transform:scale(.75)}.scale-90{transform:scale(.9)}.scale-95{transform:scale(.95)}.scale-100{transform:scale(1)}.scale-105{transform:scale(1.05)}.scale-110{transform:scale(1.1)}.scale-125{transform:scale(1.25)}.scale-150{transform:scale(1.5)}')
    chunks.append('.rotate-0{transform:rotate(0deg)}.rotate-1{transform:rotate(1deg)}.rotate-2{transform:rotate(2deg)}.rotate-3{transform:rotate(3deg)}.rotate-6{transform:rotate(6deg)}.rotate-12{transform:rotate(12deg)}.rotate-45{transform:rotate(45deg)}.rotate-90{transform:rotate(90deg)}.rotate-180{transform:rotate(180deg)}')
    chunks.append('.-rotate-180{transform:rotate(-180deg)}.-rotate-90{transform:rotate(-90deg)}.-rotate-45{transform:rotate(-45deg)}.-rotate-12{transform:rotate(-12deg)}.-rotate-6{transform:rotate(-6deg)}.-rotate-3{transform:rotate(-3deg)}.-rotate-2{transform:rotate(-2deg)}.-rotate-1{transform:rotate(-1deg)}')
    for i in range(0, 13):
        v = i * 4
        chunks.append(f'.translate-x-{i}{{transform:translateX({v}px)}}.translate-y-{i}{{transform:translateY({v}px)}}.-translate-x-{i}{{transform:translateX(-{v}px)}}.-translate-y-{i}{{transform:translateY(-{v}px)}}')
    
    # ANIMATION
    chunks.append('\n/* ============================================================\n   ANIMATIONS\n   ============================================================ */')
    chunks.append('@keyframes spin{to{transform:rotate(360deg)}}')
    chunks.append('@keyframes ping{75%,100%{transform:scale(2);opacity:0}}')
    chunks.append('@keyframes pulse{50%{opacity:.5}}')
    chunks.append('@keyframes bounce{0%,100%{transform:translateY(-25%);animation-timing-function:cubic-bezier(.8,0,1,1)}50%{transform:translateY(0);animation-timing-function:cubic-bezier(0,0,.2,1)}}')
    chunks.append('@keyframes fadeIn{from{opacity:0}to{opacity:1}}')
    chunks.append('@keyframes fadeOut{from{opacity:1}to{opacity:0}}')
    chunks.append('@keyframes slideInRight{from{transform:translateX(100%)}to{transform:translateX(0)}}')
    chunks.append('@keyframes slideInLeft{from{transform:translateX(-100%)}to{transform:translateX(0)}}')
    chunks.append('@keyframes slideInUp{from{transform:translateY(100%)}to{transform:translateY(0)}}')
    chunks.append('@keyframes slideInDown{from{transform:translateY(-100%)}to{transform:translateY(0)}}')
    chunks.append('@keyframes slideOutRight{from{transform:translateX(0)}to{transform:translateX(100%)}}')
    chunks.append('@keyframes slideOutLeft{from{transform:translateX(0)}to{transform:translateX(-100%)}}')
    chunks.append('@keyframes zoomIn{from{transform:scale(.95);opacity:0}to{transform:scale(1);opacity:1}}')
    chunks.append('@keyframes zoomOut{from{transform:scale(1);opacity:1}to{transform:scale(.95);opacity:0}}')
    chunks.append('@keyframes shake{0%,100%{transform:translateX(0)}10%,30%,50%,70%,90%{transform:translateX(-4px)}20%,40%,60%,80%{transform:translateX(4px)}}')
    chunks.append('@keyframes wiggle{0%,100%{transform:rotate(-3deg)}50%{transform:rotate(3deg)}}')
    chunks.append('@keyframes float{0%,100%{transform:translateY(0)}50%{transform:translateY(-10px)}}')
    chunks.append('@keyframes glow{0%,100%{box-shadow:0 0 5px rgba(141,198,63,.3)}50%{box-shadow:0 0 20px rgba(141,198,63,.6)}}')
    chunks.append('@keyframes ripple{0%{transform:scale(0);opacity:1}100%{transform:scale(4);opacity:0}}')
    chunks.append('@keyframes skeleton{0%{background-position:200% 0}100%{background-position:-200% 0}}')
    chunks.append('@keyframes progress-bar{0%{width:0}100%{width:100%}}')
    chunks.append('@keyframes dot-pulse{0%,80%,100%{transform:scale(0)}40%{transform:scale(1)}}')
    chunks.append('@keyframes swing{20%{transform:rotate(15deg)}40%{transform:rotate(-10deg)}60%{transform:rotate(5deg)}80%{transform:rotate(-5deg)}100%{transform:rotate(0deg)}}')
    chunks.append('@keyframes flip{0%{transform:perspective(400px) rotateY(0)}100%{transform:perspective(400px) rotateY(360deg)}}')
    chunks.append('@keyframes heartBeat{0%{transform:scale(1)}14%{transform:scale(1.3)}28%{transform:scale(1)}42%{transform:scale(1.3)}70%{transform:scale(1)}}')
    chunks.append('@keyframes flash{0%,50%,100%{opacity:1}25%,75%{opacity:0}}')
    chunks.append('@keyframes rubberBand{0%{transform:scaleX(1) scaleY(1)}30%{transform:scaleX(1.25) scaleY(.75)}40%{transform:scaleX(.75) scaleY(1.25)}50%{transform:scaleX(1.15) scaleY(.85)}65%{transform:scaleX(.95) scaleY(1.05)}75%{transform:scaleX(1.05) scaleY(.95)}100%{transform:scaleX(1) scaleY(1)}}')
    chunks.append('@keyframes headShake{0%{transform:translateX(0)}6.5%{transform:translateX(-6px) rotateY(-9deg)}18.5%{transform:translateX(5px) rotateY(7deg)}31.5%{transform:translateX(-3px) rotateY(-5deg)}43.5%{transform:translateX(2px) rotateY(3deg)}50%{transform:translateX(0)}}')
    chunks.append('@keyframes jello{0%,11.1%,100%{transform:translate3d(0,0,0)}22.2%{transform:skewX(-12.5deg) skewY(-12.5deg)}33.3%{transform:skewX(6.25deg) skewY(6.25deg)}44.4%{transform:skewX(-3.125deg) skewY(-3.125deg)}55.5%{transform:skewX(1.5625deg) skewY(1.5625deg)}66.6%{transform:skewX(-0.78125deg) skewY(-0.78125deg)}77.7%{transform:skewX(0.390625deg) skewY(0.390625deg)}88.8%{transform:skewX(-0.1953125deg) skewY(-0.1953125deg)}}')
    chunks.append('@keyframes tada{0%{transform:scale(1)}10%,20%{transform:scale(.9) rotate(-3deg)}30%,50%,70%,90%{transform:scale(1.1) rotate(3deg)}40%,60%,80%{transform:scale(1.1) rotate(-3deg)}100%{transform:scale(1) rotate(0)}}')
    
    chunks.append('.animate-spin{animation:spin 1s linear infinite}')
    chunks.append('.animate-ping{animation:ping 1s cubic-bezier(0,0,.2,1) infinite}')
    chunks.append('.animate-pulse{animation:pulse 2s cubic-bezier(.4,0,.6,1) infinite}')
    chunks.append('.animate-bounce{animation:bounce 1s infinite}')
    chunks.append('.animate-fadeIn{animation:fadeIn .3s ease}')
    chunks.append('.animate-fadeOut{animation:fadeOut .3s ease}')
    chunks.append('.animate-slideInRight{animation:slideInRight .3s ease}')
    chunks.append('.animate-slideInLeft{animation:slideInLeft .3s ease}')
    chunks.append('.animate-slideInUp{animation:slideInUp .3s ease}')
    chunks.append('.animate-slideInDown{animation:slideInDown .3s ease}')
    chunks.append('.animate-zoomIn{animation:zoomIn .3s ease}')
    chunks.append('.animate-zoomOut{animation:zoomOut .3s ease}')
    chunks.append('.animate-shake{animation:shake .5s ease}')
    chunks.append('.animate-wiggle{animation:wiggle .5s ease}')
    chunks.append('.animate-float{animation:float 3s ease-in-out infinite}')
    chunks.append('.animate-glow{animation:glow 2s ease-in-out infinite}')
    chunks.append('.animate-swing{animation:swing 1s ease}')
    chunks.append('.animate-flip{animation:flip 1s ease}')
    chunks.append('.animate-heartBeat{animation:heartBeat 1.3s ease-in-out}')
    chunks.append('.animate-flash{animation:flash 2s ease infinite}')
    chunks.append('.animate-rubberBand{animation:rubberBand 1s ease}')
    chunks.append('.animate-jello{animation:jello 1s ease}')
    chunks.append('.animate-tada{animation:tada 1s ease}')
    chunks.append('.animate-headShake{animation:headShake 1s ease}')
    
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '_chunks3.tmp'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(chunks))
    print(f'Part3: {len(chunks)} satir')

if __name__ == '__main__':
    gen_css3()
