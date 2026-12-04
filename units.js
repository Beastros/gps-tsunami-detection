/* Wave heights in US units. Data stays in metres; this only formats.
   ftin(0.27) -> "11 in", ftin(1.34) -> "4 ft 5 in", ftin(0.004) -> "under 1 in" */
(function(){
  function ftin(m, opt){
    if(m==null||isNaN(m)) return '—';
    var neg=m<0, inch=Math.abs(m)*39.3701, s;
    if(inch<0.5) s=(opt&&opt.compact)?'<1 in':'under 1 in';
    else if(inch<11.5) s=Math.round(inch)+' in';
    else { var f=Math.floor(inch/12), r=Math.round(inch-12*f); if(r===12){f++;r=0;}
      s=(r&&f<10)?f+' ft '+r+' in':Math.round(inch/12)+' ft'; }
    return (neg&&inch>=0.5?'−':'')+s;
  }
  // signed, for rises: "+11 in"
  function ftinSigned(m){ return (m>0?'+':'')+ftin(m); }
  // tick labels for charts whose data are metres
  function ftTick(m){ var inch=m*39.3701; if(Math.abs(inch)<11.5) return Math.round(inch)+'″'; var f=inch/12; return (Math.round(f*10)/10)+'′'; }
  window.ftin=ftin; window.ftinSigned=ftinSigned; window.ftTick=ftTick;
})();
/* convert metric heights inside free text (older alert texts): "+0.27 m" / "85 cm" */
window.toFtText=function(s){
  return String(s||'').replace(/([+−-]?\d+(?:\.\d+)?) ?cm\b/g,function(_,v){return window.ftin(parseFloat(v.replace('−','-'))/100);})
    .replace(/([+−-]?\d+\.\d+) ?m\b(?!\/)/g,function(_,v){var x=parseFloat(v.replace('−','-'));return (v[0]==='+'?'+':'')+window.ftin(x);});
};
/* d3 axis for a metre scale, labelled in inches (small) or feet (large) */
window.ftAxis=function(orient, y, n){
  var dom=y.domain(), maxIn=Math.max(Math.abs(dom[0]),Math.abs(dom[1]))*39.3701;
  var useFt=maxIn>=30, k=useFt?3.28084:39.3701;
  var s=y.copy().domain(dom.map(function(v){return v*k;}));
  var ax=(orient==='right'?d3.axisRight:d3.axisLeft)(s).ticks(n||5)
    .tickFormat(function(v){return (Math.round(v*10)/10)+(useFt?' ft':' in');});
  return ax;
};
