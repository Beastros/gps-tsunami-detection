/* Zoom and pan for the site's d3 maps (needs d3).
   Markers and labels keep their on-screen size while the map zooms, so crowded
   coasts spread apart. Scroll the page normally; zoom with ctrl/⌘ + scroll,
   double-click, pinch, or the +/− buttons. Drag to pan. */
(function(){
  // keep small markers at constant screen size: scale each one by s around its own anchor
  function counterScale(root, s){
    root.querySelectorAll('circle,rect,text,path.zk').forEach(function(el){
      if(el.closest('[data-zk-skip]')) return;
      if(!el.hasAttribute('data-zk')){                            // first time: remember any transform it already had
        var tr0=el.getAttribute('transform'); if(tr0) el.setAttribute('data-tr0',tr0);
      }
      var base=el.getAttribute('data-tr0')||'';
      var ox,oy;
      if(el.hasAttribute('data-ox')){ox=+el.getAttribute('data-ox');oy=+el.getAttribute('data-oy');}
      else if(el.tagName==='circle'){ox=+el.getAttribute('cx');oy=+el.getAttribute('cy');}
      else if(el.tagName==='rect'){var w=+el.getAttribute('width'),h=+el.getAttribute('height'); if(!(w<=24&&h<=24)) return; ox=+el.getAttribute('x')+w/2;oy=+el.getAttribute('y')+h/2;}
      else if(el.tagName==='text'){ox=+el.getAttribute('x');oy=+el.getAttribute('y');}
      else return;
      if(isNaN(ox)||isNaN(oy)) return;
      el.setAttribute('data-zk','1');
      if(s===1){ if(base) el.setAttribute('transform',base); else el.removeAttribute('transform'); }
      else el.setAttribute('transform','translate('+ox+','+oy+') scale('+s+') translate('+(-ox)+','+(-oy)+')'+(base?' '+base:''));
    });
  }
  // controls + gesture handling on a container element; onZoom(transform) gets d3's zoom transform
  function attach(box, onZoom, maxK){
    box.classList.add('mz-box');
    var hint=document.createElement('div'); hint.className='mz-hint'; hint.textContent=(/Mac/.test(navigator.platform)?'⌘':'Ctrl')+' + scroll to zoom the map';
    var btns=document.createElement('div'); btns.className='mz-btns';
    btns.innerHTML='<button data-z="in" title="Zoom in">+</button><button data-z="out" title="Zoom out">−</button><button data-z="reset" title="Reset view">⟲</button>';
    box.appendChild(hint); box.appendChild(btns);
    var ht=null;
    var z=d3.zoom().scaleExtent([1,maxK||14])
      // mouse-wheel notches (large deltas) ~1.3x each; trackpad pinches (small deltas) stay smooth
      .wheelDelta(function(ev){var d=ev.deltaY*(ev.deltaMode===1?0.05:ev.deltaMode?1:0.004);return -(Math.abs(ev.deltaY)<20&&!ev.deltaMode?d*6:d);})
      .filter(function(ev){
        if(ev.target.closest&&ev.target.closest('.hud-bar,.mz-btns,.map-legend-d,.htip,select,button,a')) return false;
        if(ev.type==='wheel'){
          if(ev.ctrlKey||ev.metaKey) return true;
          hint.classList.add('on'); clearTimeout(ht); ht=setTimeout(function(){hint.classList.remove('on');},1100);
          return false;
        }
        // phones: one finger scrolls the page, two fingers pan and pinch the map
        if(ev.type==='touchstart') return ev.touches&&ev.touches.length>=2;
        return !ev.button;
      })
      .on('zoom',function(ev){
        var r=box.getBoundingClientRect();
        z.translateExtent([[0,0],[r.width,r.height]]);
        box.classList.toggle('mz-zoomed',ev.transform.k>1.01);
        onZoom(ev.transform);
      });
    var sel=d3.select(box).call(z);
    sel.on('dblclick.zoom',null);
    box.addEventListener('dblclick',function(ev){
      if(ev.target.closest('.hud-bar,.mz-btns,.map-legend-d')) return;
      var r=box.getBoundingClientRect(); sel.transition().duration(350).call(z.scaleBy,ev.shiftKey?0.5:2,[ev.clientX-r.left,ev.clientY-r.top]);
    });
    btns.addEventListener('click',function(ev){
      var b=ev.target.closest('button'); if(!b) return; ev.stopPropagation();
      if(b.dataset.z==='in') sel.transition().duration(300).call(z.scaleBy,2);
      else if(b.dataset.z==='out') sel.transition().duration(300).call(z.scaleBy,0.5);
      else sel.transition().duration(350).call(z.transform,d3.zoomIdentity);
    });
    return {reset:function(){sel.call(z.transform,d3.zoomIdentity);}};
  }
  // plain svg maps (report pages): wrap everything in one group and transform it
  function zoomSvg(svgEl){
    if(!svgEl||svgEl.__mz) return; svgEl.__mz=true;
    var NS='http://www.w3.org/2000/svg', g=document.createElementNS(NS,'g');
    g.setAttribute('class','mz-layer');
    while(svgEl.firstChild) g.appendChild(svgEl.firstChild);
    svgEl.appendChild(g);
    var box=svgEl.parentNode;
    if(getComputedStyle(box).position==='static') box.style.position='relative';
    // the box may hold a legend under the svg: zoom only on the svg area
    var wrap=document.createElement('div'); wrap.style.position='relative';
    box.insertBefore(wrap,svgEl); wrap.appendChild(svgEl);
    svgEl.classList.add('mz-svg');
    attach(wrap,function(t){
      g.setAttribute('transform','translate('+t.x+','+t.y+') scale('+t.k+')');
      // the svg has a viewBox in px; convert screen px to user units
      counterScale(g,1/t.k);
    },10);
  }
  window.mapZoom={attach:attach,counterScale:counterScale,zoomSvg:zoomSvg};
  var css=document.createElement('style');
  css.textContent='.mz-box{touch-action:pan-x pan-y}.mz-box svg path,.mz-box svg line{vector-effect:non-scaling-stroke}'
   +'.mz-svg{cursor:grab}.mz-svg:active{cursor:grabbing}.mz-zoomed{cursor:grab}'
   +'.mz-btns{position:absolute;right:10px;top:10px;z-index:6;display:flex;flex-direction:column;gap:2px}'
   +'.mz-btns button{width:28px;height:28px;border:1px solid #1e3a5f;background:rgba(6,15,28,.88);color:#9fd8ff;font:15px/1 monospace;border-radius:3px;cursor:pointer}'
   +'.mz-btns button:hover{border-color:#00c8ff;color:#fff}'
   +'.mz-hint{position:absolute;left:50%;top:12px;transform:translateX(-50%);z-index:7;background:rgba(6,15,28,.92);border:1px solid #1e3a5f;color:#cce4ff;font:12px "JetBrains Mono",monospace;padding:6px 12px;border-radius:4px;opacity:0;pointer-events:none;transition:opacity .25s}'
   +'.mz-hint.on{opacity:1}';
  document.head.appendChild(css);
})();
